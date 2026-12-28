from __future__ import annotations

import json

import pytest

from ecommerce_dataops.automation.events import EVENT_TYPES, Event, EventValidationError, create_event
from ecommerce_dataops.automation.payloads import pipeline_payload


def test_all_event_types_have_schema_utc_timestamp_and_unique_ids():
    events = [create_event(name, execution_id="exec-1", run_id="run_abc") for name in sorted(EVENT_TYPES)]
    assert len({event.event_id for event in events}) == len(EVENT_TYPES)
    for event in events:
        payload = json.loads(event.to_json())
        assert set(payload) == {"event_id", "event_type", "event_version", "timestamp", "project", "execution_id", "run_id", "status", "data"}
        assert payload["event_version"] == "1.0"
        assert payload["timestamp"].endswith("Z")
        assert Event.from_dict(payload) == event


def test_event_rejects_invalid_version_timestamp_type_and_extra_fields():
    with pytest.raises(EventValidationError):
        create_event("unknown.event", execution_id="e")
    with pytest.raises(EventValidationError):
        create_event("pipeline.completed", execution_id="e", timestamp="2026-01-01T12:00:00+02:00")
    with pytest.raises(EventValidationError):
        create_event("pipeline.completed", execution_id="e", timestamp="2026-01-01T00:00:00+00:00")
    payload = create_event("pipeline.completed", execution_id="e").to_dict()
    payload["event_version"] = "2.0"
    with pytest.raises(EventValidationError):
        Event.from_dict(payload)
    payload = create_event("pipeline.completed", execution_id="e").to_dict()
    payload["unapproved"] = True
    with pytest.raises(EventValidationError):
        Event.from_dict(payload)


def test_event_rejects_customer_rows_secrets_absolute_paths_and_non_json_values():
    for unsafe in (
        {"aggregate_counts": {"source_row_number": 4}},
        {"metrics": {"customer_email": "user@example.test"}},
        {"metrics": {"revenue": "sk_test_do_not_send"}},
        {"report_paths": {"report": "/etc/passwd"}},
        {"report_paths": {"report": "../private.csv"}},
        {"workflow": object()},
    ):
        with pytest.raises(EventValidationError):
            create_event("automation.completed", execution_id="e", data=unsafe)


def test_pipeline_payload_whitelists_aggregate_values_and_relative_paths():
    result = {
        "run_id": "run_123", "source_rows": {"sales": 5, "customers": 2},
        "accepted_rows": {"sales": 4, "customers": 2}, "rejected_rows": {"sales": 1},
        "issue_count": 3, "warning_count": 1,
        "reconciliation_cents": {"net_sales": 1234},
        "report_paths": {"quality_report.csv": "/tmp/outputs/runs/run_123/quality_report.csv"},
        "raw_rows": [{"email": "ignored@example.test"}], "secret": "never copied",
    }
    data = pipeline_payload(result, report_root="/tmp/outputs")
    assert data["aggregate_counts"]["source_rows"] == 7
    assert data["metrics"] == {"net_sales": 1234}
    assert "raw_rows" not in json.dumps(data)
    event = create_event("pipeline.completed", execution_id="e", run_id="run_123", data=data)
    assert "ignored@example.test" not in event.to_json()
