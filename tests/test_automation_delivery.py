from __future__ import annotations

import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ecommerce_dataops.automation.dispatcher import Dispatcher
from ecommerce_dataops.automation.events import create_event
from ecommerce_dataops.automation.execution_log import ExecutionLog
from ecommerce_dataops.automation.providers.local import LocalProvider
from ecommerce_dataops.automation.security import bounded_retries, bounded_timeout, validate_webhook_url
from ecommerce_dataops.automation.webhook_client import WebhookClient, WebhookConfig


class _State:
    statuses = []
    requests = []
    slow = False
    response_body = b"opaque-secret-response"


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        _State.requests.append((dict(self.headers), body))
        if _State.slow:
            time.sleep(0.6)
        status = _State.statuses.pop(0) if _State.statuses else 200
        self.send_response(status)
        self.send_header("Content-Length", str(len(_State.response_body)))
        self.end_headers()
        try:
            self.wfile.write(_State.response_body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *_args):
        return


@pytest.fixture
def server():
    _State.statuses, _State.requests, _State.slow = [], [], False
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}/hook"
    httpd.shutdown()
    thread.join(timeout=2)
    httpd.server_close()


def _event(event_id="stable-id"):
    return create_event("automation.completed", execution_id="exec", event_id=event_id,
                        data={"workflow": "daily_business_intelligence", "aggregate_counts": {"n": 2}})


def test_local_provider_and_sqlite_outbox_deduplication_and_replay(tmp_path):
    log = ExecutionLog(tmp_path / "outbox.sqlite3")
    event = _event()
    first = Dispatcher(log, LocalProvider()).dispatch(event)
    second = Dispatcher(log, LocalProvider()).dispatch(event)
    assert first.delivered and not first.duplicate
    assert second.delivered and second.duplicate
    assert log.get(event.event_id)["status"] == "delivered"
    assert log.get(event.event_id)["attempts"] == 0
    assert log.pending() == []


def test_outbox_event_persists_once_even_before_retry(tmp_path):
    log = ExecutionLog(tmp_path / "outbox.sqlite3")
    event = _event()
    assert log.enqueue(event) is True
    assert log.enqueue(event) is False
    pending = log.pending()
    assert len(pending) == 1 and pending[0]["event_id"] == event.event_id
    log.record_attempt(event.event_id, status="retry", attempts=2, error_code="NETWORK_ERROR")
    assert log.pending()[0]["attempts"] == 2


def test_dispatcher_replays_pending_event_with_same_event_id(tmp_path):
    log = ExecutionLog(tmp_path / "outbox.sqlite3")
    event = _event()
    log.enqueue(event)
    log.record_attempt(event.event_id, status="retry", attempts=1, error_code="NETWORK_ERROR")
    results = Dispatcher(log, LocalProvider()).replay_pending()
    assert len(results) == 1
    assert results[0].event_id == event.event_id and results[0].delivered
    assert log.pending() == []
    assert log.get(event.event_id)["status"] == "delivered"


def test_http_auth_and_stable_idempotency_header(server):
    _State.statuses = [204]
    config = WebhookConfig(server, "X-Hook-Key", "test-auth-value", allow_http_loopback=True)
    result = WebhookClient(config, sleep=lambda _: None).send(_event())
    assert result.delivered and result.status_code == 204
    headers, body = _State.requests[0]
    normalized = {name.lower(): value for name, value in headers.items()}
    assert normalized["x-hook-key"] == "test-auth-value"
    assert normalized["idempotency-key"] == "stable-id"
    assert b"stable-id" in body


def test_retries_5xx_with_bounded_attempts_and_does_not_log_response_or_secret(server, caplog):
    _State.statuses = [503, 503, 503]
    _State.response_body = b"do-not-log-this-response-body"
    sleeps = []
    config = WebhookConfig(server, "Authorization", "Bearer very-secret-value", max_retries=1,
                           allow_http_loopback=True)
    with caplog.at_level(logging.WARNING):
        result = WebhookClient(config, sleep=sleeps.append).send(_event())
    assert not result.delivered and result.attempts == 2 and result.error_code == "HTTP_503"
    assert len(_State.requests) == 2 and sleeps == [1]
    assert all({k.lower(): v for k, v in headers.items()}["idempotency-key"] == "stable-id"
               for headers, _ in _State.requests)
    assert "very-secret-value" not in caplog.text
    assert "do-not-log-this-response-body" not in caplog.text


def test_non_retryable_4xx_is_attempted_once(server):
    _State.statuses = [400, 200]
    config = WebhookConfig(server, "X-Key", "configured", max_retries=3, allow_http_loopback=True)
    result = WebhookClient(config, sleep=lambda _: None).send(_event())
    assert result.status_code == 400 and result.attempts == 1
    assert len(_State.requests) == 1


def test_mock_server_timeout_and_network_retry_bound(server):
    _State.slow = True
    config = WebhookConfig(server, "X-Key", "configured", timeout_seconds=0.05,
                           max_retries=0, allow_http_loopback=True)
    result = WebhookClient(config, sleep=lambda _: None).send(_event())
    assert not result.delivered and result.attempts == 1
    assert result.error_code in {"TIMEOUT", "NETWORK_ERROR"}
    assert bounded_timeout(500) <= 30 and bounded_timeout(-1) >= 0.2
    assert bounded_retries(99) == 5 and bounded_retries(-1) == 0


def test_secure_url_policy_and_loopback_http_test_exception():
    with pytest.raises(ValueError):
        validate_webhook_url("http://example.test/hook", allow_http_loopback=True)
    with pytest.raises(ValueError):
        validate_webhook_url("https://user:password@example.test/hook")
    assert validate_webhook_url("http://127.0.0.1/hook", allow_http_loopback=True)
