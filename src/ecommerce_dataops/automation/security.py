"""Webhook defaults, bounds, and secret-safe formatting helpers."""

from __future__ import annotations

import os
from urllib.parse import urlsplit


def webhook_enabled(environ=None) -> bool:
    env = os.environ if environ is None else environ
    return str(env.get("WEBHOOK_ENABLED", "false")).strip().lower() in {"1", "true", "yes", "on"}


def bounded_timeout(value: object = 10) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        parsed = 10.0
    return min(30.0, max(0.2, parsed))


def bounded_retries(value: object = 3) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = 3
    return min(5, max(0, parsed))


def validate_webhook_url(url: str, *, allow_http_loopback: bool = False) -> str:
    parsed = urlsplit(url)
    if parsed.username or parsed.password or not parsed.hostname:
        raise ValueError("webhook URL must not contain embedded credentials")
    if parsed.scheme == "https":
        return url
    host = (parsed.hostname or "").lower()
    loopback = host == "localhost" or host == "::1" or host.startswith("127.")
    if parsed.scheme == "http" and allow_http_loopback and loopback:
        return url
    raise ValueError("webhook URL must use HTTPS (HTTP is allowed only for explicit loopback tests)")


def redact_secrets(message: object, secrets=()) -> str:
    text = str(message)
    for secret in secrets:
        if secret:
            text = text.replace(str(secret), "[REDACTED]")
    return text
