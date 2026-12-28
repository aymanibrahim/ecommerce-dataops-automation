"""Streamlit user interface for the E-Commerce DataOps & AI Automation Platform."""

from __future__ import annotations

import os
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pandas as pd
import streamlit as st

from .dashboard_charts import bar_option, donut_option, line_option
from .dashboard_data import (
    DashboardData,
    DashboardDataError,
    combined_date_bounds,
    filter_date_range,
    filter_sales,
    format_count,
    format_money,
    load_dashboard_data,
    money_to_cents,
    quality_metrics,
    sum_money_cents,
)

ROOT = Path(__file__).resolve().parents[2]
_MARKETING_CAVEAT = (
    "Verified revenue matches unique, complete orders by ID, date, currency and net amount. "
    "It is already included in sales and does not prove the campaign caused the purchase. "
    "Campaigns follow the date filter, not the customer acquisition filter."
)

_DASHBOARD_STYLE = """<style>
    .block-container {max-width: 1440px; padding-top: 4rem; padding-bottom: 3rem;}
    /* Size the rows from the space left after the sidebar, not the viewport. */
    [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) {
        container: kpi-row / inline-size;
        flex-wrap: wrap;
    }
    @container kpi-row (width < 57rem) {
        [data-testid="stColumn"]:has([data-testid="stMetric"]):first-child:nth-last-child(4),
        [data-testid="stColumn"]:has([data-testid="stMetric"]):first-child:nth-last-child(4) ~ [data-testid="stColumn"] {
            flex: 1 1 calc(50% - 1rem);
        }
    }
    @container kpi-row (width < 42rem) {
        [data-testid="stColumn"]:has([data-testid="stMetric"]):first-child:nth-last-child(3),
        [data-testid="stColumn"]:has([data-testid="stMetric"]):first-child:nth-last-child(3) ~ [data-testid="stColumn"] {
            flex: 1 1 100%;
        }
    }
    @container kpi-row (width < 28rem) {
        [data-testid="stColumn"]:has([data-testid="stMetric"]) {min-width: 100%;}
    }
    [data-testid="stMetric"] {
        container-type: inline-size;
        background: color-mix(in srgb, currentColor 4%, transparent);
        border: 1px solid color-mix(in srgb, currentColor 16%, transparent);
        padding: 0.875rem 1rem;
        border-radius: 0.7rem;
    }
    [data-testid="stMetricValue"] {
        font-size: clamp(1.125rem, 12cqi, 2rem);
        font-variant-numeric: tabular-nums;
    }
    [data-testid="stMetric"] [data-testid="stMarkdownContainer"],
    [data-testid="stMetric"] [data-testid="stMarkdownContainer"] p {
        white-space: normal;
        overflow-wrap: anywhere;
        text-overflow: clip;
        overflow: visible;
    }
    </style>"""


def _amount_column(frame: pd.DataFrame, field: str) -> pd.Series:
    if field not in frame:
        return pd.Series(0, index=frame.index, dtype="int64")
    return frame[field].map(money_to_cents).astype("int64")


def _single_currency(data: DashboardData) -> tuple[str | None, set[str]]:
    codes: set[str] = set()
    for frame in (data.sales, data.marketing):
        if "currency_code" in frame:
            codes.update(str(value).strip().upper() for value in frame["currency_code"] if str(value).strip())
    if len(codes) == 1:
        return next(iter(codes)), codes
    return (None, codes)


def _selected_dates(bounds: tuple[date, date] | None) -> tuple[date, date]:
    if bounds is None:
        st.sidebar.info("No valid sales or campaign dates are available; date filters are unrestricted.")
        return date.min, date.max
    start, end = bounds
    selected = st.sidebar.date_input(
        "Order and campaign activity dates",
        value=(start, end),
        min_value=start,
        max_value=end,
        help="Sales uses order date. Marketing uses campaign activity date.",
    )
    if isinstance(selected, (tuple, list)) and len(selected) == 2:
        return selected[0], selected[1]
    if isinstance(selected, date):
        return selected, selected
    return start, end


