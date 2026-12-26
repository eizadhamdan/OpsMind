"""Approach B: Gemini Decision models (gemini-decision-2 / -1) via the Decisions API."""
from __future__ import annotations

import time

from modules.judgments.backends.base import BackendResult, Judgment, expected_score, normalize
from modules.judgments.questions import QuestionSpec


class DecisionBackend:
    name = "decision"

    def judge(self, input_text: str, questions: list[QuestionSpec], model: str | None = None) -> BackendResult:
        from modules.gateway.gateway import get_gateway

        t = time.perf_counter()
        res = get_gateway().decide(input_text, {q.name: q.to_api() for q in questions}, model=model, purpose="judgment.decision")
        out = {}
        for q in questions:
            a = res.answers.get(q.name)
            if a is None:
                continue
            if q.type == "noul":
                p = float(a.noul or 0.0)
                out[q.name] = Judgment(q.name, "noul", p, {"yes": p, "no": 1 - p}, a.confidence)
            elif q.type == "choice":
                probs = normalize(a.probabilities, q.options()) if a.probabilities else {a.choice: 1.0}
                out[q.name] = Judgment(q.name, "choice", a.choice or max(probs, key=probs.get), probs, a.confidence)
            else:
                probs = normalize(a.probabilities, q.options()) if a.probabilities else {}
                out[q.name] = Judgment(q.name, "score", a.score if a.score is not None else expected_score(probs), probs, a.confidence)
        return BackendResult(self.name, res.model, out, (time.perf_counter() - t) * 1000, res.input_tokens, 0)
