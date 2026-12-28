"""Outbox-first dispatcher; delivery is not exactly-once across network boundaries."""

from __future__ import annotations

import json

from .events import Event
from .execution_log import ExecutionLog
from .interfaces import DeliveryResult
from .providers.local import LocalProvider
from .security import webhook_enabled


class Dispatcher:
    def __init__(self, outbox: ExecutionLog, provider=None, *, enabled: bool | None = None):
        self.outbox = outbox
        self.provider = provider or LocalProvider()
        self.enabled = webhook_enabled() if enabled is None else bool(enabled)

    def dispatch(self, event) -> DeliveryResult:
        inserted = self.outbox.enqueue(event)
        if not inserted:
            existing = self.outbox.get(event.event_id) or {}
            delivered = existing.get("status") == "delivered"
            return DeliveryResult(event.event_id, delivered=delivered, attempts=int(existing.get("attempts", 0)),
                                  status_code=existing.get("status_code"), error_code=existing.get("error_code"), duplicate=True)
        return self._deliver_persisted(event)

    def _deliver_persisted(self, event) -> DeliveryResult:
        if not self.enabled and not isinstance(self.provider, LocalProvider):
            error_code = getattr(self.provider, "error_code", "WEBHOOK_DISABLED")
            self.outbox.record_attempt(event.event_id, status="pending", attempts=0, error_code=error_code)
            return DeliveryResult(event.event_id, delivered=False, error_code=error_code)
        try:
            result = self.provider.deliver(event)
        except Exception:
            # A provider exception may include a URL, response, or credential.
            # Persist only a stable code and leave the same event_id replayable.
            result = DeliveryResult(event.event_id, delivered=False, attempts=1, error_code="PROVIDER_ERROR")
        self.outbox.record_attempt(event.event_id, status="delivered" if result.delivered else "retry",
                                   attempts=result.attempts, error_code=result.error_code,
                                   status_code=result.status_code)
        return result

    def replay_pending(self, limit: int = 100) -> list[DeliveryResult]:
        """Replay persisted pending/retry events; receivers must deduplicate event_id."""
        results = []
        for row in self.outbox.pending(limit):
            try:
                event = Event.from_dict(json.loads(row["payload_json"]))
            except (ValueError, TypeError, KeyError):
                self.outbox.record_attempt(row["event_id"], status="failed", attempts=int(row["attempts"]),
                                           error_code="INVALID_STORED_EVENT")
                results.append(DeliveryResult(row["event_id"], False, int(row["attempts"]),
                                              error_code="INVALID_STORED_EVENT"))
                continue
            result = self._deliver_persisted(event)
            results.append(result)
        return results
