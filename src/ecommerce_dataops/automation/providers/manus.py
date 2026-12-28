"""Outgoing Manus webhook adapter; no Manus API or credential lookup is performed."""

from ..webhook_client import WebhookClient, WebhookProvider


class ManusWebhookProvider(WebhookProvider):
    """Send versioned events to a user-configured Manus Webhook Trigger URL."""

    @classmethod
    def configured(cls, *, url: str, auth_header: str, auth_value: str, timeout_seconds=10, max_retries=3):
        from ..webhook_client import WebhookConfig
        return cls(WebhookClient(WebhookConfig(url, auth_header, auth_value, timeout_seconds, max_retries)))