def _chart_or_empty(frame: pd.DataFrame, message: str) -> bool:
    if frame.empty:
        st.info(message)
        return True
    return False


def _money_chart_frame(frame: pd.DataFrame, amount_field: str) -> pd.DataFrame:
    result = frame.copy()
    result["_amount_cents"] = _amount_column(result, amount_field)
    result["_amount"] = result["_amount_cents"] / 100.0
    return result


def _render_exec(data: DashboardData, sales: pd.DataFrame, marketing: pd.DataFrame, currency: str | None) -> None:
    st.subheader("Executive overview")
    completed = sales[sales["order_status"].str.lower().eq("completed")].copy() if "order_status" in sales else sales.iloc[0:0]
    net_cents = sum_money_cents(completed.get("net_sales", pd.Series(dtype="string")))
    profit_cents = sum_money_cents(completed.get("estimated_gross_profit", pd.Series(dtype="string")))
    order_count = int(completed["order_id"].nunique()) if not completed.empty and "order_id" in completed else 0
    aov_cents = int((Decimal(net_cents) / Decimal(order_count)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if order_count else None
    customer_count = int(data.customers["customer_id"].nunique()) if "customer_id" in data.customers else 0
    marketing_cents = sum_money_cents(marketing.get("spend_amount", pd.Series(dtype="string")))
    currency_label = currency or "Currency issue"

    cols = st.columns(3)
    cols[0].metric("Net sales", format_money(net_cents, currency_label) if currency else "Not shown")
    cols[1].metric("Completed orders", f"{order_count:,}")
    cols[2].metric("Average order value", format_money(aov_cents, currency_label) if currency and aov_cents is not None else "Not available")
    cols = st.columns(3)
    cols[0].metric("Estimated gross profit", format_money(profit_cents, currency_label) if currency else "Not shown")
    cols[1].metric("Total customers", f"{customer_count:,}")
    cols[2].metric("Marketing expenditure", format_money(marketing_cents, currency_label) if currency else "Not shown")
    st.caption("Sales KPIs use completed orders and the selected order-date/channel filters. Customer count is the full accepted customer snapshot. Marketing spend uses the selected activity-date range; the sales acquisition-channel filter does not apply to campaign channels.")


def _render_revenue_trends(completed: pd.DataFrame, currency: str | None) -> None:
    st.markdown("#### Revenue trends")
    if completed.empty:
        st.info("No completed sales are available for the selected filters.")
        return
    daily, monthly = st.columns(2)
    with daily:
        if currency is None:
            st.warning("Revenue chart hidden because more than one currency code is present.")
        else:
            chart = _money_chart_frame(completed, "net_sales")
            chart["order_date"] = pd.to_datetime(chart["order_date"], errors="coerce")
            chart = chart.dropna(subset=["order_date"]).groupby("order_date", as_index=False)["_amount"].sum()
            if chart.empty:
                st.info("No valid sales dates are available for the trend.")
            else:
                st.echarts_chart(
                    line_option(
                        chart,
                        category="order_date",
                        value="_amount",
                        title="Daily net merchandise revenue",
                        value_label=f"{currency} net sales",
                        description="Daily net merchandise revenue for completed orders in the selected filters.",
                        zoom=True,
                    ),
                    width="stretch",
                    key="daily_net_sales_chart",
                )
    with monthly:
        if currency is None:
            st.warning("Monthly revenue chart hidden because currency codes are mixed.")
        else:
            chart = _money_chart_frame(completed, "net_sales")
            chart["month"] = pd.to_datetime(chart["order_date"], errors="coerce").dt.to_period("M").astype("string")
            chart = chart.dropna(subset=["month"]).groupby("month", as_index=False)["_amount"].sum()
            st.bar_chart(
                chart,
                x="month",
                y="_amount",
                x_label="Month",
                y_label=f"{currency} net sales",
                sort=False,
                alt="Monthly net merchandise revenue",
            )


def _render_sales(data: DashboardData, sales: pd.DataFrame, currency: str | None) -> None:
    st.subheader("Sales analytics")
    completed = sales[sales["order_status"].str.lower().eq("completed")].copy() if "order_status" in sales else sales.iloc[0:0]
    if completed.empty:
        st.info("There are no completed sales in the selected date and channel range. Status counts below may still include cancelled or refunded orders.")
    _render_revenue_trends(completed, currency)
    left, right = st.columns(2)
    with left:
        if completed.empty:
            st.info("No channel revenue to chart.")
        elif currency:
            chart = _money_chart_frame(completed, "net_sales")
            group = "acquisition_channel"
            chart = chart.groupby(group, as_index=False)["_amount"].sum().sort_values("_amount", ascending=False)
            st.echarts_chart(
                bar_option(
                    chart,
                    category=group,
                    value="_amount",
                    title="Sales by acquisition channel",
                    value_label=f"{currency} net sales",
                    description="Net sales by customer acquisition channel for completed orders.",
                ),
                width="stretch",
                key="sales_by_channel_chart",
            )
        else:
            st.warning("Channel revenue is hidden because currency codes are mixed.")
    with right:
        if completed.empty:
            st.info("No category revenue to chart.")
        elif currency:
            chart = _money_chart_frame(completed, "net_sales")
            chart = chart.groupby("category", as_index=False)["_amount"].sum().sort_values("_amount", ascending=False)
            st.echarts_chart(
                bar_option(
                    chart,
                    category="category",
                    value="_amount",
                    title="Sales by product category",
                    value_label=f"{currency} net sales",
                    description="Net merchandise sales grouped by product category.",
                ),
                width="stretch",
                key="sales_by_category_chart",
            )
        else:
            st.warning("Category revenue is hidden because currency codes are mixed.")

    if completed.empty:
        st.info("Top products will appear when completed sales are available.")
    elif currency:
        top = _money_chart_frame(completed, "net_sales")
        top = top.groupby(["product_id", "product_name"], as_index=False)["_amount"].sum()
        top = top.sort_values("_amount", ascending=False).head(10).sort_values("_amount")
        st.echarts_chart(
            bar_option(
                top,
                category="product_name",
                value="_amount",
                title="Top products by net sales",
                value_label=f"{currency} net sales",
                description="Top ten products ranked by net merchandise sales.",
                horizontal=True,
                zoom=True,
            ),
            width="stretch",
            key="top_products_chart",
        )
    else:
        st.warning("Top product revenue is hidden because currency codes are mixed.")

    if not sales.empty:
        statuses = sales.groupby("order_status", as_index=False).agg(orders=("order_id", "nunique"))
        st.echarts_chart(
            donut_option(
                statuses,
                category="order_status",
                value="orders",
                title="Order status distribution (distinct orders)",
                description="Distinct accepted orders grouped by order status.",
            ),
            width="stretch",
            key="order_status_chart",
        )
    else:
        st.info("No accepted sales rows are available for the selected filters.")


def _render_marketing(marketing: pd.DataFrame, currency: str | None) -> None:
    st.subheader("Marketing analytics")
    if marketing.empty:
        st.warning("No accepted marketing records fall within the selected activity-date range.")
        st.caption(_MARKETING_CAVEAT)
        return
    impressions = int(pd.to_numeric(marketing["impressions"], errors="coerce").fillna(0).sum())
    clicks = int(pd.to_numeric(marketing["clicks"], errors="coerce").fillna(0).sum())
    conversions = int(pd.to_numeric(marketing["conversions"], errors="coerce").fillna(0).sum())
    spend_cents = sum_money_cents(marketing["spend_amount"])
    attributed_cents = sum_money_cents(marketing["attributed_revenue"])
    ctr = (100 * clicks / impressions) if impressions else None
    conversion_rate = (100 * conversions / clicks) if clicks else None
    cpc_cents = int((Decimal(spend_cents) / Decimal(clicks)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if clicks else None
    cost_per_conversion = int((Decimal(spend_cents) / Decimal(conversions)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if conversions else None

    advertising_spend_display = format_money(spend_cents, currency) if currency else "Not shown"
    cols = st.columns(4)
    cols[0].metric("Advertising expenditure", advertising_spend_display)
    cols[1].metric("Impressions", f"{impressions:,}")
    cols[2].metric("Clicks", f"{clicks:,}")
    cols[3].metric("Conversions", f"{conversions:,}")
    cols = st.columns(4)
    cols[0].metric("Click-through rate", f"{ctr:,.1f}%" if ctr is not None else "Not available")
    cols[1].metric("Click-to-conversion rate", f"{conversion_rate:,.1f}%" if conversion_rate is not None else "Not available")
    cols[2].metric("Cost per click", format_money(cpc_cents, currency) if currency and cpc_cents is not None else "Not available")
    cols[3].metric("Cost per conversion", format_money(cost_per_conversion, currency) if currency and cost_per_conversion is not None else "Not available")
    checked = {"verified_revenue", "unverified_revenue", "verified_orders"}.issubset(marketing)
    if checked:
        verified = sum_money_cents(marketing["verified_revenue"])
        unverified = sum_money_cents(marketing["unverified_revenue"])
        checked = verified + unverified == attributed_cents and min(verified, unverified) >= 0
    cols = st.columns(3)
    cols[0].metric("Platform-reported revenue", format_money(attributed_cents, currency) if currency else "Not shown")
    cols[1].metric("Verified against sales", format_money(verified, currency) if checked and currency else "Not available")
    cols[2].metric("Unverified revenue", format_money(unverified, currency) if checked and currency else "Not available")
    if checked:
        count = int(pd.to_numeric(marketing["verified_orders"]).sum())
        st.caption(f"{count:,} unique orders matched. See Data Export for the full reconciliation ledger.")
    else:
        st.warning("Revenue verification is unavailable for these exports. Rerun the pipeline.")
    st.caption("CTR = clicks ÷ impressions. Click-to-conversion rate = source conversions ÷ clicks; this may exceed 100% where source attribution includes view-through conversions. Cost per conversion = campaign spend ÷ conversions.")

    campaign = marketing.copy()
    for field in ("impressions", "clicks", "conversions"):
        campaign[field] = pd.to_numeric(campaign[field], errors="coerce").fillna(0)
    campaign["spend_cents"] = campaign["spend_amount"].map(money_to_cents)
    channel = campaign.groupby("channel", as_index=False).agg(spend_cents=("spend_cents", "sum"), impressions=("impressions", "sum"), clicks=("clicks", "sum"), conversions=("conversions", "sum"))
    if currency:
        channel["spend"] = channel["spend_cents"] / 100
        channel = channel.sort_values("spend", ascending=False)
        st.echarts_chart(
            bar_option(
                channel,
                category="channel",
                value="spend",
                title="Campaign expenditure by channel",
                value_label=f"{currency} spend",
                description="Source-reported campaign spend grouped by marketing channel.",
            ),
            width="stretch",
            key="marketing_spend_by_channel_chart",
        )
    else:
        st.warning("Campaign expenditure chart is hidden because currency codes are missing or mixed.")

    campaign_rows = campaign.groupby(["campaign_id", "campaign_name", "channel"], as_index=False).agg(activity_days=("activity_date", "nunique"), impressions=("impressions", "sum"), clicks=("clicks", "sum"), conversions=("conversions", "sum"), spend_cents=("spend_cents", "sum"), attributed_revenue_cents=("attributed_revenue", lambda values: sum_money_cents(values)))
    if currency:
        campaign_rows["spend"] = campaign_rows["spend_cents"].map(lambda value: format_money(int(value), currency))
        campaign_rows["reported_attributed_revenue"] = campaign_rows["attributed_revenue_cents"].map(lambda value: format_money(int(value), currency))
    else:
        campaign_rows["spend"] = "Not shown"
        campaign_rows["reported_attributed_revenue"] = "Not shown"
    if checked and currency:
        grouping = campaign.groupby(["campaign_id", "campaign_name", "channel"], as_index=False)
        evidence = grouping.agg(verified_revenue=("verified_revenue", sum_money_cents),
                                unverified_revenue=("unverified_revenue", sum_money_cents))
        for field in ("verified_revenue", "unverified_revenue"):
            evidence[field] = evidence[field].map(lambda value: format_money(int(value), currency))
        campaign_rows = campaign_rows.merge(evidence, on=["campaign_id", "campaign_name", "channel"], validate="1:1")
    st.dataframe(campaign_rows.drop(columns=["spend_cents", "attributed_revenue_cents"]), width="stretch", hide_index=True)
    st.caption(_MARKETING_CAVEAT)


def _render_quality(data: DashboardData) -> None:
    st.subheader("Data quality")
    metrics = quality_metrics(data.quality)
    st.caption("Quality score is accepted source records ÷ total source records. Warning findings do not reduce the score. Issue-card counts are distinct affected rows and may overlap across categories.")
    cols = st.columns(4)
    cols[0].metric("Overall quality score", f"{metrics['quality_score_pct']:.2f}%")
    cols[1].metric("Total source records", f"{metrics['source_records']:,}")
    cols[2].metric("Valid records", f"{metrics['valid_records']:,}")
    cols[3].metric("Rejected records", f"{metrics['rejected_records']:,}")
    cols = st.columns(4)
    cols[0].metric("Duplicate / key-conflict rows", f"{metrics['duplicate_records']:,}")
    cols[1].metric("Rows with missing values", f"{metrics['missing_value_records']:,}")
    cols[2].metric("Rows with invalid values", f"{metrics['invalid_value_records']:,}")
    cols[3].metric("Referential integrity rows", f"{metrics['referential_integrity_records']:,}")
    st.caption(f"Issue findings: {metrics['error_findings']:,} errors and {metrics['warning_findings']:,} warnings. A rejected row may have more than one finding.")

    issue_rows = data.quality[data.quality["record_type"].eq("issue_detail")].copy()
    if issue_rows.empty:
        st.success("No data-quality issues were detected in the latest pipeline output.")
    else:
        selected_severity = st.multiselect("Filter issue severity", sorted(issue_rows["severity"].dropna().unique().tolist()), default=sorted(issue_rows["severity"].dropna().unique().tolist()), key="issue_severity")
        selected_dataset = st.multiselect("Filter dataset", sorted(issue_rows["dataset"].dropna().unique().tolist()), default=sorted(issue_rows["dataset"].dropna().unique().tolist()), key="issue_dataset")
        visible = issue_rows[issue_rows["severity"].isin(selected_severity) & issue_rows["dataset"].isin(selected_dataset)]
        columns = [field for field in ("dataset", "source_row_number", "record_key", "field", "rule_code", "severity", "disposition", "raw_value", "message") if field in visible]
        st.dataframe(visible[columns], width="stretch", hide_index=True, height=420)
    st.download_button("Download rejected records", data=data.rejected.to_csv(index=False).encode("utf-8"), file_name="rejected_records.csv", mime="text/csv", key="download_rejected_quality")


def _render_exports(data: DashboardData) -> None:
    st.subheader("Data export")
    exports = [
        ("Cleaned sales data", data.sales, "cleaned_sales.csv"),
        ("Cleaned customer data", data.customers, "cleaned_customers.csv"),
        ("Product performance", data.product_performance, "product_performance.csv"),
        ("Marketing performance", data.marketing_performance, "marketing_performance.csv"),
        ("Data quality report", data.quality, "quality_report.csv"),
    ]
    if data.reconciliation is not None:
        exports.append(("Marketing reconciliation", data.reconciliation, "marketing_reconciliation.csv"))
    st.caption("Exports are read from the latest pipeline CSV outputs; no figures are generated or altered by the dashboard.")
    for index in range(0, len(exports), 2):
        cols = st.columns(2)
        for column, item in zip(cols, exports[index:index + 2]):
            label, frame, filename = item
            column.markdown(f"**{label}** · {len(frame):,} rows")
            column.download_button(
                f"Download {filename}",
                data=frame.to_csv(index=False).encode("utf-8"),
                file_name=filename,
                mime="text/csv",
                key=f"download_{filename}",
                width="stretch",
            )


def main() -> None:
    # Streamlit reruns the entry point but may reuse the imported dashboard module.
    st.set_page_config(page_title="E-Commerce DataOps & AI Automation Platform", layout="wide")
    st.markdown(_DASHBOARD_STYLE, unsafe_allow_html=True)
    output_dir = Path(os.environ.get("DATAOPS_OUTPUT_DIR", ROOT / "outputs"))
    database_path = Path(
        os.environ.get("DATAOPS_DATABASE_PATH", ROOT / "data" / "ecommerce_dataops_automation.sqlite3")
    )
    st.title("E-Commerce DataOps & AI Automation Platform")
    st.markdown("An End-to-End Data Engineering Project for E-Commerce Data Integration.")
    st.caption("Applying DataOps principles to transform disconnected commerce data into reliable business insights.")
    try:
        data = load_dashboard_data(output_dir, database_path)
    except DashboardDataError as exc:
        st.error(str(exc))
        st.info("Run `uv run --python 3.14.6 python scripts/run_pipeline.py` from the project root to create the dashboard input reports.")
        st.stop()

    if data.database_warning:
        st.sidebar.warning(data.database_warning)
    elif data.latest_run is None:
        st.sidebar.info("Showing available CSV exports. SQLite run metadata is not available.")
    st.sidebar.header("Global filters")
    bounds = combined_date_bounds(
        (data.sales, "order_date"),
        (data.marketing, "activity_date"),
    )
    start, end = _selected_dates(bounds)
    channels = sorted(data.sales["acquisition_channel"].dropna().unique().tolist()) if "acquisition_channel" in data.sales else []
    selected_channels = st.sidebar.multiselect("Sales acquisition channels", channels, default=channels, help="This filter applies to sales; marketing campaign channels are a separate source taxonomy.")
    filtered_sales = filter_sales(data.sales, start, end, selected_channels)
    filtered_marketing = filter_date_range(data.marketing, "activity_date", start, end)

    currency, currency_codes = _single_currency(data)
    if len(currency_codes) > 1:
        st.warning(f"Multiple currency codes are present ({', '.join(sorted(currency_codes))}). Currency totals and revenue charts are hidden to avoid summing unlike currencies.")
    elif not currency_codes and (not data.sales.empty or not data.marketing.empty):
        st.warning("No currency code is available in the exports; currency-valued totals are not shown.")

    tabs = st.tabs(["Executive Overview", "Sales Analytics", "Marketing Analytics", "Data Quality", "Data Export"])
    with tabs[0]:
        _render_exec(data, filtered_sales, filtered_marketing, currency)
    with tabs[1]:
        _render_sales(data, filtered_sales, currency)
    with tabs[2]:
        _render_marketing(filtered_marketing, currency)
    with tabs[3]:
        _render_quality(data)
    with tabs[4]:
        _render_exports(data)
    st.divider()
    st.caption("Synthetic-data portfolio demonstration. Estimated gross profit uses current product costs; order matching verifies amounts, not campaign causation. Not production-ready.")


if __name__ == "__main__":
    main()
