"""Environment-based optional provider selection with a local-first default."""

from __future__ import annotations

import os
from collections.abc import Mapping

from .dispatcher import Dispatcher
from .interfaces import DeliveryResult
from .providers.local import LocalProvider
from .providers.manus import ManusWebhookProvider
from .providers.n8n import N8nWebhookProvider
from .security import webhook_enabled


class DeferredProvider:
    """Keep an event pending without network I/O when delivery is unavailable."""

    def __init__(self, error_code: str):
        self.error_code = error_code

    def deliver(self, event) -> DeliveryResult:
        return DeliveryResult(event.event_id, False, attempts=0, error_code=self.error_code)


def provider_from_environment(environ: Mapping[str, str] | None = None):
    env = os.environ if environ is None else environ
    name = env.get("AUTOMATION_PROVIDER", "local").strip().lower()
    if name == "local":
        return LocalProvider()
    if name not in {"manus", "n8n"}:
        return DeferredProvider("UNKNOWN_PROVIDER")
    if not webhook_enabled(env):
        return DeferredProvider("WEBHOOK_DISABLED")

    url = env.get("AUTOMATION_WEBHOOK_URL", "")
    header = env.get("AUTOMATION_AUTH_HEADER", "")
    value = env.get("AUTOMATION_AUTH_VALUE", "")
    if not (url and header and value):
        return DeferredProvider("WEBHOOK_CONFIGURATION_ERROR")
    timeout = env.get("AUTOMATION_TIMEOUT_SECONDS", "10")
    retries = env.get("AUTOMATION_MAX_RETRIES", "3")
    provider_class = ManusWebhookProvider if name == "manus" else N8nWebhookProvider
    try:
        return provider_class.configured(
            url=url,
            auth_header=header,
            auth_value=value,
            timeout_seconds=timeout,
            max_retries=retries,
        )
    except (TypeError, ValueError):
        return DeferredProvider("WEBHOOK_CONFIGURATION_ERROR")


def dispatcher_from_environment(outbox, environ: Mapping[str, str] | None = None) -> Dispatcher:
    env = os.environ if environ is None else environ
    return Dispatcher(
        outbox,
        provider_from_environment(env),
        enabled=webhook_enabled(env),
    )
