from __future__ import annotations

from ecommerce_dataops.automation.dispatcher import Dispatcher
from ecommerce_dataops.automation.events import create_event
from ecommerce_dataops.automation.execution_log import ExecutionLog


class _FailingProvider:
    def deliver(self, event):
        raise RuntimeError("token=do-not-log-this-secret")


def test_unexpected_provider_exception_is_redacted_and_event_remains_replayable(tmp_path, caplog):
    log = ExecutionLog(tmp_path / "automation.sqlite3")
    event = create_event("automation.completed", execution_id="exec", data={"workflow": "marketing_performance"})
    result = Dispatcher(log, _FailingProvider(), enabled=True).dispatch(event)

    assert not result.delivered
    assert result.error_code == "PROVIDER_ERROR"
    assert log.get(event.event_id)["status"] == "retry"
    assert log.pending()[0]["event_id"] == event.event_id
    assert "do-not-log-this-secret" not in caplog.text
