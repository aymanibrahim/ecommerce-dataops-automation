from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from ecommerce_dataops.database import Database
from ecommerce_dataops.pipeline import run_pipeline


def test_sqlite_constraints_and_csv_exports_reconcile_accepted_rows(
    tmp_path: Path, valid_raw_frames, write_raw_inputs
) -> None:
    frames = {name: frame.copy(deep=True) for name, frame in valid_raw_frames.items()}
    frames["sales"].loc[2, "quantity"] = "-1"
    raw_dir = write_raw_inputs(tmp_path / "raw", frames)
    original = {path.name: path.read_bytes() for path in raw_dir.glob("*.csv")}
    output_dir = tmp_path / "outputs"
    db_path = tmp_path / "hub.sqlite3"

    result = run_pipeline(raw_dir, output_dir, db_path, tmp_path / "archive")

    assert result["source_rows"]["sales"] == 3
    assert result["accepted_rows"]["sales"] == 2
    assert result["rejected_rows"]["sales"] == 1
    assert result["reconciliation_cents"]["net_sales"] == 2450

    expected_exports = {
        "quality_report.csv",
        "rejected_records.csv",
        "cleaned_sales.csv",
        "cleaned_customers.csv",
        "cleaned_products.csv",
        "cleaned_marketing.csv",
        "daily_sales.csv",
        "product_performance.csv",
        "category_performance.csv",
        "channel_performance.csv",
        "marketing_performance.csv",
    }
    assert expected_exports <= {path.name for path in output_dir.iterdir()}

    clean_sales = pd.read_csv(output_dir / "cleaned_sales.csv", dtype="string")
    rejected = pd.read_csv(output_dir / "rejected_records.csv", dtype="string")
    product_perf = pd.read_csv(output_dir / "product_performance.csv", dtype="string")
    quality = pd.read_csv(output_dir / "quality_report.csv", dtype="string")
    rejected_sales_rows = set(
        pd.to_numeric(
            rejected.loc[rejected["dataset"].eq("sales"), "source_row_number"],
            errors="coerce",
        ).dropna().astype(int)
    )
    accepted_sales_rows = set(pd.to_numeric(clean_sales["source_row_number"]).astype(int))

    assert rejected_sales_rows == {3}
    assert accepted_sales_rows.isdisjoint(rejected_sales_rows)
    assert len(clean_sales) == 2
    assert clean_sales["order_status"].eq("completed").all()
    assert sum(int(value.replace(".", "")) for value in product_perf["net_sales"]) == 2450
    assert quality["record_type"].eq("dataset_summary").any()
    assert quality["rule_code"].eq("VALUE_QUANTITY_NONPOSITIVE").any()

    for filename, raw_bytes in original.items():
        assert (raw_dir / filename).read_bytes() == raw_bytes
        assert (tmp_path / "archive" / result["run_id"] / filename).read_bytes() == raw_bytes

    database = Database(db_path)
    with database.connect() as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute(
            "SELECT COUNT(*) FROM clean_sales WHERE run_id=?", (result["run_id"],)
        ).fetchone()[0] == 2
        assert connection.execute(
            "SELECT COUNT(*) FROM rejected_records WHERE run_id=?", (result["run_id"],)
        ).fetchone()[0] == 1

        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            connection.execute(
                "INSERT INTO clean_sales VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    result["run_id"],
                    "OL-INVALID-FK",
                    "ORD-INVALID-FK",
                    "2026-01-04",
                    "C-NOT-IN-SNAPSHOT",
                    "P-000001",
                    1,
                    1000,
                    0,
                    0,
                    0,
                    "USD",
                    "completed",
                    999,
                ),
            )

        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute(
                "INSERT INTO clean_sales VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    result["run_id"],
                    "OL-INVALID-QTY",
                    "ORD-INVALID-QTY",
                    "2026-01-04",
                    "C-000001",
                    "P-000001",
                    0,
                    1000,
                    0,
                    0,
                    0,
                    "USD",
                    "completed",
                    1000,
                ),
            )
