from __future__ import annotations

import json
import os
import warnings
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_n8n_workflow_templates_are_valid_inactive_json_without_credentials():
    templates = sorted((ROOT / "integrations" / "n8n").glob("*.json"))
    assert {path.name for path in templates} == {
        "daily_business_intelligence.json",
        "data_quality_investigation.json",
    }
    for path in templates:
        workflow = json.loads(path.read_text(encoding="utf-8"))
        assert workflow["active"] is False
        assert workflow["nodes"]
        assert workflow["connections"]
        assert all("credentials" not in node for node in workflow["nodes"])
        assert "/ABSOLUTE/PATH/TO/REPOSITORY" in json.dumps(workflow)


def test_n8n_quality_template_validates_event_and_run_id_before_command():
    workflow = json.loads((ROOT / "integrations/n8n/data_quality_investigation.json").read_text(encoding="utf-8"))
    code = next(node["parameters"]["jsCode"] for node in workflow["nodes"] if node["type"] == "n8n-nodes-base.code")
    assert "event.event_version !== '1.0'" in code
    assert "event.event_type !== 'data_quality.completed'" in code
    assert "event.run_id" in code and "test(event.run_id)" in code


def _workflow_text(root: Path, *, require_active: bool) -> str:
    actual = root / ".github/workflows/tests.yml"
    portable = root / "integrations/github-actions/tests.yml"
    if actual.is_file():
        assert actual.read_bytes().replace(b"\r\n", b"\n") == portable.read_bytes().replace(b"\r\n", b"\n"), "Workflow copies differ"
        return actual.read_text(encoding="utf-8")
    message = "Missing .github/workflows/tests.yml. Restore it from integrations/github-actions/tests.yml before publishing."
    if require_active or (root / ".git").exists() or not portable.is_file():
        pytest.fail(message)
    warnings.warn(message + " Checking the portable template instead.", UserWarning, stacklevel=2)
    return portable.read_text(encoding="utf-8")


def test_workflow_copy_without_dotfiles(tmp_path):
    portable = tmp_path / "integrations/github-actions/tests.yml"
    portable.parent.mkdir(parents=True)
    portable.write_bytes((ROOT / "integrations/github-actions/tests.yml").read_bytes())
    with pytest.warns(UserWarning, match="Restore"):
        assert _workflow_text(tmp_path, require_active=False) == portable.read_text(encoding="utf-8")
    with pytest.raises(pytest.fail.Exception, match="Missing"):
        _workflow_text(tmp_path, require_active=True)
    (tmp_path / ".git").mkdir()
    with pytest.raises(pytest.fail.Exception, match="Missing"):
        _workflow_text(tmp_path, require_active=False)


def test_local_github_actions_template_uses_locked_uv_python_and_disables_delivery():
    workflow = _workflow_text(ROOT, require_active=os.getenv("GITHUB_ACTIONS") == "true")
    assert "permissions:" in workflow and "contents: read" in workflow
    assert 'WEBHOOK_ENABLED: "false"' in workflow
    assert "uv python install 3.14.6" in workflow
    assert "uv sync --python 3.14.6 --locked --group dev" in workflow
    assert "uv run --python 3.14.6 python -m pytest -q" in workflow
    assert "secrets." not in workflow
