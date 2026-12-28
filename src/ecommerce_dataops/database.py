"""SQLite persistence with run-scoped keys, FK enforcement, and atomic replacement."""

from __future__ import annotations

import json
import sqlite3
from decimal import Decimal
from pathlib import Path
from typing import Any, Mapping

import pandas as pd

from .data_loader import FileMetadata
from .schema_validator import DATASET_FILES

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS pipeline_runs (
 run_id TEXT PRIMARY KEY, input_hash TEXT NOT NULL UNIQUE,
 status TEXT NOT NULL CHECK(status IN ('published','published_with_rejections')),
 started_at TEXT NOT NULL, completed_at TEXT NOT NULL,
 source_rows INTEGER NOT NULL, accepted_rows INTEGER NOT NULL, rejected_rows INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS source_files (
 run_id TEXT NOT NULL, dataset TEXT NOT NULL, file_name TEXT NOT NULL,
 path TEXT NOT NULL, sha256 TEXT NOT NULL, byte_size INTEGER NOT NULL, row_count INTEGER NOT NULL,
 PRIMARY KEY(run_id,dataset), FOREIGN KEY(run_id) REFERENCES pipeline_runs(run_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS raw_records (
 run_id TEXT NOT NULL, dataset TEXT NOT NULL, source_row_number INTEGER NOT NULL,
 payload_json TEXT NOT NULL, PRIMARY KEY(run_id,dataset,source_row_number),
 FOREIGN KEY(run_id,dataset) REFERENCES source_files(run_id,dataset) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS clean_customers (
 run_id TEXT NOT NULL, customer_id TEXT NOT NULL, signup_date TEXT NOT NULL,
 country_code TEXT NOT NULL, city TEXT NOT NULL, acquisition_channel TEXT NOT NULL,
 source_row_number INTEGER NOT NULL, PRIMARY KEY(run_id,customer_id),
 FOREIGN KEY(run_id) REFERENCES pipeline_runs(run_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS clean_products (
 run_id TEXT NOT NULL, product_id TEXT NOT NULL, product_name TEXT NOT NULL,
 category TEXT NOT NULL, unit_cost_minor INTEGER NOT NULL CHECK(unit_cost_minor >= 0),
 is_active INTEGER NOT NULL CHECK(is_active IN (0,1)), source_row_number INTEGER NOT NULL,
 PRIMARY KEY(run_id,product_id), FOREIGN KEY(run_id) REFERENCES pipeline_runs(run_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS clean_sales (
 run_id TEXT NOT NULL, order_line_id TEXT NOT NULL, order_id TEXT NOT NULL,
 order_date TEXT NOT NULL, customer_id TEXT NOT NULL, product_id TEXT NOT NULL,
 quantity INTEGER NOT NULL CHECK(quantity > 0), unit_price_minor INTEGER NOT NULL CHECK(unit_price_minor >= 0),
 discount_minor INTEGER NOT NULL CHECK(discount_minor >= 0), tax_minor INTEGER NOT NULL CHECK(tax_minor >= 0),
 shipping_minor INTEGER NOT NULL CHECK(shipping_minor >= 0), currency_code TEXT NOT NULL,
 order_status TEXT NOT NULL, source_row_number INTEGER NOT NULL,
 PRIMARY KEY(run_id,order_line_id),
 FOREIGN KEY(run_id,customer_id) REFERENCES clean_customers(run_id,customer_id),
 FOREIGN KEY(run_id,product_id) REFERENCES clean_products(run_id,product_id)
);
CREATE TABLE IF NOT EXISTS clean_marketing (
 run_id TEXT NOT NULL, campaign_id TEXT NOT NULL, activity_date TEXT NOT NULL,
 campaign_name TEXT NOT NULL, channel TEXT NOT NULL,
 impressions INTEGER NOT NULL CHECK(impressions >= 0), clicks INTEGER NOT NULL CHECK(clicks >= 0),
 conversions INTEGER NOT NULL CHECK(conversions >= 0), spend_minor INTEGER NOT NULL CHECK(spend_minor >= 0),
 attributed_revenue_minor INTEGER NOT NULL CHECK(attributed_revenue_minor >= 0),
 currency_code TEXT NOT NULL, source_row_number INTEGER NOT NULL,
 PRIMARY KEY(run_id,campaign_id,activity_date), FOREIGN KEY(run_id) REFERENCES pipeline_runs(run_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS rejected_records (
 run_id TEXT NOT NULL, dataset TEXT NOT NULL, source_row_number INTEGER NOT NULL,
 record_key TEXT NOT NULL, rejection_reasons TEXT NOT NULL,
 rejection_details_json TEXT NOT NULL, raw_record_json TEXT NOT NULL,
 PRIMARY KEY(run_id,dataset,source_row_number),
 FOREIGN KEY(run_id) REFERENCES pipeline_runs(run_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS analytics_results (
 run_id TEXT NOT NULL, report_name TEXT NOT NULL, record_key TEXT NOT NULL,
 payload_json TEXT NOT NULL, PRIMARY KEY(run_id,report_name,record_key),
 FOREIGN KEY(run_id) REFERENCES pipeline_runs(run_id) ON DELETE CASCADE
);
"""


def money_minor(value: object) -> int:
    """Convert an exact two-decimal currency amount to integer minor units."""
    amount = value if isinstance(value, Decimal) else Decimal(str(value))
    return int(amount * 100)


def _json_value(value: Any) -> Any:
    if pd.isna(value):
        return None
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "item"):
        return value.item()
    return str(value)


class Database:
    """Initialize SQLite schema and publish one complete run atomically."""

    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(SCHEMA)

    def table_counts(self, run_id: str) -> dict[str, int]:
        tables = (
            "source_files", "raw_records", "clean_customers", "clean_products",
            "clean_sales", "clean_marketing", "rejected_records", "analytics_results",
        )
        with self.connect() as connection:
            return {
                table: int(connection.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE run_id=?", (run_id,)
                ).fetchone()[0])
                for table in tables
            }


    def publish_run(
        self,
        *,
        run_id: str,
        input_hash: str,
        metadata: Mapping[str, FileMetadata],
        raw: Mapping[str, pd.DataFrame],
        cleaned: Mapping[str, pd.DataFrame],
        rejected: pd.DataFrame,
        analytics: Mapping[str, pd.DataFrame],
    ) -> None:
        """Atomically replace an identical run ID or insert a new snapshot."""
        from datetime import datetime, timezone

        source_rows = sum(len(frame) for frame in raw.values())
        accepted_rows = sum(len(frame) for frame in cleaned.values())
        rejected_rows = len(rejected)
        now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        status = "published_with_rejections" if rejected_rows else "published"

        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            # The run ID is a deterministic function of the four file hashes.
            # Explicit child deletion is FK-safe for both fresh and older schemas.
            for child_table in (
                "analytics_results", "rejected_records", "clean_sales",
                "clean_marketing", "clean_products", "clean_customers",
                "raw_records", "source_files",
            ):
                connection.execute(f"DELETE FROM {child_table} WHERE run_id=?", (run_id,))
            connection.execute("DELETE FROM pipeline_runs WHERE run_id=?", (run_id,))
            connection.execute(
                "INSERT INTO pipeline_runs VALUES (?,?,?,?,?,?,?,?)",
                (run_id, input_hash, status, now, now, source_rows, accepted_rows, rejected_rows),
            )

            for dataset in DATASET_FILES:
                file = metadata[dataset]
                connection.execute(
                    "INSERT INTO source_files VALUES (?,?,?,?,?,?,?)",
                    (run_id, dataset, file.file_name, file.path, file.sha256, file.byte_size, file.row_count),
                )
                for row_number, (_, row) in enumerate(raw[dataset].iterrows(), start=1):
                    payload = {str(key): _json_value(value) for key, value in row.to_dict().items()}
                    connection.execute(
                        "INSERT INTO raw_records VALUES (?,?,?,?)",
                        (run_id, dataset, row_number, json.dumps(payload, ensure_ascii=False, sort_keys=True)),
                    )

            for row in cleaned["customers"].to_dict(orient="records"):
                connection.execute(
                    "INSERT INTO clean_customers VALUES (?,?,?,?,?,?,?)",
                    (run_id, row["customer_id"], row["signup_date"], row["country_code"],
                     row["city"], row["acquisition_channel"], int(row["source_row_number"])),
                )
            for row in cleaned["products"].to_dict(orient="records"):
                connection.execute(
                    "INSERT INTO clean_products VALUES (?,?,?,?,?,?,?)",
                    (run_id, row["product_id"], row["product_name"], row["category"],
                     money_minor(row["unit_cost"]), int(bool(row["is_active"])), int(row["source_row_number"])),
                )
            for row in cleaned["sales"].to_dict(orient="records"):
                connection.execute(
                    "INSERT INTO clean_sales VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (run_id, row["order_line_id"], row["order_id"], row["order_date"],
                     row["customer_id"], row["product_id"], int(row["quantity"]),
                     money_minor(row["unit_price"]), money_minor(row["discount_amount"]),
                     money_minor(row["tax_amount"]), money_minor(row["shipping_amount"]),
                     row["currency_code"], row["order_status"], int(row["source_row_number"])),
                )
            for row in cleaned["marketing"].to_dict(orient="records"):
                connection.execute(
                    "INSERT INTO clean_marketing VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (run_id, row["campaign_id"], row["activity_date"], row["campaign_name"],
                     row["channel"], int(row["impressions"]), int(row["clicks"]),
                     int(row["conversions"]), money_minor(row["spend_amount"]),
                     money_minor(row["attributed_revenue"]), row["currency_code"],
                     int(row["source_row_number"])),
                )
            for row in rejected.to_dict(orient="records"):
                connection.execute(
                    "INSERT INTO rejected_records VALUES (?,?,?,?,?,?,?)",
                    (run_id, row["dataset"], int(row["source_row_number"]), row["record_key"],
                     row["rejection_reasons"], row["rejection_details_json"], row["raw_record_json"]),
                )

            for report_name, frame in analytics.items():
                for index, record in enumerate(frame.to_dict(orient="records")):
                    if report_name == "marketing_reconciliation":
                        key = f"{record['source_row_number']}:{index + 1}"
                    elif report_name in {"cleaned_sales", "cleaned_marketing"} and "source_row_number" in record:
                        key = str(record["source_row_number"])
                    elif "order_date" in record:
                        key = str(record["order_date"])
                    elif "product_id" in record:
                        key = str(record["product_id"])
                    elif "category" in record:
                        key = str(record["category"])
                    elif "acquisition_channel" in record:
                        key = str(record["acquisition_channel"])
                    elif "campaign_id" in record:
                        key = f"{record['campaign_id']}|{record.get('campaign_name', '')}|{record.get('channel', '')}"
                    elif "source_row_number" in record:
                        key = str(record["source_row_number"])
                    else:
                        key = f"row-{index + 1}"
                    payload = {str(k): _json_value(v) for k, v in record.items()}
                    connection.execute(
                        "INSERT INTO analytics_results VALUES (?,?,?,?)",
                        (run_id, report_name, key, json.dumps(payload, ensure_ascii=False, sort_keys=True)),
                    )
            connection.commit()
