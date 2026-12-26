"""Approach A: generative LLM -> structured JSON (verbalized probabilities) -> validation."""
from __future__ import annotations

import json
import time

from pydantic import BaseModel

from modules.judgments.backends.base import BackendResult, Judgment, expected_score, normalize
from modules.judgments.questions import QuestionSpec


class OptionProb(BaseModel):
    option: str
    probability: float


class LLMQAnswer(BaseModel):
    name: str
    options: list[OptionProb]
    confidence: float


class LLMAnswers(BaseModel):
    answers: list[LLMQAnswer]


class LLMBackend:
    name = "llm"

    def judge(self, input_text: str, questions: list[QuestionSpec], model: str | None = None) -> BackendResult:
        from modules.gateway.gateway import get_gateway
        from modules.gateway.prompts import get_prompt

        p = get_prompt("llm_judge")
        qjson = json.dumps([{"name": q.name, "type": q.type, "question": q.instructions, "options": q.options(),
                             "option_descriptions": q.criteria or None} for q in questions])
        t = time.perf_counter()
        parsed, res = get_gateway().generate_json(LLMAnswers, role="fast", model=model, prompt=p.render(questions=qjson, input=input_text),
                                                  prompt_ref=p, purpose="judgment.llm", temperature=0.0)
        by_name = {a.name: a for a in parsed.answers}
        out = {}
        for q in questions:
            a = by_name.get(q.name)
            raw = {o.option: o.probability for o in a.options} if a else {}
            probs = normalize(raw, q.options())
            conf = max(0.0, min(1.0, a.confidence)) if a else 0.0
            if q.type == "noul":
                out[q.name] = Judgment(q.name, "noul", probs["yes"], probs, conf)
            elif q.type == "choice":
                out[q.name] = Judgment(q.name, "choice", max(probs, key=probs.get), probs, conf)
            else:
                out[q.name] = Judgment(q.name, "score", expected_score(probs), probs, conf)
        return BackendResult(self.name, res.model, out, (time.perf_counter() - t) * 1000, res.input_tokens, res.output_tokens)
