from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class LLMResult:
    text: str = ""
    parsed: Any = None
    function_calls: list[dict[str, Any]] = field(default_factory=list)
    raw_content: Any = None  # provider-native content (kept for tool-calling history)
    model: str = ""
    model_version: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0
    latency_ms: float = 0.0
    cache_hit: bool = False
    finish_reason: str = ""


@dataclass
class DecisionAnswer:
    name: str
    type: str  # noul | choice | score
    noul: float | None = None
    choice: str | None = None
    score: float | None = None
    probabilities: dict[str, float] = field(default_factory=dict)
    legend: dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


@dataclass
class DecisionResult:
    answers: dict[str, DecisionAnswer]
    model: str = ""
    input_tokens: int = 0
    latency_ms: float = 0.0
    cache_hit: bool = False
    score_emulated: bool = False


class GatewayError(RuntimeError):
    pass


class RetryableProviderError(RuntimeError):
    pass
