"""Provider-independent analysis result contract."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol


@dataclass(frozen=True)
class AnalysisResult:
    facts: Mapping[str, Any]
    hypotheses: tuple[str, ...] = ()
    narrative: str = ""


class AnalysisProvider(Protocol):
    def analyze(self, sanitized_aggregate: Mapping[str, Any]) -> AnalysisResult: ...
