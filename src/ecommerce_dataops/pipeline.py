"""CLI orchestration for the E-Commerce DataOps & AI Automation Platform core ETL pipeline."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import shutil
import sqlite3
import sys
import tempfile
from decimal import Decimal
from pathlib import Path
from typing import Mapping

import pandas as pd

from .data_cleaner import clean_datasets
from .data_loader import DataLoadError, load_csv_files
from .data_quality import QualityAudit, audit_quality
from .database import Database
from .schema_validator import validate_schemas
from .transformations import transform_datasets

LOG = logging.getLogger("dataops.pipeline")


def _run_identity(metadata: Mapping[str, object]) -> tuple[str, str]:
    digest = hashlib.sha256()
    for dataset in sorted(metadata):
        file = metadata[dataset]
        digest.update(dataset.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file.sha256.encode("ascii"))
        digest.update(b"\0")
    input_hash = digest.hexdigest()
    return f"run_{input_hash[:20]}", input_hash


def _archive_inputs(raw_dir: Path, archive_root: Path, run_id: str, metadata: Mapping[str, object]) -> Path:
    destination = archive_root / run_id
    destination.mkdir(parents=True, exist_ok=True)
    for dataset, info in metadata.items():
        source = raw_dir / info.file_name
        target = destination / info.file_name
        if target.exists():
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            if digest != info.sha256:
                raise RuntimeError(f"Archived source checksum mismatch for {target}.")
        else:
            shutil.copyfile(source, target)
        if hashlib.sha256(target.read_bytes()).hexdigest() != info.sha256:
            raise RuntimeError(f"Input changed while archiving {source}.")
    return destination


def _minor(value: object) -> int:
    amount = value if isinstance(value, Decimal) else Decimal(str(value))
    return int(amount * 100)


def _sum_report_money(frame: pd.DataFrame, field: str) -> int:
    if field not in frame or frame.empty:
        return 0
    return sum(_minor(value) for value in frame[field].dropna())


def reconcile_analytics(cleaned: Mapping[str, pd.DataFrame], reports: Mapping[str, pd.DataFrame]) -> dict[str, int]:
    """Assert exact-cent agreement between accepted completed rows and rollups."""
    sales = cleaned["sales"]
    products = cleaned["products"].set_index("product_id")
    completed = sales[sales["order_status"].eq("completed")]
    gross = sum(int(row.quantity) * _minor(row.unit_price) for row in completed.itertuples())
    discounts = sum(_minor(value) for value in completed["discount_amount"])
    costs = sum(
        int(row.quantity) * _minor(products.loc[row.product_id, "unit_cost"])
        for row in completed.itertuples()
    )
    expected = {
        "gross_sales": gross,
        "discounts": discounts,
        "net_sales": gross - discounts,
        "estimated_cogs": costs,
        "estimated_gross_profit": gross - discounts - costs,
        "tax_collected": sum(_minor(value) for value in completed["tax_amount"]),
        "shipping_charged": sum(_minor(value) for value in completed["shipping_amount"]),
    }
    for report_name in ("daily_sales", "product_performance", "category_performance", "channel_performance"):
        frame = reports[report_name]
        for metric, cents in expected.items():
            actual = _sum_report_money(frame, metric)
            if actual != cents:
                raise AssertionError(
                    f"{report_name}.{metric} does not reconcile: expected {cents} cents, got {actual}."
                )
        units = int(frame["units_sold"].sum()) if not frame.empty else 0
        expected_units = int(completed["quantity"].sum()) if not completed.empty else 0
        if units != expected_units:
            raise AssertionError(f"{report_name}.units_sold mismatch: {units} != {expected_units}.")
    daily = reports["daily_sales"]
    daily_orders = int(daily["completed_orders"].sum()) if not daily.empty else 0
    expected_orders = int(completed["order_id"].nunique())
    if daily_orders != expected_orders:
        raise AssertionError(f"Daily completed-order count mismatch: {daily_orders} != {expected_orders}.")

    marketing = cleaned["marketing"]
    perf = reports["marketing_performance"]
    marketing_expected = {
        "impressions": int(marketing["impressions"].sum()) if not marketing.empty else 0,
        "clicks": int(marketing["clicks"].sum()) if not marketing.empty else 0,
        "conversions": int(marketing["conversions"].sum()) if not marketing.empty else 0,
        "spend": sum(_minor(value) for value in marketing["spend_amount"]) if not marketing.empty else 0,
        "attributed_revenue": sum(_minor(value) for value in marketing["attributed_revenue"]) if not marketing.empty else 0,
    }
    for metric in ("impressions", "clicks", "conversions"):
        actual = int(perf[metric].sum()) if not perf.empty else 0
        if actual != marketing_expected[metric]:
            raise AssertionError(f"Marketing {metric} mismatch: {actual} != {marketing_expected[metric]}.")
    for metric in ("spend", "attributed_revenue"):
        actual = _sum_report_money(perf, metric)
        if actual != marketing_expected[metric]:
            raise AssertionError(f"Marketing {metric} mismatch: {actual} != {marketing_expected[metric]} cents.")
    ledger = reports["marketing_reconciliation"]
    verified = ledger.loc[ledger["reason"].eq("verified")]
    if verified["order_id"].duplicated().any():
        raise AssertionError("A sales order was credited more than once.")
    # Recompute net from the accepted input, independently of the enriched export.
    eligible = {}
    for line in completed.itertuples():
        if getattr(line, "order_complete", True):
            key = (line.order_id, line.order_date, line.currency_code)
            eligible[key] = eligible.get(key, 0) + int(line.quantity) * _minor(line.unit_price) - _minor(line.discount_amount)
    for claim in verified.itertuples():
        key = (claim.order_id, claim.activity_date, claim.currency_code)
        if eligible.get(key) != _minor(claim.verified_revenue) or claim.reported_revenue != claim.verified_revenue:
            raise AssertionError("Verified claim does not match a complete sale.")
    matched = _sum_report_money(verified, "verified_revenue")
    remainder = marketing_expected["attributed_revenue"] - matched
    for frame in (ledger, reports["cleaned_marketing"], perf):
        if (_sum_report_money(frame, "verified_revenue") != matched
                or _sum_report_money(frame, "unverified_revenue") != remainder
                or remainder < 0 or matched > expected["net_sales"]):
            raise AssertionError("Marketing revenue split does not reconcile.")
    return {**expected, "units_sold": int(completed["quantity"].sum()), "completed_orders": expected_orders,
            "marketing_verified_revenue": matched, "marketing_unverified_revenue": remainder,
            "marketing_spend": marketing_expected["spend"], "marketing_attributed_revenue": marketing_expected["attributed_revenue"]}


def _write_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    frame.to_csv(temporary, index=False, encoding="utf-8")
    os.replace(temporary, path)


def _write_report_snapshot(
    output_dir: Path, run_id: str, file_map: Mapping[str, pd.DataFrame]
) -> Path:
    """Publish a complete versioned report directory before its DB run pointer."""
    runs_dir = output_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    snapshot_dir = runs_dir / run_id
    required_files = set(file_map)
    if snapshot_dir.is_dir() and all((snapshot_dir / name).is_file() for name in required_files):
        return snapshot_dir
    if snapshot_dir.exists():
        if snapshot_dir.is_dir():
            shutil.rmtree(snapshot_dir)
        else:
            snapshot_dir.unlink()

    staging_dir = Path(tempfile.mkdtemp(prefix=f".{run_id}.", dir=runs_dir))
    try:
        for filename, frame in file_map.items():
            _write_csv(frame, staging_dir / filename)
        os.replace(staging_dir, snapshot_dir)
    except Exception:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise
    return snapshot_dir


def _quality_report(audit: QualityAudit) -> pd.DataFrame:
    summary = audit.metrics.copy()
    summary.insert(0, "record_type", "dataset_summary")
    issues = audit.issues.copy()
    issues.insert(0, "record_type", "issue_detail")
    return pd.concat([summary, issues], ignore_index=True, sort=False)


def run_pipeline(
    raw_dir: str | Path = "data/raw",
    output_dir: str | Path = "outputs",
    db_path: str | Path = "data/ecommerce_dataops_automation.sqlite3",
    archive_dir: str | Path = "data/raw_archive",
) -> dict[str, object]:
    """Run the full pipeline and return observed row counts and reconciliation totals."""
    raw_path = Path(raw_dir).expanduser().resolve()
    out_path = Path(output_dir).expanduser().resolve()
    LOG.info("Loading four input CSVs from %s", raw_path)
    datasets, metadata = load_csv_files(raw_path)
    run_id, input_hash = _run_identity(metadata)
    archived = _archive_inputs(raw_path, Path(archive_dir).expanduser().resolve(), run_id, metadata)
    LOG.info("Run %s: archived exact inputs to %s", run_id, archived)
    warnings = validate_schemas(datasets)

    audit = audit_quality(datasets, warnings)
    cleaned, rejected = clean_datasets(datasets, audit)
    if not cleaned["customers"].shape[0] or not cleaned["products"].shape[0] or not cleaned["sales"].shape[0]:
        raise ValueError("Pipeline cannot publish: accepted customers, products, and sales must each contain rows.")
    reports = transform_datasets(cleaned)
    reconciled = reconcile_analytics(cleaned, reports)

    file_map = {
        "quality_report.csv": _quality_report(audit),
        "rejected_records.csv": rejected,
        "cleaned_sales.csv": reports["cleaned_sales"],
        "cleaned_customers.csv": cleaned["customers"],
        "cleaned_products.csv": cleaned["products"],
        "cleaned_marketing.csv": reports["cleaned_marketing"],
        "marketing_reconciliation.csv": reports["marketing_reconciliation"],
        "daily_sales.csv": reports["daily_sales"],
        "product_performance.csv": reports["product_performance"],
        "category_performance.csv": reports["category_performance"],
        "channel_performance.csv": reports["channel_performance"],
        "marketing_performance.csv": reports["marketing_performance"],
    }
    out_path.mkdir(parents=True, exist_ok=True)
    snapshot_dir = _write_report_snapshot(out_path, run_id, file_map)
    database = Database(db_path)
    database.publish_run(
        run_id=run_id, input_hash=input_hash, metadata=metadata, raw=datasets,
        cleaned=cleaned, rejected=rejected, analytics=reports,
    )
    # Keep the original flat paths for CLI users. The dashboard prefers the
    # complete run-scoped snapshot keyed by SQLite metadata, so a mirror failure
    # cannot make it combine report files from different runs.
    for filename, frame in file_map.items():
        _write_csv(frame, out_path / filename)

    result = {
        "run_id": run_id,
        "status": "published_with_rejections" if len(rejected) else "published",
        "input_hash": input_hash,
        "source_rows": {name: len(frame) for name, frame in datasets.items()},
        "accepted_rows": {name: len(frame) for name, frame in cleaned.items()},
        "rejected_rows": {name: len(rows) for name, rows in audit.rejected_rows.items()},
        "issue_count": len(audit.issues),
        "warning_count": int(audit.issues["severity"].eq("warning").sum()),
        "report_paths": {name: str(snapshot_dir / name) for name in file_map},
        "database_path": str(Path(db_path).expanduser().resolve()),
        "database_counts": database.table_counts(run_id),
        "reconciliation_cents": reconciled,
    }
    LOG.info("Pipeline completed: %s; rejected rows=%s", run_id, len(rejected))
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", default="data/raw")
    parser.add_argument("--output-dir", default="outputs")
    parser.add_argument("--db-path", default="data/ecommerce_dataops_automation.sqlite3")
    parser.add_argument("--archive-dir", default="data/raw_archive")
    parser.add_argument("--automation-output-dir", help="Lifecycle-event outbox directory; defaults to <output-dir>/automation")
    parser.add_argument("--no-automation-events", action="store_true", help="Run the core ETL CLI without lifecycle-event journaling")
    parser.add_argument("--log-level", default="INFO", choices=("DEBUG", "INFO", "WARNING", "ERROR"))
    args = parser.parse_args(argv)
    logging.basicConfig(level=getattr(logging, args.log_level), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    event_bridge = None
    if not args.no_automation_events:
        try:
            from .automation.pipeline_events import PipelineEventBridge

            event_dir = args.automation_output_dir or str(Path(args.output_dir) / "automation")
            event_bridge = PipelineEventBridge(event_dir)
            event_bridge.started()
        except Exception as exc:
            # The automation package is optional for core ETL execution.
            LOG.warning("Pipeline event bridge unavailable: error_type=%s", type(exc).__name__)
    try:
        result = run_pipeline(args.raw_dir, args.output_dir, args.db_path, args.archive_dir)
    except (DataLoadError, ValueError, OSError, RuntimeError, AssertionError, sqlite3.Error) as exc:
        if event_bridge is not None:
            event_bridge.failed()
        LOG.exception("Pipeline failed: %s", exc)
        return 1
    if event_bridge is not None:
        event_bridge.completed(result, report_root=args.output_dir)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
