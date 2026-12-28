from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from ecommerce_dataops.automation.workflows import (
    WORKFLOW_NAMES, WorkflowError, daily_business_intelligence,
    marketing_performance, pull_request_review, resolve_snapshot, run_workflow,
)


@pytest.fixture
def snapshot_tree(tmp_path):
    output = tmp_path / "outputs"
    run_id = "run_0123456789abcdefabcd"
    snapshot = output / "runs" / run_id
    snapshot.mkdir(parents=True)
    pd.DataFrame([
        {"order_date": "2026-12-24", "completed_orders": "3", "units_sold": "4", "net_sales": "20.00"},
        {"order_date": "2026-12-25", "completed_orders": "2", "units_sold": "2", "net_sales": "15.25"},
    ]).to_csv(snapshot / "daily_sales.csv", index=False)
    pd.DataFrame([
        {"campaign_id": "synthetic-campaign-A", "campaign_name": "Example", "channel": "search", "impressions": "0", "clicks": "0", "conversions": "0", "spend": "0.00", "attributed_revenue": "0.00"},
        {"campaign_id": "synthetic-campaign-B", "campaign_name": "Example2", "channel": "social", "impressions": "100", "clicks": "10", "conversions": "2", "spend": "5.00", "attributed_revenue": "11.00"},
    ]).to_csv(snapshot / "marketing_performance.csv", index=False)
    pd.DataFrame([
        {"record_type": "dataset_summary", "dataset": "sales", "source_rows": "10", "accepted_rows": "8", "rejected_rows": "2", "issue_count": "2", "quality_score_pct": "80", "issue_id": "", "source_row_number": "", "record_key": "", "field": "", "rule_code": "", "severity": "", "raw_value": ""},
        {"record_type": "issue_detail", "dataset": "sales", "source_rows": "", "accepted_rows": "", "rejected_rows": "", "issue_count": "", "quality_score_pct": "", "issue_id": "i1", "source_row_number": "3", "record_key": "PRIVATE-ROW-KEY", "field": "order_date", "rule_code": "VALUE_INVALID_DATE", "severity": "error", "raw_value": "PRIVATE_RAW_VALUE"},
        {"record_type": "issue_detail", "dataset": "sales", "source_rows": "", "accepted_rows": "", "rejected_rows": "", "issue_count": "", "quality_score_pct": "", "issue_id": "i2", "source_row_number": "4", "record_key": "PRIVATE-ROW-KEY2", "field": "order_date", "rule_code": "VALUE_INVALID_DATE", "severity": "error", "raw_value": "PRIVATE_RAW_VALUE2"},
    ]).to_csv(snapshot / "quality_report.csv", index=False)
    return output, run_id, snapshot, tmp_path / "automation"


def test_daily_report_uses_immediate_calendar_comparator_and_percentage(snapshot_tree):
    _, run_id, snapshot, _ = snapshot_tree
    report = daily_business_intelligence(snapshot, run_id)
    assert report["facts"]["latest_day"]["date"] == "2026-12-25"
    assert report["facts"]["comparator_day"] == "2026-12-24"
    assert report["facts"]["net_sales_change_cents"] == -475
    assert report["facts"]["net_sales_change_pct"] is not None
    assert report["hypotheses"] == []


def test_daily_missing_comparator_does_not_invent_change(snapshot_tree):
    _, run_id, snapshot, _ = snapshot_tree
    pd.DataFrame([{"order_date": "2026-12-25", "completed_orders": "1", "units_sold": "1", "net_sales": "0.00"}]).to_csv(snapshot / "daily_sales.csv", index=False)
    facts = daily_business_intelligence(snapshot, run_id)["facts"]
    assert facts["comparator_day"] is None
    assert facts["net_sales_change_cents"] is None
    assert "No immediately preceding" in facts["comparator_status"]


