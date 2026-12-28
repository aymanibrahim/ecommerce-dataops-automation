"""Deterministic workflows consuming only published run-scoped pipeline exports."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pandas as pd

WORKFLOW_NAMES = (
    "daily_business_intelligence", "data_quality_investigation",
    "marketing_performance", "weekly_executive_insights", "pull_request_review",
)


class WorkflowError(RuntimeError):
    """The requested workflow lacks a valid snapshot or input."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _cents(value: Any) -> int:
    try:
        amount = Decimal(str(value).strip())
        if not amount.is_finite():
            return 0
        return int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError, TypeError):
        return 0


def _number(value: Any) -> int:
    try:
        return int(Decimal(str(value).strip()))
    except (InvalidOperation, ValueError, TypeError):
        return 0


def _ratio(numerator: int, denominator: int, *, percent: bool = False, digits: int = 4):
    if denominator == 0:
        return None
    value = Decimal(numerator) / Decimal(denominator)
    if percent:
        value *= 100
    return float(value.quantize(Decimal("1").scaleb(-digits), rounding=ROUND_HALF_UP))


def _read_csv(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path, dtype="string", keep_default_na=False, encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError, pd.errors.EmptyDataError, pd.errors.ParserError) as exc:
        raise WorkflowError(f"Could not read required snapshot export {path.name}.") from exc


