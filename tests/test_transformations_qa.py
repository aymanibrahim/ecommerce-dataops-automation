from __future__ import annotations

import pandas as pd

from ecommerce_dataops.data_cleaner import clean_datasets
from ecommerce_dataops.data_quality import audit_quality
from ecommerce_dataops.pipeline import reconcile_analytics
from ecommerce_dataops.schema_validator import REQUIRED_COLUMNS, validate_schemas
from ecommerce_dataops.transformations import transform_datasets


def prepared(valid_raw_frames):
    audit = audit_quality(valid_raw_frames, validate_schemas(valid_raw_frames))
    cleaned, rejected = clean_datasets(valid_raw_frames, audit)
    reports = transform_datasets(cleaned)
    return audit, cleaned, rejected, reports


def test_gross_net_cost_profit_and_kpi_aggregations_reconcile(valid_raw_frames) -> None:
    _audit, cleaned, rejected, reports = prepared(valid_raw_frames)
    assert rejected.empty

    completed_export = reports["cleaned_sales"].query("order_status == 'completed'")
    assert completed_export["gross_sales"].tolist() == ["20.50", "5.00"]
    assert completed_export["net_sales"].tolist() == ["19.50", "5.00"]
    assert completed_export["estimated_cogs"].tolist() == ["12.20", "2.00"]
    assert completed_export["estimated_gross_profit"].tolist() == ["7.30", "3.00"]

    daily = reports["daily_sales"]
    products = reports["product_performance"]
    categories = reports["category_performance"]
    channels = reports["channel_performance"]
    assert daily["net_sales"].tolist() == ["24.50"]
    assert int(daily["completed_orders"].sum()) == 1
    assert int(daily["units_sold"].sum()) == 3
    assert sum(int(value.replace(".", "")) for value in products["net_sales"]) == 2450
    assert sum(int(value.replace(".", "")) for value in categories["net_sales"]) == 2450
    assert sum(int(value.replace(".", "")) for value in channels["net_sales"]) == 2450
    assert "cancelled" in set(reports["cleaned_sales"]["order_status"])
    assert reports["product_performance"]["line_count"].sum() == 2

    reconciliation = reconcile_analytics(cleaned, reports)
    assert reconciliation == {
        "gross_sales": 2550,
        "discounts": 100,
        "net_sales": 2450,
        "estimated_cogs": 1420,
        "estimated_gross_profit": 1030,
        "tax_collected": 180,
        "shipping_charged": 0,
        "units_sold": 3,
        "completed_orders": 1,
        "marketing_spend": 1525,
        "marketing_attributed_revenue": 4000,
        "marketing_verified_revenue": 0,
        "marketing_unverified_revenue": 4000,
    }


def test_marketing_kpis_use_ratio_of_sums_and_zero_denominators_are_null(valid_raw_frames) -> None:
    raw = {name: frame.copy(deep=True) for name, frame in valid_raw_frames.items()}
    raw["marketing"].loc[0, "campaign_id"] = "CMP-ZERO"
    raw["marketing"].loc[0, "campaign_name"] = "Zero denominators"

    _audit, _cleaned, rejected, reports = prepared(raw)
    assert rejected.empty
    marketing = reports["marketing_performance"].set_index("campaign_id")

    paid = marketing.loc["CMP-001"]
    assert paid["impressions"] == 1000
    assert paid["clicks"] == 25
    assert paid["conversions"] == 2
    assert paid["ctr_pct"] == 2.5
    assert paid["click_to_conversion_pct"] == 8.0
    assert paid["cpc"] == "0.61"
    assert paid["roas"] == 2.623

    no_activity = marketing.loc["CMP-ZERO"]
    assert pd.isna(no_activity["ctr_pct"])
    assert pd.isna(no_activity["cpc"])
    assert pd.isna(no_activity["click_to_conversion_pct"])
    assert pd.isna(no_activity["roas"])


def test_empty_source_frames_produce_empty_reports_and_zero_reconciliation() -> None:
    empty_raw = {
        name: pd.DataFrame(columns=columns, dtype="string")
        for name, columns in REQUIRED_COLUMNS.items()
    }
    audit = audit_quality(empty_raw, validate_schemas(empty_raw))
    cleaned, rejected = clean_datasets(empty_raw, audit)
    reports = transform_datasets(cleaned)

    assert rejected.empty
    assert all(frame.empty for frame in cleaned.values())
    assert all(frame.empty for frame in reports.values())
    assert audit.metrics["quality_score_pct"].eq(0.0).all()
    assert reconcile_analytics(cleaned, reports) == {
        "gross_sales": 0,
        "discounts": 0,
        "net_sales": 0,
        "estimated_cogs": 0,
        "estimated_gross_profit": 0,
        "tax_collected": 0,
        "shipping_charged": 0,
        "units_sold": 0,
        "completed_orders": 0,
        "marketing_spend": 0,
        "marketing_attributed_revenue": 0,
        "marketing_verified_revenue": 0,
        "marketing_unverified_revenue": 0,
    }
