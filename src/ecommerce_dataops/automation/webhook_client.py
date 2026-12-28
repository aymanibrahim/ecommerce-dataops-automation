"""Minimal bounded HTTPS JSON sender with stable event idempotency."""

from __future__ import annotations

import json
import logging
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable, Mapping

from .interfaces import DeliveryResult
from .security import bounded_retries, bounded_timeout, validate_webhook_url

LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class WebhookConfig:
    url: str
    auth_header: str
    auth_value: str
    timeout_seconds: float = 10
    max_retries: int = 3
    allow_http_loopback: bool = False

    def __post_init__(self):
        validate_webhook_url(self.url, allow_http_loopback=self.allow_http_loopback)
        if not self.auth_header or "\r" in self.auth_header or "\n" in self.auth_header:
            raise ValueError("auth_header must be a valid configured header name")
        if "\r" in self.auth_value or "\n" in self.auth_value:
            raise ValueError("auth_value contains invalid header characters")


class WebhookClient:
    def __init__(self, config: WebhookConfig, *, opener=None, sleep: Callable[[float], None] = time.sleep):
        self.config = config
        self.opener = opener or urllib.request.urlopen
        self.sleep = sleep

    def send(self, event) -> DeliveryResult:
        body = event.to_json().encode("utf-8")
        headers = {"Content-Type": "application/json", "Idempotency-Key": event.event_id,
                   self.config.auth_header: self.config.auth_value}
        request = urllib.request.Request(self.config.url, data=body, headers=headers, method="POST")
        retries = bounded_retries(self.config.max_retries)
        timeout = bounded_timeout(self.config.timeout_seconds)
        attempt = 0
        while True:
            attempt += 1
            try:
                response = self.opener(request, timeout=timeout)
                try:
                    code = getattr(response, "status", None) or response.getcode()
                finally:
                    response.close()
                return DeliveryResult(event.event_id, True, attempt, int(code))
            except urllib.error.HTTPError as exc:
                code = int(exc.code)
                retryable = code == 429 or 500 <= code <= 599
                # Never read, log, or return the response body.
                try: exc.close()
                except Exception: pass
                if retryable and attempt <= retries:
                    self.sleep(min(2 ** (attempt - 1), 4))
                    continue
                LOG.warning("Webhook delivery failed: http_status=%s attempts=%s", code, attempt)
                return DeliveryResult(event.event_id, False, attempt, code, f"HTTP_{code}")
            except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
                retryable = True
                if retryable and attempt <= retries:
                    self.sleep(min(2 ** (attempt - 1), 4))
                    continue
                # Exception messages can include URLs or credentials: emit only a stable class code.
                code = "TIMEOUT" if isinstance(exc, (TimeoutError, socket.timeout)) else "NETWORK_ERROR"
                LOG.warning("Webhook delivery failed: error_code=%s attempts=%s", code, attempt)
                return DeliveryResult(event.event_id, False, attempt, None, code)


class WebhookProvider:
    def __init__(self, client: WebhookClient):
        self.client = client

    def deliver(self, event) -> DeliveryResult:
        return self.client.send(event)
