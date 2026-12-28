"""Deterministic, non-LLM analysis over already-computed aggregate facts."""

from __future__ import annotations

from collections.abc import Mapping

from .interfaces import AnalysisResult


class DeterministicProvider:
    def analyze(self, sanitized_aggregate: Mapping) -> AnalysisResult:
        # The provider passes measured values through and never invents causality.
        facts = dict(sanitized_aggregate)
        return AnalysisResult(facts=facts, hypotheses=(),
                              narrative="Calculated facts are reported separately; no causal explanation is inferred.")
