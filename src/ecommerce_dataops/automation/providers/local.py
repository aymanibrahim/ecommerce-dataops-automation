"""Default local-only provider; it acknowledges persisted events without network I/O."""

from ..interfaces import DeliveryResult


class LocalProvider:
    def deliver(self, event):
        return DeliveryResult(event_id=event.event_id, delivered=True, attempts=0)
