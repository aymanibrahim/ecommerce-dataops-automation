"""Small contracts shared by local and outgoing automation providers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol


@dataclass(frozen=True)
class DeliveryResult:
    event_id: str
    delivered: bool
    attempts: int = 0
    status_code: int | None = None
    error_code: str | None = None
    duplicate: bool = False


class AutomationProvider(Protocol):
    def deliver(self, event: Any) -> DeliveryResult: ...


class SchedulerAdapter(Protocol):
    def run(self, workflow_name: str, *, run_id: str | None = None) -> Mapping[str, Any]: ...