def test_marketing_ratio_of_sums_and_zero_denominators(snapshot_tree):
    _, run_id, snapshot, _ = snapshot_tree
    facts = marketing_performance(snapshot, run_id)["facts"]
    assert facts["impressions"] == 100 and facts["clicks"] == 10
    assert facts["ctr_pct"] == 10.0
    assert facts["cost_per_click_cents"] == 50
    assert facts["platform_reported_roas"] == 2.2
    frame = pd.DataFrame([{"impressions": "0", "clicks": "0", "conversions": "0", "spend": "0.00", "attributed_revenue": "0.00"}])
    frame.to_csv(snapshot / "marketing_performance.csv", index=False)
    zero = marketing_performance(snapshot, run_id)["facts"]
    assert zero["ctr_pct"] is None and zero["click_to_conversion_pct"] is None
    assert zero["cost_per_conversion_cents"] is None and zero["platform_reported_roas"] is None


def test_all_five_workflows_write_json_and_markdown_outputs(snapshot_tree):
    output, run_id, _, automation_dir = snapshot_tree
    diff = output.parent / "sample.diff"
    diff.write_text("diff --git a/src/example.py b/src/example.py\n+++ b/src/example.py\n@@ -1,0 +1,2 @@\n+print('safe')\n+eval(user_input)\n", encoding="utf-8")
    for workflow in WORKFLOW_NAMES:
        result = run_workflow(workflow, output_dir=output, database_path=output.parent / "missing.db",
                              run_id=None if workflow == "pull_request_review" else run_id,
                              automation_output_dir=automation_dir,
                              diff_path=diff if workflow == "pull_request_review" else None)
        for path in result["paths"].values():
            assert Path(path).is_file()
            assert Path(path).stat().st_size > 0
        parsed = json.loads(Path(result["paths"]["json"]).read_text(encoding="utf-8"))
        assert parsed["workflow"] == workflow
        assert parsed.get("hypotheses") == []


def test_data_quality_output_aggregates_findings_and_omits_raw_values(snapshot_tree):
    output, run_id, _, automation_dir = snapshot_tree
    result = run_workflow("data_quality_investigation", output_dir=output, run_id=run_id,
                          automation_output_dir=automation_dir)
    text = Path(result["paths"]["json"]).read_text() + Path(result["paths"]["markdown"]).read_text()
    assert "PRIVATE_RAW_VALUE" not in text and "PRIVATE-ROW-KEY" not in text
    assert "high" in text and "VALUE_INVALID_DATE" in text


def test_pr_review_is_static_redacts_line_content_and_ignores_removed_code(tmp_path):
    diff = tmp_path / "change.patch"
    diff.write_text("diff --git a/app.py b/app.py\n+++ b/app.py\n@@ -1 +1,3 @@\n-API_KEY = 'removed-old-value'\n+api_key = 'sk_sensitive_not_reported'\n+eval(user_input)\n", encoding="utf-8")
    report = pull_request_review(diff)
    assert report["facts"]["automatic_commenting"] is False
    assert report["facts"]["automatic_merge"] is False
    assert {item["code"] for item in report["findings"]} == {"possible_hard_coded_secret", "dynamic_code_execution"}
    text = json.dumps(report)
    assert "sk_sensitive_not_reported" not in text
    assert "removed-old-value" not in text
    assert all("source text is intentionally omitted" in item["message"] for item in report["findings"])


def test_snapshot_missing_and_explicit_snapshot_errors_are_clear(tmp_path):
    with pytest.raises(WorkflowError, match="No published run snapshot"):
        resolve_snapshot(tmp_path / "empty", tmp_path / "missing.db")
    with pytest.raises(WorkflowError, match="is missing"):
        resolve_snapshot(tmp_path / "outputs", tmp_path / "missing.db", "run_missing")
    with pytest.raises(WorkflowError, match="Invalid run_id"):
        resolve_snapshot(tmp_path / "outputs", tmp_path / "missing.db", "../../unsafe")


def test_latest_run_comes_from_database_metadata(snapshot_tree, tmp_path):
    output, run_id, snapshot, _ = snapshot_tree
    import sqlite3
    db_path = tmp_path / "runs.db"
    with sqlite3.connect(db_path) as db:
        db.execute("CREATE TABLE pipeline_runs(run_id TEXT,completed_at TEXT)")
        db.execute("INSERT INTO pipeline_runs VALUES (?,?)", (run_id, "2026-12-25T00:00:00Z"))
    selected, path = resolve_snapshot(output, db_path)
    assert selected == run_id and path == snapshot
