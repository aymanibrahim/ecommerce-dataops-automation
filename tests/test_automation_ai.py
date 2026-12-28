from __future__ import annotations

import pytest

from ecommerce_dataops.automation.ai.deterministic import DeterministicProvider
from ecommerce_dataops.automation.ai.interfaces import AnalysisResult
from ecommerce_dataops.automation.ai.providers.llm_provider import LLMProvider


def test_deterministic_provider_keeps_facts_separate_from_hypotheses():
    result = DeterministicProvider().analyze({"net_sales_cents": 123})
    assert result.facts == {"net_sales_cents": 123}
    assert result.hypotheses == ()


def test_llm_adapter_requires_explicit_https_endpoint_key_and_injected_transport():
    with pytest.raises(ValueError):
        LLMProvider(endpoint="https://model.example", api_key="")
    with pytest.raises(ValueError):
        LLMProvider(endpoint="http://model.example", api_key="provided")
    adapter = LLMProvider(endpoint="https://model.example/v1", api_key="caller-key")
    with pytest.raises(RuntimeError, match="no request was sent"):
        adapter.analyze({"count": 3})
    seen = {}
    def mock_transport(**kwargs):
        seen.update(kwargs)
        return {"facts": kwargs["payload"], "hypotheses": ["possible"]}
    adapter = LLMProvider(endpoint="https://model.example/v1", api_key="caller-key", transport=mock_transport)
    result = adapter.analyze({"counts": {"source_rows": 3}})
    assert result.hypotheses == ("possible",)
    assert seen["api_key"] == "caller-key"
    with pytest.raises(ValueError, match="PII or sensitive"):
        adapter.analyze({"customer_email": "private@example.test"})
    with pytest.raises(ValueError, match="numeric aggregate values only"):
        adapter.analyze({"description": "private@example.test"})
