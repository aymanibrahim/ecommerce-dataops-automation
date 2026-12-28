"""Data loading and calculation helpers for the Streamlit dashboard."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Mapping, Sequence
from urllib.parse import quote

import pandas as pd


class DashboardDataError(RuntimeError):
    """Raised when required pipeline exports are unavailable or unreadable."""


@dataclass(frozen=True)
class DashboardData:
    sales: pd.DataFrame
    customers: pd.DataFrame
    marketing: pd.DataFrame
    quality: pd.DataFrame
    rejected: pd.DataFrame
    product_performance: pd.DataFrame
    marketing_performance: pd.DataFrame
    latest_run: Mapping[str, Any] | None
    database_warning: str | None
    reconciliation: pd.DataFrame | None = None


OUTPUT_FILES = {
    "sales": "cleaned_sales.csv",
    "customers": "cleaned_customers.csv",
    "marketing": "cleaned_marketing.csv",
    "quality": "quality_report.csv",
    "rejected": "rejected_records.csv",
    "product_performance": "product_performance.csv",
    "marketing_performance": "marketing_performance.csv",
}
REQUIRED_COLUMNS = {
    "sales": {"order_date", "order_id", "customer_id", "order_status", "product_id", "product_name", "category", "net_sales", "estimated_gross_profit", "acquisition_channel", "currency_code"},
    "customers": {"customer_id"},
    "marketing": {"activity_date", "campaign_id", "campaign_name", "channel", "impressions", "clicks", "conversions", "spend_amount", "attributed_revenue", "currency_code"},
    "quality": {"record_type", "dataset", "source_rows", "accepted_rows", "rejected_rows", "issue_id", "rule_code", "severity"},
    "rejected": {"dataset", "source_row_number", "record_key", "rejection_reasons", "raw_record_json"},
    "product_performance": {"product_id", "product_name", "category", "net_sales"},
    "reconciliation": {"activity_date", "campaign_id", "order_id", "reported_revenue", "verified_revenue", "unverified_revenue", "reason"},
    "marketing_performance": {"campaign_id", "campaign_name", "channel", "spend", "attributed_revenue"},
}


def _read_frame(path: Path, dataset: str) -> pd.DataFrame:
    try:
        frame = pd.read_csv(path, dtype="string", keep_default_na=False, encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError, pd.errors.EmptyDataError, pd.errors.ParserError) as exc:
        raise DashboardDataError(f"Could not read pipeline export {path.name}: {exc}") from exc
    missing = REQUIRED_COLUMNS[dataset] - set(frame.columns)
    if missing:
        raise DashboardDataError(f"{path.name} is missing expected pipeline columns: {', '.join(sorted(missing))}.")
    return frame


def latest_run_metadata(database_path: str | Path) -> tuple[dict[str, Any] | None, str | None]:
    """Read latest pipeline-run metadata without creating a missing database."""
    path = Path(database_path).expanduser().resolve()
    if not path.is_file():
        return None, f"SQLite database not found at {path}. Showing available CSV exports; rerun the ETL to recreate the database."
    uri = f"file:{quote(path.as_posix(), safe='/:')}?mode=ro"
    try:
        with sqlite3.connect(uri, uri=True, timeout=3) as connection:
            connection.row_factory = sqlite3.Row
            table = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='pipeline_runs'"
            ).fetchone()
            if not table:
                return None, "The SQLite file has no pipeline_runs table. Showing CSV exports without run metadata."
            row = connection.execute(
                "SELECT run_id,status,completed_at,source_rows,accepted_rows,rejected_rows "
                "FROM pipeline_runs ORDER BY completed_at DESC,run_id DESC LIMIT 1"
            ).fetchone()
            if row is None:
                return None, "The SQLite database contains no completed pipeline run."
            return dict(row), None
    except sqlite3.Error as exc:
        return None, f"Could not read SQLite run metadata: {exc}. CSV exports remain available."


def load_dashboard_data(output_dir: str | Path, database_path: str | Path) -> DashboardData:
    directory = Path(output_dir).expanduser().resolve()
    latest, warning = latest_run_metadata(database_path)
    source_directory = directory
    if latest:
        run_directory = directory / "runs" / str(latest["run_id"])
        if run_directory.is_dir():
            source_directory = run_directory
    missing = [name for name in OUTPUT_FILES.values() if not (source_directory / name).is_file()]
    if missing:
        raise DashboardDataError(
            f"Pipeline exports are missing from {source_directory}: {', '.join(missing)}. "
            "Run `uv run --python 3.14.6 python scripts/run_pipeline.py` first."
        )
    frames = {
        key: _read_frame(source_directory / filename, key)
        for key, filename in OUTPUT_FILES.items()
    }
    ledger = source_directory / "marketing_reconciliation.csv"
    return DashboardData(
        reconciliation=_read_frame(ledger, "reconciliation") if ledger.is_file() else None,
        sales=frames["sales"],
        customers=frames["customers"],
        marketing=frames["marketing"],
        quality=frames["quality"],
        rejected=frames["rejected"],
        product_performance=frames["product_performance"],
        marketing_performance=frames["marketing_performance"],
        latest_run=latest,
        database_warning=warning,
    )


def available_date_bounds(frame: pd.DataFrame, field: str) -> tuple[Any, Any] | None:
    if frame.empty or field not in frame:
        return None
    dates = pd.to_datetime(frame[field], errors="coerce").dropna()
    if dates.empty:
        return None
    return dates.min().date(), dates.max().date()


def combined_date_bounds(*sources: tuple[pd.DataFrame, str]) -> tuple[Any, Any] | None:
    """Return the inclusive date extent across sales and campaign source dates."""
    bounds = [
        available_date_bounds(frame, field)
        for frame, field in sources
        if frame is not None
    ]
    valid_bounds = [item for item in bounds if item is not None]
    if not valid_bounds:
        return None
    return min(item[0] for item in valid_bounds), max(item[1] for item in valid_bounds)


def filter_date_range(frame: pd.DataFrame, field: str, start: Any, end: Any) -> pd.DataFrame:
    if frame.empty or field not in frame:
        return frame.iloc[0:0].copy() if frame.empty else frame.copy()
    dates = pd.to_datetime(frame[field], errors="coerce").dt.date
    mask = dates.notna() & (dates >= start) & (dates <= end)
    return frame.loc[mask].copy()


def filter_sales(frame: pd.DataFrame, start: Any, end: Any, channels: Sequence[str]) -> pd.DataFrame:
    result = filter_date_range(frame, "order_date", start, end)
    if "acquisition_channel" not in result:
        return result.iloc[0:0].copy()
    if not channels:
        return result.iloc[0:0].copy()
    return result[result["acquisition_channel"].isin(channels)].copy()


def money_to_cents(value: object) -> int:
    try:
        amount = Decimal(str(value).strip())
        if not amount.is_finite():
            return 0
        return int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError, TypeError):
        return 0


def sum_money_cents(values: Sequence[object] | pd.Series) -> int:
    return sum(money_to_cents(value) for value in values)


def format_money(cents: int | Decimal | None, currency: str = "USD") -> str:
    if cents is None:
        return "Not available"
    amount = Decimal(cents) / Decimal(100)
    return f"{currency} {amount:,.2f}"


def format_ratio(numerator: int, denominator: int, suffix: str = "%") -> str:
    if denominator == 0:
        return "Not available"
    ratio = Decimal(numerator) * Decimal(100) / Decimal(denominator)
    return f"{ratio.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP):,.1f}{suffix}"


def count_affected_rows(issues: pd.DataFrame, mask: pd.Series) -> int:
    subset = issues.loc[mask].copy()
    if subset.empty:
        return 0
    subset["source_row_number"] = pd.to_numeric(subset["source_row_number"], errors="coerce")
    subset = subset[subset["source_row_number"].fillna(0).gt(0)]
    return int(subset.drop_duplicates(["dataset", "source_row_number"]).shape[0])


def quality_metrics(quality_report: pd.DataFrame) -> dict[str, int | float]:
    summaries = quality_report[quality_report["record_type"].eq("dataset_summary")]
    issues = quality_report[quality_report["record_type"].eq("issue_detail")].copy()
    source = int(pd.to_numeric(summaries["source_rows"], errors="coerce").fillna(0).sum())
    valid = int(pd.to_numeric(summaries["accepted_rows"], errors="coerce").fillna(0).sum())
    rejected = int(pd.to_numeric(summaries["rejected_rows"], errors="coerce").fillna(0).sum())
    duplicate_mask = issues["rule_code"].isin(["KEY_DUPLICATE", "ORDER_ATTRIBUTE_CONFLICT"])
    missing_mask = issues["rule_code"].eq("VALUE_REQUIRED")
    fk_mask = issues["rule_code"].str.startswith("FK_", na=False)
    excluded = duplicate_mask | missing_mask | fk_mask | issues["severity"].eq("warning")
    invalid_mask = issues["severity"].eq("error") & ~excluded
    return {
        "source_records": source,
        "valid_records": valid,
        "rejected_records": rejected,
        "quality_score_pct": round(100 * valid / source, 2) if source else 0.0,
        "duplicate_records": count_affected_rows(issues, duplicate_mask),
        "missing_value_records": count_affected_rows(issues, missing_mask),
        "invalid_value_records": count_affected_rows(issues, invalid_mask),
        "referential_integrity_records": count_affected_rows(issues, fk_mask),
        "warning_findings": int(issues["severity"].eq("warning").sum()),
        "error_findings": int(issues["severity"].eq("error").sum()),
    }


def format_count(value: object) -> int:
    parsed = pd.to_numeric(value, errors="coerce")
    return int(parsed) if pd.notna(parsed) else 0
