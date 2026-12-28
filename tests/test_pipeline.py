from __future__ import annotations

import shutil
from pathlib import Path

import pandas as pd
import pytest

from ecommerce_dataops.data_cleaner import clean_datasets
from ecommerce_dataops.data_loader import DataLoadError, load_csv_files
from ecommerce_dataops.data_quality import audit_quality
from ecommerce_dataops.database import Database
from ecommerce_dataops.pipeline import run_pipeline
from ecommerce_dataops.schema_validator import REQUIRED_COLUMNS, SchemaValidationError, validate_schemas

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "synthetic" / "corrupted_demo"


def copy_demo(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for name in ("sales.csv", "customers.csv", "products.csv", "marketing.csv"):
        shutil.copyfile(DEMO / name, target / name)


def test_missing_input_file_is_reported(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    for name in ("sales.csv", "customers.csv", "products.csv"):
        (raw / name).write_text("id\n1\n", encoding="utf-8")
    with pytest.raises(DataLoadError, match="marketing.csv"):
        load_csv_files(raw)


def test_missing_required_schema_column_fails() -> None:
    datasets = {
        name: pd.DataFrame(columns=[column for column in columns if column != columns[-1]])
        for name, columns in REQUIRED_COLUMNS.items()
    }
    with pytest.raises(SchemaValidationError, match="missing required columns"):
        validate_schemas(datasets)


def test_quality_rejects_have_lineage_and_case_variant_is_normalized() -> None:
    raw, _ = load_csv_files(DEMO)
    warnings = validate_schemas(raw)
    audit = audit_quality(raw, warnings)
    cleaned, rejected = clean_datasets(raw, audit)

    assert {"CATEGORY_INCONSISTENT", "FK_CUSTOMER_MISSING", "FK_PRODUCT_MISSING"}.issubset(
        set(audit.issues["rule_code"])
    )
    assert len(cleaned["products"]) == 56
    assert "Apparel" in set(cleaned["products"]["category"])
    assert "apparel" not in set(cleaned["products"]["category"])
    assert len(rejected) == sum(len(rows) for rows in audit.rejected_rows.values())
    assert rejected["source_row_number"].between(1, 1500).all()
    assert rejected["raw_record_json"].str.len().gt(0).all()
    for dataset, frame in raw.items():
        assert len(cleaned[dataset]) + len(audit.rejected_rows[dataset]) == len(frame)


def test_duplicate_primary_key_invalid_date_numeric_and_required_values() -> None:
    raw, _ = load_csv_files(DEMO)
    duplicate_id = raw["sales"].loc[100, "order_line_id"]
    raw["sales"].loc[101, "order_line_id"] = duplicate_id
    raw["sales"].loc[120, "order_date"] = "2026-02-30"
    raw["sales"].loc[121, "quantity"] = "1.2"
    raw["customers"].loc[15, "city"] = ""

    audit = audit_quality(raw, validate_schemas(raw))
    issues = audit.issues
    duplicate_rows = issues[
        issues["dataset"].eq("sales")
        & issues["rule_code"].eq("KEY_DUPLICATE")
        & issues["record_key"].eq(duplicate_id)
    ]["source_row_number"].tolist()
    assert set(duplicate_rows) == {101, 102}
    assert ((issues["dataset"] == "sales") & (issues["source_row_number"] == 121) & (issues["rule_code"] == "VALUE_INVALID_DATE")).any()
    assert ((issues["dataset"] == "sales") & (issues["source_row_number"] == 122) & (issues["rule_code"] == "VALUE_INVALID_INTEGER")).any()
    assert ((issues["dataset"] == "customers") & (issues["source_row_number"] == 16) & (issues["field"] == "city") & (issues["rule_code"] == "VALUE_REQUIRED")).any()
    assert {101, 102, 121, 122}.issubset(audit.rejected_rows["sales"])
    assert 16 in audit.rejected_rows["customers"]


def test_end_to_end_pipeline_reconciles_and_reruns_idempotently(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    copy_demo(raw_dir)
    original_bytes = {p.name: p.read_bytes() for p in raw_dir.glob("*.csv")}
    output_dir = tmp_path / "outputs"
    database_path = tmp_path / "hub.sqlite3"
    archive_dir = tmp_path / "archive"

    first = run_pipeline(raw_dir, output_dir, database_path, archive_dir)
    second = run_pipeline(raw_dir, output_dir, database_path, archive_dir)

    assert first["status"] == "published_with_rejections"
    assert first["source_rows"] == {"sales": 1500, "customers": 400, "products": 60, "marketing": 180}
    assert first["accepted_rows"] == {"sales": 1373, "customers": 400, "products": 56, "marketing": 177}
    assert first["rejected_rows"] == {"sales": 127, "customers": 0, "products": 4, "marketing": 3}
    assert first["issue_count"] == 142
    assert first["reconciliation_cents"] == second["reconciliation_cents"]
    assert first["run_id"] == second["run_id"]
    assert first["database_counts"] == second["database_counts"]

    required = {
        "quality_report.csv", "rejected_records.csv", "cleaned_sales.csv",
        "cleaned_customers.csv", "cleaned_products.csv", "cleaned_marketing.csv",
        "daily_sales.csv", "product_performance.csv", "marketing_performance.csv",
        "category_performance.csv", "channel_performance.csv",
    }
    assert required.issubset({p.name for p in output_dir.iterdir()})
    for name, content in original_bytes.items():
        assert (raw_dir / name).read_bytes() == content
        archived = archive_dir / first["run_id"] / name
        assert archived.read_bytes() == content

    with Database(database_path).connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM pipeline_runs").fetchone()[0] == 1
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM raw_records WHERE run_id=?", (first["run_id"],)).fetchone()[0] == 2140
        assert connection.execute("SELECT COUNT(*) FROM clean_sales WHERE run_id=?", (first["run_id"],)).fetchone()[0] == 1373
        assert connection.execute("SELECT COUNT(*) FROM rejected_records WHERE run_id=?", (first["run_id"],)).fetchone()[0] == 134

    daily = pd.read_csv(output_dir / "daily_sales.csv")
    products = pd.read_csv(output_dir / "product_performance.csv")
    for report in (daily, products):
        assert round(report["net_sales"].map(lambda x: int(round(float(x) * 100))).sum()) == first["reconciliation_cents"]["net_sales"]
