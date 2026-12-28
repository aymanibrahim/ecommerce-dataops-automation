"""Outgoing n8n webhook adapter; it does not configure or call the n8n API."""

from ..webhook_client import WebhookClient, WebhookProvider


class N8nWebhookProvider(WebhookProvider):
    """Send versioned events to a user-configured n8n Webhook node URL."""

    @classmethod
    def configured(cls, *, url: str, auth_header: str, auth_value: str, timeout_seconds=10, max_retries=3):
        from ..webhook_client import WebhookConfig
        return cls(WebhookClient(WebhookConfig(url, auth_header, auth_value, timeout_seconds, max_retries)))
