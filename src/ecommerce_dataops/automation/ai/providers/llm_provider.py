"""Inert opt-in LLM adapter boundary.

No environment variables are read and no network request is made by this package.
A caller must explicitly provide endpoint, key, and a transport; tests can inject
an in-memory transport. Payloads are limited to aggregate scalar structures.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from urllib.parse import urlsplit

from ..interfaces import AnalysisResult

_SAFE_KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")


class LLMProvider:
    def __init__(self, *, endpoint: str, api_key: str, transport=None):
        parsed = urlsplit(endpoint)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("LLM endpoint must be an explicit HTTPS URL")
        if not api_key:
            raise ValueError("LLM API key must be supplied explicitly")
        self.endpoint = endpoint
        self._api_key = api_key
        self.transport = transport

    @staticmethod
    def _aggregate_only(value, depth=0):
        if depth > 8:
            raise ValueError("aggregate payload is too deeply nested")
        forbidden = ("customer", "email", "phone", "address", "raw", "record", "secret", "token", "password")
        if isinstance(value, Mapping):
            safe = {}
            for key, item in value.items():
                if not isinstance(key, str) or not _SAFE_KEY.fullmatch(key) or any(word in key.lower() for word in forbidden):
                    raise ValueError("PII or sensitive fields are not allowed in model input")
                safe[str(key)] = LLMProvider._aggregate_only(item, depth + 1)
            return safe
        if isinstance(value, (list, tuple)):
            return [LLMProvider._aggregate_only(item, depth + 1) for item in value]
        if value is None or isinstance(value, (int, float, bool)):
            return value
        raise ValueError("model input must contain numeric aggregate values only; free text is not transmitted")

    def analyze(self, sanitized_aggregate: Mapping) -> AnalysisResult:
        if self.transport is None:
            raise RuntimeError("LLM adapter is not configured for transport; no request was sent")
        safe = self._aggregate_only(sanitized_aggregate)
        response = self.transport(endpoint=self.endpoint, api_key=self._api_key, payload=safe)
        if isinstance(response, AnalysisResult):
            return response
        if not isinstance(response, Mapping):
            raise ValueError("LLM transport returned an invalid response")
        return AnalysisResult(facts=response.get("facts", safe),
                              hypotheses=tuple(response.get("hypotheses", ())),
                              narrative=str(response.get("narrative", "")))