def resolve_snapshot(output_dir: str | Path, database_path: str | Path,
                     run_id: str | None = None) -> tuple[str, Path]:
    root = Path(output_dir).expanduser().resolve()
    runs = root / "runs"
    if run_id is not None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", run_id):
            raise WorkflowError("Invalid run_id format.")
        selected = run_id
    else:
        db_path = Path(database_path).expanduser().resolve()
        selected = None
        if db_path.is_file():
            uri = f"file:{quote(db_path.as_posix(), safe='/:')}?mode=ro"
            try:
                with sqlite3.connect(uri, uri=True, timeout=3) as db:
                    exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pipeline_runs'").fetchone()
                    if exists:
                        row = db.execute("SELECT run_id FROM pipeline_runs ORDER BY completed_at DESC,run_id DESC LIMIT 1").fetchone()
                        if row:
                            selected = str(row[0])
            except sqlite3.Error as exc:
                raise WorkflowError("Could not read pipeline run metadata; provide an explicit run_id.") from exc
        if selected is None and runs.is_dir():
            candidates = [p for p in runs.iterdir() if p.is_dir() and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", p.name)]
            if candidates:
                selected = max(candidates, key=lambda p: p.stat().st_mtime_ns).name
        if selected is None:
            raise WorkflowError("No published run snapshot found. Run `uv run --python 3.14.6 python scripts/run_pipeline.py` first or supply --run-id.")
    snapshot = runs / selected
    if not snapshot.is_dir():
        raise WorkflowError(f"Snapshot for run_id {selected!r} is missing: {snapshot}.")
    return selected, snapshot


def _require(snapshot: Path, filenames: tuple[str, ...]) -> dict[str, pd.DataFrame]:
    missing = [name for name in filenames if not (snapshot / name).is_file()]
    if missing:
        raise WorkflowError(f"Run snapshot is incomplete; missing exports: {', '.join(missing)}.")
    return {Path(name).stem: _read_csv(snapshot / name) for name in filenames}


def _safe_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _safe_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe_json(v) for v in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        if isinstance(value, float) and (value != value or value in (float("inf"), float("-inf"))):
            return None
        return value
    if hasattr(value, "item"):
        return _safe_json(value.item())
    return str(value)


def _markdown(title: str, report: dict[str, Any]) -> str:
    sections = [f"# {title}", "", f"- Run ID: `{report.get('run_id') or 'not applicable'}`",
                f"- Generated (UTC): `{report['generated_at']}`", ""]
    for key, label in (("facts", "Calculated facts"), ("data_quality_limits", "Data-quality limits"),
                       ("hypotheses", "Hypotheses (not verified)"),
                       ("recommended_investigations", "Recommended investigations"),
                       ("findings", "Static review findings"), ("scope", "Scope")):
        if key not in report:
            continue
        sections.extend([f"## {label}", "", "```json", json.dumps(report[key], indent=2, ensure_ascii=False, sort_keys=True), "```", ""])
    return "\n".join(sections).rstrip() + "\n"


def _write_report(automation_output_dir: str | Path, run_id: str | None,
                  stem: str, title: str, report: dict[str, Any]) -> dict[str, str]:
    folder = Path(automation_output_dir).expanduser().resolve() / (run_id or "pull_request_review")
    folder.mkdir(parents=True, exist_ok=True)
    json_path, md_path = folder / f"{stem}.json", folder / f"{stem}.md"
    json_path.write_text(json.dumps(_safe_json(report), indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    md_path.write_text(_markdown(title, report), encoding="utf-8")
    return {"json": str(json_path), "markdown": str(md_path)}


def daily_business_intelligence(snapshot: Path, run_id: str) -> dict[str, Any]:
    daily = _require(snapshot, ("daily_sales.csv",))["daily_sales"]
    valid = []
    for _, row in daily.iterrows():
        try:
            day = date.fromisoformat(str(row.get("order_date", "")))
        except ValueError:
            continue
        valid.append((day, row))
    valid.sort(key=lambda pair: pair[0])
    facts: dict[str, Any] = {"comparison_basis": "latest available sales date versus immediately preceding calendar date",
                             "latest_day": None, "comparator_day": None, "net_sales_change_cents": None,
                             "net_sales_change_pct": None, "completed_orders_change": None}
    if valid:
        latest_day, latest = valid[-1]
        facts["latest_day"] = {"date": latest_day.isoformat(), "net_sales_cents": _cents(latest.get("net_sales", 0)),
                               "completed_orders": _number(latest.get("completed_orders", 0)),
                               "units_sold": _number(latest.get("units_sold", 0))}
        previous = next(((day, row) for day, row in valid if day == latest_day - timedelta(days=1)), None)
        if previous:
            prev_day, prev = previous
            prev_cents, now_cents = _cents(prev.get("net_sales", 0)), _cents(latest.get("net_sales", 0))
            delta = now_cents - prev_cents
            facts["comparator_day"] = prev_day.isoformat()
            facts["net_sales_change_cents"] = delta
            facts["net_sales_change_pct"] = _ratio(delta, prev_cents, percent=True, digits=2)
            facts["completed_orders_change"] = _number(latest.get("completed_orders", 0)) - _number(prev.get("completed_orders", 0))
        else:
            facts["comparator_status"] = "No immediately preceding calendar-day row is available; no change is calculated."
    else:
        facts["comparator_status"] = "No completed-order daily rows are available in this snapshot."
    return {"workflow": "daily_business_intelligence", "run_id": run_id, "generated_at": _now(),
            "facts": facts, "hypotheses": [],
            "scope": "Uses the published daily_sales.csv; absent calendar dates are not treated as zero sales."}


def data_quality_investigation(snapshot: Path, run_id: str) -> dict[str, Any]:
    quality = _require(snapshot, ("quality_report.csv",))["quality_report"]
    summaries = quality[quality.get("record_type", pd.Series(dtype="string")).eq("dataset_summary")].copy()
    issues = quality[quality.get("record_type", pd.Series(dtype="string")).eq("issue_detail")].copy()
    source_rows = sum(_number(v) for v in summaries.get("source_rows", []))
    accepted = sum(_number(v) for v in summaries.get("accepted_rows", []))
    rejected = sum(_number(v) for v in summaries.get("rejected_rows", []))
    score = round(100 * accepted / source_rows, 2) if source_rows else 0.0
    grouped = []
    group_fields = [field for field in ("rule_code", "dataset", "field", "severity") if field in issues]
    if not issues.empty and group_fields:
        for keys, group in issues.groupby(group_fields, dropna=False, sort=True):
            if not isinstance(keys, tuple): keys = (keys,)
            entry = {field: ("" if pd.isna(value) else str(value)) for field, value in zip(group_fields, keys)}
            entry["finding_count"] = int(len(group))
            entry["affected_source_rows"] = int(group[[c for c in ("dataset", "source_row_number") if c in group]].drop_duplicates().shape[0]) if {"dataset", "source_row_number"}.issubset(group.columns) else int(len(group))
            entry["severity_level"] = {"error": "high", "warning": "medium"}.get(str(entry.get("severity", "")).lower(), "low")
            grouped.append(entry)
    severity_counts = {"error": 0, "warning": 0, "other": 0}
    for severity, count in issues.get("severity", pd.Series(dtype="string")).value_counts().items():
        key = str(severity).lower()
        severity_counts[key if key in ("error", "warning") else "other"] += int(count)
    return {"workflow": "data_quality_investigation", "run_id": run_id, "generated_at": _now(),
            "facts": {"source_rows": source_rows, "accepted_rows": accepted, "rejected_rows": rejected,
                      "quality_score_pct": score, "finding_count": int(len(issues)),
                      "severity_counts": severity_counts, "findings_by_rule_dataset_column": grouped},
            "hypotheses": [],
            "scope": "Findings are grouped aggregates; source records are not shown or changed. Issue findings can exceed rejected-row counts and groups may overlap."}


def marketing_performance(snapshot: Path, run_id: str) -> dict[str, Any]:
    marketing = _require(snapshot, ("marketing_performance.csv",))["marketing_performance"]
    impressions = sum(_number(v) for v in marketing.get("impressions", []))
    clicks = sum(_number(v) for v in marketing.get("clicks", []))
    conversions = sum(_number(v) for v in marketing.get("conversions", []))
    spend = sum(_cents(v) for v in marketing.get("spend", []))
    attributed = sum(_cents(v) for v in marketing.get("attributed_revenue", []))
    cpc_cents = int((Decimal(spend) / Decimal(clicks)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if clicks else None
    cost_conversion_cents = int((Decimal(spend) / Decimal(conversions)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if conversions else None
    facts = {"impressions": impressions, "clicks": clicks, "conversions": conversions,
             "spend_cents": spend, "platform_attributed_revenue_cents": attributed,
             "ctr_pct": _ratio(clicks, impressions, percent=True),
             "click_to_conversion_pct": _ratio(conversions, clicks, percent=True),
             "cost_per_click_cents": cpc_cents, "cost_per_conversion_cents": cost_conversion_cents,
             "platform_reported_roas": _ratio(attributed, spend),
             "denominator_semantics": "Zero denominator means unavailable (null), not zero."}
    for field in ("verified_revenue", "unverified_revenue"):
        facts[field + "_cents"] = sum(_cents(v) for v in marketing[field]) if field in marketing else None
    facts["verified_orders"] = sum(_number(v) for v in marketing["verified_orders"]) if "verified_orders" in marketing else None
    return {"workflow": "marketing_performance", "run_id": run_id, "generated_at": _now(),
            "facts": facts, "hypotheses": [],
            "scope": "Ratios use ratios of summed source totals from marketing_performance.csv. Verified amounts match unique completed sales, not campaign causality. Missing verification fields mean unavailable."}


def weekly_executive_insights(snapshot: Path, run_id: str) -> dict[str, Any]:
    frames = _require(snapshot, ("daily_sales.csv", "marketing_performance.csv", "quality_report.csv"))
    daily = frames["daily_sales"]
    dates = []
    for _, row in daily.iterrows():
        try: dates.append((date.fromisoformat(str(row.get("order_date", ""))), row))
        except ValueError: pass
    dates.sort(key=lambda pair: pair[0])
    latest = dates[-1][0] if dates else None
    window_start = latest - timedelta(days=6) if latest else None
    selected = [(d, r) for d, r in dates if window_start and window_start <= d <= latest]
    sales_cents = sum(_cents(r.get("net_sales", 0)) for _, r in selected)
    orders = sum(_number(r.get("completed_orders", 0)) for _, r in selected)
    units = sum(_number(r.get("units_sold", 0)) for _, r in selected)
    marketing = marketing_performance(snapshot, run_id)["facts"]
    quality_report = frames["quality_report"]
    summaries = quality_report[quality_report.get("record_type", pd.Series(dtype="string")).eq("dataset_summary")]
    source = sum(_number(v) for v in summaries.get("source_rows", []))
    accepted = sum(_number(v) for v in summaries.get("accepted_rows", []))
    rejected = sum(_number(v) for v in summaries.get("rejected_rows", []))
    quality_score = round(100 * accepted / source, 2) if source else 0.0
    facts = {"sales_period": {"start": window_start.isoformat() if window_start else None,
                              "end": latest.isoformat() if latest else None,
                              "available_daily_rows": len(selected), "net_sales_cents": sales_cents,
                              "completed_orders": orders, "units_sold": units,
                              "average_order_value_cents": int((Decimal(sales_cents) / Decimal(orders)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if orders else None},
             "marketing_source_snapshot": marketing,
             "data_quality": {"source_rows": source, "accepted_rows": accepted, "rejected_rows": rejected,
                              "quality_score_pct": quality_score}}
    limits = ["Sales covers the seven calendar days ending on the latest available sales date; missing dates are not imputed.",
              "Marketing totals cover the full run snapshot because the campaign performance export is run-aggregated, not weekly-dated.",
              "Estimated gross profit uses the same-run product catalog and is not accounting gross profit.",
              "Only matched revenue is verified against sales; it is not additional revenue."]
    recommendations = ["Investigate high-severity data-quality rules before interpreting trends.",
                       "Validate campaign attribution definitions before comparing platform revenue with sales."]
    return {"workflow": "weekly_executive_insights", "run_id": run_id, "generated_at": _now(),
            "facts": facts, "data_quality_limits": limits, "hypotheses": [],
            "recommended_investigations": recommendations}


_SECRET_PATTERN = re.compile(r"(?i)(?:api[_-]?key|secret|password|access[_-]?token|private[_-]?key)\s*[:=]\s*['\"]?[^\s'\"]+")
_EVAL_PATTERN = re.compile(r"\b(?:eval|exec)\s*\(")
_SHELL_PATTERN = re.compile(r"subprocess\.[A-Za-z_]+\s*\([^\n]*shell\s*=\s*True")
_SQL_PATTERN = re.compile(r"(?i)(?:execute|executemany)\s*\([^\n]*(?:\+|%\s*\()")


def pull_request_review(diff_path: str | Path) -> dict[str, Any]:
    path = Path(diff_path).expanduser()
    if not path.is_file():
        raise WorkflowError(f"Diff file does not exist: {path}.")
    if path.stat().st_size > 2_000_000:
        raise WorkflowError("Diff file exceeds the 2 MB static-review limit.")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise WorkflowError("Diff must be a readable UTF-8 text file.") from exc
    findings = []
    current_file = "unknown"
    new_line = 0
    for line in text.splitlines():
        if line.startswith("+++ "):
            candidate = line[4:].strip()
            if candidate == "/dev/null": current_file = "new file"
            else:
                candidate = candidate.removeprefix("b/")
                current_file = Path(candidate).name if Path(candidate).is_absolute() else candidate[:200]
        elif line.startswith("@@"):
            match = re.search(r"\+(\d+)", line)
            if match: new_line = int(match.group(1))
        elif line.startswith("+") and not line.startswith("+++"):
            added = line[1:]
            patterns = (("possible_hard_coded_secret", "high", _SECRET_PATTERN),
                        ("dynamic_code_execution", "high", _EVAL_PATTERN),
                        ("shell_true_subprocess", "high", _SHELL_PATTERN),
                        ("possible_sql_string_concatenation", "medium", _SQL_PATTERN))
            for code, severity, pattern in patterns:
                if pattern.search(added):
                    findings.append({"code": code, "severity": severity, "file": current_file,
                                     "new_file_line": new_line, "message": "Review this changed line manually; source text is intentionally omitted."})
            new_line += 1
        elif line.startswith(" "):
            new_line += 1
    findings.sort(key=lambda item: (item["file"], item["new_file_line"], item["code"]))
    return {"workflow": "pull_request_review", "run_id": None, "generated_at": _now(),
            "facts": {"diff_file": path.name, "findings_count": len(findings), "static_only": True,
                      "automatic_commenting": False, "automatic_merge": False},
            "findings": findings, "hypotheses": [],
            "scope": "Deterministic review of added unified-diff lines only. No repository access, comments, approvals, or merges are performed."}


def run_workflow(workflow_name: str, *, output_dir: str | Path = "outputs",
                 database_path: str | Path = "data/ecommerce_dataops_automation.sqlite3",
                 run_id: str | None = None, automation_output_dir: str | Path = "outputs/automation",
                 diff_path: str | Path | None = None) -> dict[str, Any]:
    if workflow_name not in WORKFLOW_NAMES:
        raise WorkflowError(f"Unknown workflow {workflow_name!r}. Choose one of: {', '.join(WORKFLOW_NAMES)}.")
    selected_id = run_id
    if workflow_name == "pull_request_review":
        if not diff_path:
            raise WorkflowError("pull_request_review requires --diff-path.")
        report = pull_request_review(diff_path)
    else:
        selected_id, snapshot = resolve_snapshot(output_dir, database_path, run_id)
        builders = {"daily_business_intelligence": daily_business_intelligence,
                    "data_quality_investigation": data_quality_investigation,
                    "marketing_performance": marketing_performance,
                    "weekly_executive_insights": weekly_executive_insights}
        report = builders[workflow_name](snapshot, selected_id)
    stems = {"daily_business_intelligence": ("daily_business_report", "Daily Business Intelligence"),
             "data_quality_investigation": ("data_quality_incident", "Data Quality Investigation"),
             "marketing_performance": ("marketing_performance_report", "Marketing Performance"),
             "weekly_executive_insights": ("weekly_executive_report", "Weekly Executive Insights"),
             "pull_request_review": ("pull_request_review", "Static Pull Request Review")}
    stem, title = stems[workflow_name]
    paths = _write_report(automation_output_dir, selected_id, stem, title, report)
    return {"workflow": workflow_name, "run_id": selected_id, "report": report, "paths": paths}
