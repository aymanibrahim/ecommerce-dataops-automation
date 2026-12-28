"""Whitelisted aggregate-only event payload mappers."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping


def pipeline_payload(result: Mapping[str, Any], *, report_root: str | Path | None = None) -> dict[str, Any]:
    """Select only documented aggregate result fields; never forward arbitrary results."""
    counts: dict[str, int] = {}
    for field in ("source_rows", "accepted_rows", "rejected_rows"):
        raw = result.get(field, {})
        if isinstance(raw, Mapping):
            counts[field] = sum(int(value) for value in raw.values())
    for field in ("issue_count", "warning_count"):
        if field in result:
            counts[field] = int(result[field])
    metrics = result.get("reconciliation_cents", {})
    safe_metrics = {str(k): int(v) for k, v in metrics.items()} if isinstance(metrics, Mapping) else {}
    reports: dict[str, str] = {}
    raw_paths = result.get("report_paths", {})
    if isinstance(raw_paths, Mapping):
        root = Path(report_root).resolve() if report_root else None
        for name, raw_path in raw_paths.items():
            candidate = Path(str(raw_path))
            relative = candidate.relative_to(root).as_posix() if root and candidate.is_absolute() and candidate.resolve().is_relative_to(root) else candidate.name
            if not relative.startswith(("/", "\\")) and ".." not in relative.split("/"):
                reports[str(name)] = relative
    return {"aggregate_counts": counts, "metrics": safe_metrics, "report_paths": reports}
