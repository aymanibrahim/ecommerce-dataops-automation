from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from ecommerce_dataops.data_cleaner import clean_datasets
from ecommerce_dataops.data_loader import load_csv_files
from ecommerce_dataops.data_quality import audit_quality
from ecommerce_dataops.dashboard_data import DashboardDataError, combined_date_bounds, load_dashboard_data
from ecommerce_dataops.pipeline import _run_identity, run_pipeline
from ecommerce_dataops.schema_validator import SchemaValidationError, validate_schemas
from ecommerce_dataops.transformations import transform_datasets

ROOT = Path(__file__).resolve().parents[1]


def test_malformed_currency_tokens_do_not_override_valid_currency_inference(valid_raw_frames) -> None:
    raw = {name: frame.copy(deep=True) for name, frame in valid_raw_frames.items()}
    raw["sales"]["currency_code"] = "US"

    audit = audit_quality(raw, validate_schemas(raw))

    assert "CURRENCY_CODE_INVALID" in set(audit.issues["rule_code"])
    assert not (
        audit.issues["dataset"].eq("marketing")
        & audit.issues["rule_code"].eq("CURRENCY_MISMATCH")
    ).any()


def test_semantically_equal_status_and_currency_casing_do_not_conflict(valid_raw_frames) -> None:
    raw = {name: frame.copy(deep=True) for name, frame in valid_raw_frames.items()}
    raw["sales"].loc[0, "order_status"] = "completed"
    raw["sales"].loc[1, "order_status"] = "COMPLETED"
    raw["sales"].loc[0, "currency_code"] = "usd"
    raw["sales"].loc[1, "currency_code"] = "USD"

    audit = audit_quality(raw, validate_schemas(raw))

    assert "ORDER_ATTRIBUTE_CONFLICT" not in set(audit.issues["rule_code"])
    assert not {1, 2} & audit.rejected_rows["sales"]


def test_global_date_bounds_include_campaign_dates_outside_sales_period() -> None:
    sales = pd.DataFrame({"order_date": ["2026-01-02", "2026-01-03"]})
    marketing = pd.DataFrame({"activity_date": ["2025-12-31", "2026-02-01"]})

    assert combined_date_bounds((sales, "order_date"), (marketing, "activity_date")) == (
        date(2025, 12, 31),
        date(2026, 2, 1),
    )


def test_dashboard_rejects_missing_columns_that_rendering_requires(tmp_path: Path) -> None:
    source = ROOT / "outputs"
    output = tmp_path / "outputs"
    shutil.copytree(source, output)
    sales_path = output / "cleaned_sales.csv"
    sales = pd.read_csv(sales_path).drop(columns=["category"])
    sales.to_csv(sales_path, index=False)

    with pytest.raises(DashboardDataError, match="category"):
        load_dashboard_data(output, tmp_path / "not-present.sqlite3")


def test_schema_failure_archives_loaded_input_snapshot(
    tmp_path: Path, valid_raw_frames, write_raw_inputs
) -> None:
    invalid = {name: frame.copy(deep=True) for name, frame in valid_raw_frames.items()}
    invalid["sales"] = invalid["sales"].drop(columns=["order_status"])
    raw_dir = write_raw_inputs(tmp_path / "raw", invalid)
    _datasets, metadata = load_csv_files(raw_dir)
    run_id, _input_hash = _run_identity(metadata)
    archive_root = tmp_path / "archive"

    with pytest.raises(SchemaValidationError, match="order_status"):
        run_pipeline(raw_dir, tmp_path / "outputs", tmp_path / "db.sqlite3", archive_root)

    for dataset, file_name in (("sales", "sales.csv"), ("customers", "customers.csv"), ("products", "products.csv"), ("marketing", "marketing.csv")):
        assert (archive_root / run_id / file_name).read_bytes() == (raw_dir / file_name).read_bytes()


def test_marketing_cpc_uses_half_up_currency_rounding(valid_raw_frames) -> None:
    raw = {name: frame.copy(deep=True) for name, frame in valid_raw_frames.items()}
    raw["marketing"] = raw["marketing"].iloc[[0]].copy()
    raw["marketing"].loc[:, "impressions"] = "100"
    raw["marketing"].loc[:, "clicks"] = "2"
    raw["marketing"].loc[:, "conversions"] = "1"
    raw["marketing"].loc[:, "spend_amount"] = "0.01"
    raw["marketing"].loc[:, "attributed_revenue"] = "0.01"

    audit = audit_quality(raw, validate_schemas(raw))
    cleaned, _rejected = clean_datasets(raw, audit)
    report = transform_datasets(cleaned)["marketing_performance"]

    assert report.loc[0, "cpc"] == "0.01"
