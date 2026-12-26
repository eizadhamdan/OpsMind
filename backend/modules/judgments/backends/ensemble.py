"""Research: does combining the decision model with a generative LLM beat either alone?"""
from __future__ import annotations

from modules.judgments.backends.base import BackendResult, Judgment, expected_score, normalize
from modules.judgments.backends.decision import DecisionBackend
from modules.judgments.backends.llm import LLMBackend
from modules.judgments.questions import QuestionSpec


class EnsembleBackend:
    name = "ensemble"

    def __init__(self, weight_decision: float = 0.6):
        self.w = weight_decision

    def judge(self, input_text: str, questions: list[QuestionSpec], model: str | None = None,
              models: dict | None = None) -> BackendResult:
        models = models or {}
        a = DecisionBackend().judge(input_text, questions, models.get("decision"))
        b = LLMBackend().judge(input_text, questions, models.get("fast"))
        out = {}
        for q in questions:
            ja, jb = a.judgments.get(q.name), b.judgments.get(q.name)
            if not ja or not jb:
                out[q.name] = ja or jb
                continue
            probs = normalize({o: self.w * ja.probabilities.get(o, 0) + (1 - self.w) * jb.probabilities.get(o, 0)
                               for o in q.options()}, q.options())
            conf = self.w * ja.confidence + (1 - self.w) * jb.confidence
            value = probs["yes"] if q.type == "noul" else (expected_score(probs) if q.type == "score" else max(probs, key=probs.get))
            out[q.name] = Judgment(q.name, q.type, value, probs, conf)
        return BackendResult(self.name, f"{a.model}+{b.model}", out, a.latency_ms + b.latency_ms,
                             a.input_tokens + b.input_tokens, b.output_tokens, a.calls + b.calls)
