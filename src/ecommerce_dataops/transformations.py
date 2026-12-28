"""Deterministic KPI calculations and analytical aggregations for accepted rows."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Mapping

import pandas as pd

from .attribution import verify_claims


def _minor(value: object) -> int:
    amount = value if isinstance(value, Decimal) else Decimal(str(value))
    return int(amount * 100)


def _currency(minor: int) -> str:
    sign = "-" if minor < 0 else ""
    whole, fraction = divmod(abs(int(minor)), 100)
    return f"{sign}{whole}.{fraction:02d}"


def _rounded_minor_ratio(numerator: int, denominator: int) -> int:
    """Round a per-unit minor-currency amount using the dashboard's half-up rule."""
    return int(
        (Decimal(numerator) / Decimal(denominator)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )


def _format_amounts(frame: pd.DataFrame, fields: tuple[str, ...]) -> pd.DataFrame:
    result = frame.copy()
    labels = {
        "gross_sales_minor": "gross_sales",
        "discounts_minor": "discounts",
        "net_sales_minor": "net_sales",
        "product_cost_minor": "estimated_cogs",
        "estimated_gross_profit_minor": "estimated_gross_profit",
        "tax_collected_minor": "tax_collected",
        "shipping_charged_minor": "shipping_charged",
    }
    for field in fields:
        if field in result:
            result[field] = result[field].map(_currency)
    result = result.rename(columns=labels)
    return result


AMOUNT_FIELDS = (
    "gross_sales_minor",
    "discounts_minor",
    "net_sales_minor",
    "product_cost_minor",
    "estimated_gross_profit_minor",
    "tax_collected_minor",
    "shipping_charged_minor",
)


def _aggregate_sales(frame: pd.DataFrame, group_fields: list[str]) -> pd.DataFrame:
    names = {
        "order_id": "completed_orders",
        "order_line_id": "line_count",
        "quantity": "units_sold",
        "gross_sales_minor": "gross_sales_minor",
        "discounts_minor": "discounts_minor",
        "net_sales_minor": "net_sales_minor",
        "product_cost_minor": "product_cost_minor",
        "estimated_gross_profit_minor": "estimated_gross_profit_minor",
        "tax_collected_minor": "tax_collected_minor",
        "shipping_charged_minor": "shipping_charged_minor",
    }
    if frame.empty:
        return pd.DataFrame(columns=[*group_fields, *names.values()])
    agg: dict[str, tuple[str, str]] = {
        "completed_orders": ("order_id", "nunique"),
        "line_count": ("order_line_id", "count"),
        "units_sold": ("quantity", "sum"),
    }
    for source, target in names.items():
        if source in {"order_id", "order_line_id", "quantity"}:
            continue
        agg[target] = (source, "sum")
    result = frame.groupby(group_fields, as_index=False, dropna=False).agg(**agg)
    return result


def transform_datasets(cleaned: Mapping[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Add row-level estimates and return requested sales/marketing aggregates.

    All sales rollups and the line-level derived financial measures use completed
    orders, consistent with `kpi_definitions.md`. The enriched `cleaned_sales`
    export retains every accepted status row; status-specific measures remain
    visible for review. Product cost is the same-run catalog snapshot estimate.
    Monetary aggregations are summed as integer cents before formatting.
    """
    sales = cleaned["sales"].copy()
    customers = cleaned["customers"]
    products = cleaned["products"]
    marketing = cleaned["marketing"].copy()

    if not sales.empty:
        sales = sales.merge(
            products[["product_id", "product_name", "category", "unit_cost"]],
            on="product_id",
            how="left",
            validate="many_to_one",
        )
        sales = sales.merge(
            customers[["customer_id", "acquisition_channel"]],
            on="customer_id",
            how="left",
            validate="many_to_one",
        )
        sales["gross_sales_minor"] = [int(q) * _minor(price) for q, price in zip(sales.quantity, sales.unit_price)]
        sales["discounts_minor"] = sales["discount_amount"].map(_minor)
        sales["net_sales_minor"] = sales["gross_sales_minor"] - sales["discounts_minor"]
        sales["product_cost_minor"] = [int(q) * _minor(cost) for q, cost in zip(sales.quantity, sales.unit_cost)]
        sales["estimated_gross_profit_minor"] = sales["net_sales_minor"] - sales["product_cost_minor"]
        sales["tax_collected_minor"] = sales["tax_amount"].map(_minor)
        sales["shipping_charged_minor"] = sales["shipping_amount"].map(_minor)
    else:
        sales = sales.assign(
            product_name=pd.Series(dtype="string"), category=pd.Series(dtype="string"),
            unit_cost=pd.Series(dtype="object"), acquisition_channel=pd.Series(dtype="string"),
            gross_sales_minor=pd.Series(dtype="int64"), discounts_minor=pd.Series(dtype="int64"),
            net_sales_minor=pd.Series(dtype="int64"), product_cost_minor=pd.Series(dtype="int64"),
            estimated_gross_profit_minor=pd.Series(dtype="int64"), tax_collected_minor=pd.Series(dtype="int64"),
            shipping_charged_minor=pd.Series(dtype="int64"),
        )

    # Keep every accepted source status in the clean export, with transparent
    # derived values. Downstream business aggregates are completed-only.
    clean_sales_export = sales.copy()
    for field, amount_name in (
        ("gross_sales_minor", "gross_sales"),
        ("discounts_minor", "discounts"),
        ("net_sales_minor", "net_sales"),
        ("product_cost_minor", "estimated_cogs"),
        ("estimated_gross_profit_minor", "estimated_gross_profit"),
        ("tax_collected_minor", "tax_collected"),
        ("shipping_charged_minor", "shipping_charged"),
    ):
        clean_sales_export[amount_name] = clean_sales_export[field].map(_currency)
    clean_sales_export = clean_sales_export.drop(columns=list(AMOUNT_FIELDS))

    completed = sales[sales["order_status"].eq("completed")].copy()
    daily = _aggregate_sales(completed, ["order_date"])
    daily = _format_amounts(daily, AMOUNT_FIELDS)

    product_fields = ["product_id", "product_name", "category"]
    product = _aggregate_sales(completed, product_fields)
    product = _format_amounts(product, AMOUNT_FIELDS)

    category = _aggregate_sales(completed, ["category"])
    category = _format_amounts(category, AMOUNT_FIELDS)

    channel = _aggregate_sales(completed, ["acquisition_channel"])
    channel = _format_amounts(channel, AMOUNT_FIELDS)

    incomplete = set(sales.loc[~sales["order_complete"], "order_id"]) if "order_complete" in sales else set()
    marketing_days, ledger = verify_claims(marketing, sales, incomplete)
    marketing = marketing_days.copy()
    if marketing.empty:
        marketing_perf = pd.DataFrame(
            columns=["campaign_id", "campaign_name", "channel", "activity_days", "impressions", "clicks", "conversions", "spend", "attributed_revenue", "verified_revenue", "unverified_revenue", "verified_orders", "ctr_pct", "cpc", "click_to_conversion_pct", "roas"]
        )
    else:
        marketing["spend_minor"] = marketing["spend_amount"].map(_minor)
        marketing["attributed_revenue_minor"] = marketing["attributed_revenue"].map(_minor)
        for field in ("verified_revenue", "unverified_revenue"):
            marketing[field] = marketing[field].map(_minor)
        marketing_perf = marketing.groupby(
            ["campaign_id", "campaign_name", "channel"], as_index=False, dropna=False
        ).agg(
            activity_days=("activity_date", "nunique"),
            impressions=("impressions", "sum"),
            clicks=("clicks", "sum"),
            conversions=("conversions", "sum"),
            verified_revenue=("verified_revenue", "sum"),
            unverified_revenue=("unverified_revenue", "sum"),
            verified_orders=("verified_orders", "sum"),
            spend_minor=("spend_minor", "sum"),
            attributed_revenue_minor=("attributed_revenue_minor", "sum"),
        )
        marketing_perf["ctr_pct"] = marketing_perf.apply(
            lambda row: round(100 * row.clicks / row.impressions, 4) if row.impressions else pd.NA, axis=1
        )
        marketing_perf["cpc"] = marketing_perf.apply(
            lambda row: _currency(_rounded_minor_ratio(int(row.spend_minor), int(row.clicks)))
            if row.clicks
            else pd.NA,
            axis=1,
        )
        marketing_perf["click_to_conversion_pct"] = marketing_perf.apply(
            lambda row: round(100 * row.conversions / row.clicks, 4) if row.clicks else pd.NA, axis=1
        )
        marketing_perf["roas"] = marketing_perf.apply(
            lambda row: round(row.attributed_revenue_minor / row.spend_minor, 4) if row.spend_minor else pd.NA, axis=1
        )
        for field in ("verified_revenue", "unverified_revenue"):
            marketing_perf[field] = marketing_perf[field].map(_currency)
        marketing_perf["spend"] = marketing_perf["spend_minor"].map(_currency)
        marketing_perf["attributed_revenue"] = marketing_perf["attributed_revenue_minor"].map(_currency)
        marketing_perf = marketing_perf.drop(columns=["spend_minor", "attributed_revenue_minor"])

    return {
        "cleaned_sales": clean_sales_export,
        "daily_sales": daily,
        "product_performance": product,
        "category_performance": category,
        "channel_performance": channel,
        "marketing_performance": marketing_perf,
        "cleaned_marketing": marketing_days,
        "marketing_reconciliation": ledger,
    }
