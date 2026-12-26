from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

from modules.judgments.questions import QuestionSpec


@dataclass
class Judgment:
    name: str
    type: str
    value: Any  # p_yes for noul, label for choice, expected score for score
    probabilities: dict[str, float] = field(default_factory=dict)
    confidence: float = 0.0

    @property
    def p_yes(self) -> float:
        return float(self.probabilities.get("yes", self.value if isinstance(self.value, float) else 0.0))

    @property
    def label(self) -> str:
        """Discrete prediction used for accuracy metrics."""
        if self.type == "noul":
            return "yes" if self.p_yes >= 0.5 else "no"
        if self.type == "score":
            return max(self.probabilities, key=self.probabilities.get) if self.probabilities else str(round(float(self.value or 0)))
        return str(self.value)

    def to_dict(self) -> dict:
        return {**asdict(self), "label": self.label}


@dataclass
class BackendResult:
    backend: str
    model: str
    judgments: dict[str, Judgment]
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 1

    def to_dict(self) -> dict:
        return {"backend": self.backend, "model": self.model, "latency_ms": round(self.latency_ms, 1),
                "input_tokens": self.input_tokens, "output_tokens": self.output_tokens, "calls": self.calls,
                "judgments": {k: v.to_dict() for k, v in self.judgments.items()}}


class JudgmentBackend(Protocol):
    name: str

    def judge(self, input_text: str, questions: list[QuestionSpec], model: str | None = None) -> BackendResult: ...


def normalize(probs: dict[str, float], options: list[str]) -> dict[str, float]:
    p = {o: max(0.0, float(probs.get(o, 0.0))) for o in options}
    s = sum(p.values())
    return {o: (v / s if s else 1 / len(options)) for o, v in p.items()}


def expected_score(probs: dict[str, float]) -> float:
    return sum(float(k) * v for k, v in probs.items() if k.replace(".", "", 1).isdigit())
