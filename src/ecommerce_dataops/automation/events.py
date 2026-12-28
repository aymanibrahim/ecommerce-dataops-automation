"""Versioned automation event envelope and standard-library validation."""

from __future__ import annotations

import math
import re
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

EVENT_TYPES = frozenset({
    "pipeline.started", "pipeline.completed", "pipeline.failed",
    "data_quality.completed", "data_quality.critical_issue",
    "kpi.report_generated", "automation.completed", "automation.failed",
})
PROJECT = "ecommerce-dataops-automation"
_VERSION = "1.0"
_ALLOWED_DATA_KEYS = frozenset({"aggregate_counts", "metrics", "quality_summary", "report_paths", "workflow"})
_FORBIDDEN_KEY = re.compile(r"(?:customer|email|phone|address|password|secret|credential|token|raw_record|source_row_number|record_key|api_key|authorization)", re.I)
_SAFE_PATH = re.compile(r"^[A-Za-z0-9_.\-/]{1,256}$")
_SAFE_WORKFLOW = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_SAFE_ID = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


class EventValidationError(ValueError):
    """An event violates the version 1.0 contract or privacy boundary."""


def _validate_aggregate(value: Any, path: str = "data") -> None:
    if value is None or isinstance(value, (bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise EventValidationError(f"{path} contains a non-finite number")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str) or _FORBIDDEN_KEY.search(key):
                raise EventValidationError(f"{path} contains a disallowed field")
            _validate_aggregate(item, f"{path}.{key}")
        return
    if isinstance(value, (list, tuple)):
        if len(value) > 1000:
            raise EventValidationError(f"{path} contains too many values")
        for index, item in enumerate(value):
            _validate_aggregate(item, f"{path}[{index}]")
        return
    raise EventValidationError(f"{path} must contain numeric aggregate values only")


def _validate_data(data: Mapping[str, Any]) -> None:
    if set(data) - _ALLOWED_DATA_KEYS:
        raise EventValidationError("data may contain aggregate counts, metrics, quality summary, report paths, or workflow only")
    for key, value in data.items():
        if key == "report_paths":
            if not isinstance(value, Mapping):
                raise EventValidationError("report_paths must be an object")
            for name, path in value.items():
                if not isinstance(name, str) or not _SAFE_PATH.fullmatch(name) or ".." in name.split("/"):
                    raise EventValidationError("report path names must be safe relative paths")
                if not isinstance(path, str) or not _SAFE_PATH.fullmatch(path) or path.startswith(("/", "\\")) or ".." in path.split("/"):
                    raise EventValidationError("report paths must be safe relative paths")
        elif key == "workflow":
            if not isinstance(value, str) or not _SAFE_WORKFLOW.fullmatch(value):
                raise EventValidationError("workflow must be a safe workflow slug")
        else:
            if not isinstance(value, Mapping):
                raise EventValidationError(f"{key} must be an aggregate object")
            _validate_aggregate(value, f"data.{key}")


@dataclass(frozen=True)
class Event:
    event_id: str
    event_type: str
    event_version: str
    timestamp: str
    project: str
    execution_id: str
    run_id: str | None
    status: str
    data: Mapping[str, Any]

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, str) or not _SAFE_ID.fullmatch(self.event_id):
            raise EventValidationError("event_id must be a safe non-empty identifier")
        if not isinstance(self.event_type, str) or self.event_type not in EVENT_TYPES:
            raise EventValidationError("unsupported event_type")
        if self.event_version != _VERSION:
            raise EventValidationError("event_version must be 1.0")
        try:
            parsed = datetime.fromisoformat(self.timestamp.replace("Z", "+00:00"))
        except (ValueError, AttributeError) as exc:
            raise EventValidationError("timestamp must be an ISO-8601 UTC timestamp ending in Z") from exc
        if parsed.utcoffset() is None or parsed.utcoffset().total_seconds() != 0 or not self.timestamp.endswith("Z"):
            raise EventValidationError("timestamp must be an ISO-8601 UTC timestamp ending in Z")
        if self.project != PROJECT:
            raise EventValidationError("project must use the canonical project slug")
        if not isinstance(self.execution_id, str) or not _SAFE_ID.fullmatch(self.execution_id):
            raise EventValidationError("execution_id must be a safe non-empty identifier")
        if self.run_id is not None and (not isinstance(self.run_id, str) or not _SAFE_ID.fullmatch(self.run_id)):
            raise EventValidationError("run_id must be a string or null")
        if not isinstance(self.status, str) or not _SAFE_WORKFLOW.fullmatch(self.status):
            raise EventValidationError("status must be a safe stage-result slug")
        if not isinstance(self.data, Mapping):
            raise EventValidationError("data must be an object")
        _validate_data(self.data)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        import json
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True, allow_nan=False)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "Event":
        expected = {"event_id", "event_type", "event_version", "timestamp", "project", "execution_id", "run_id", "status", "data"}
        if set(value) != expected:
            raise EventValidationError("event envelope fields do not match version 1.0")
        return cls(**dict(value))


def create_event(event_type: str, *, execution_id: str, run_id: str | None = None,
                 status: str = "completed", data: Mapping[str, Any] | None = None,
                 event_id: str | None = None, timestamp: str | None = None) -> Event:
    stamp = timestamp or datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    return Event(event_id or str(uuid.uuid4()), event_type, _VERSION, stamp, PROJECT,
                 execution_id, run_id, status, data or {})
