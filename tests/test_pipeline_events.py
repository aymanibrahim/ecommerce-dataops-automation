from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from ecommerce_dataops import pipeline
from ecommerce_dataops.automation.config import DeferredProvider, provider_from_environment
from ecommerce_dataops.automation.dispatcher import Dispatcher
from ecommerce_dataops.automation.events import create_event
from ecommerce_dataops.automation.execution_log import ExecutionLog
from ecommerce_dataops.automation.pipeline_events import PipelineEventBridge
from ecommerce_dataops.automation.providers.local import LocalProvider


def _result(output_dir: Path) -> dict[str, object]:
    run_id = "run_0123456789abcdefabcd"
    snapshot = output_dir / "runs" / run_id
    return {
        "run_id": run_id,
        "status": "published_with_rejections",
        "source_rows": {"sales": 10, "customers": 2},
        "accepted_rows": {"sales": 8, "customers": 2},
        "rejected_rows": {"sales": 2, "customers": 0},
        "issue_count": 3,
        "warning_count": 1,
        "reconciliation_cents": {"net_sales": 12500},
        "report_paths": {"quality_report.csv": str(snapshot / "quality_report.csv")},
    }


def _event_rows(path: Path):
    with sqlite3.connect(path) as db:
        return db.execute(
            "SELECT event_type,status,payload_json FROM event_outbox ORDER BY created_at,event_id"
        ).fetchall()


def test_provider_selection_defaults_local_and_defers_disabled_external_delivery(tmp_path):
    local = provider_from_environment({})
    assert isinstance(local, LocalProvider)

    external_disabled = provider_from_environment({"AUTOMATION_PROVIDER": "manus", "WEBHOOK_ENABLED": "false"})
    assert isinstance(external_disabled, DeferredProvider)
    assert external_disabled.error_code == "WEBHOOK_DISABLED"

    log = ExecutionLog(tmp_path / "outbox.sqlite3")
    event = create_event("automation.completed", execution_id="exec", data={"workflow": "weekly_executive_insights"})
    result = Dispatcher(log, external_disabled, enabled=False).dispatch(event)
    assert not result.delivered and result.error_code == "WEBHOOK_DISABLED"
    assert log.pending()[0]["event_id"] == event.event_id


def test_incomplete_enabled_webhook_configuration_is_safe_and_deferred():
    provider = provider_from_environment({
        "AUTOMATION_PROVIDER": "n8n",
        "WEBHOOK_ENABLED": "true",
        "AUTOMATION_WEBHOOK_URL": "https://n8n.example.invalid/hook",
    })
    assert isinstance(provider, DeferredProvider)
    assert provider.error_code == "WEBHOOK_CONFIGURATION_ERROR"


def test_pipeline_event_bridge_emits_aggregate_lifecycle_events(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATION_PROVIDER", "local")
    monkeypatch.setenv("WEBHOOK_ENABLED", "false")
    automation_dir = tmp_path / "automation"
    output_dir = tmp_path / "outputs"
    bridge = PipelineEventBridge(automation_dir)
    bridge.started()
    bridge.completed(_result(output_dir), report_root=output_dir)

    rows = _event_rows(automation_dir / "automation.sqlite3")
    assert {row[0] for row in rows} == {
        "pipeline.started", "pipeline.completed", "data_quality.completed", "kpi.report_generated"
    }
    completed = next(json.loads(row[2]) for row in rows if row[0] == "pipeline.completed")
    assert completed["data"]["aggregate_counts"]["source_rows"] == 12
    assert completed["data"]["aggregate_counts"]["rejected_rows"] == 2
    assert completed["data"]["metrics"]["net_sales"] == 12500
    assert completed["data"]["report_paths"]["quality_report.csv"] == "runs/run_0123456789abcdefabcd/quality_report.csv"
    assert "raw_record" not in completed["data"]


def test_pipeline_cli_journals_success_and_failure_but_keeps_return_behavior(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AUTOMATION_PROVIDER", "local")
    monkeypatch.setenv("WEBHOOK_ENABLED", "false")
    output_dir = tmp_path / "outputs"
    auto_dir = tmp_path / "automation"
    monkeypatch.setattr(pipeline, "run_pipeline", lambda *args: _result(output_dir))

    success = pipeline.main([
        "--raw-dir", str(tmp_path / "raw"), "--output-dir", str(output_dir),
        "--db-path", str(tmp_path / "db.sqlite3"), "--archive-dir", str(tmp_path / "archive"),
        "--automation-output-dir", str(auto_dir),
    ])
    assert success == 0
    assert json.loads(capsys.readouterr().out)["status"] == "published_with_rejections"
    success_events = _event_rows(auto_dir / "automation.sqlite3")
    assert {row[0] for row in success_events} >= {"pipeline.started", "pipeline.completed", "data_quality.completed"}

    monkeypatch.setattr(pipeline, "run_pipeline", lambda *args: (_ for _ in ()).throw(ValueError("synthetic failure")))
    failure = pipeline.main([
        "--output-dir", str(output_dir), "--automation-output-dir", str(auto_dir),
    ])
    assert failure == 1
    capsys.readouterr()
    rows = _event_rows(auto_dir / "automation.sqlite3")
    assert any(row[0] == "pipeline.failed" for row in rows)
