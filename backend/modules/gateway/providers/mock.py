"""Deterministic offline provider (OPSMIND_MOCK_LLM=true or no API key). Used by tests and demos."""
from __future__ import annotations

import hashlib
import json
import math
import re
import types as pytypes
import typing
from typing import Any, Literal, get_args, get_origin

from pydantic import BaseModel

from core.text import tokenize
from modules.gateway.providers.base import GenerateRequest
from modules.gateway.types import DecisionAnswer, DecisionResult, LLMResult


def _mock_value(annotation: Any) -> Any:
    origin = get_origin(annotation)
    args = get_args(annotation)
    if origin is Literal:
        return args[0]
    if origin in (typing.Union, pytypes.UnionType):
        non_none = [a for a in args if a is not type(None)]
        return _mock_value(non_none[0]) if non_none else None
    if origin in (list, tuple, set):
        return []
    if origin is dict:
        return {}
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return mock_instance(annotation)
    return {str: "mock", int: 0, float: 0.5, bool: False}.get(annotation, None)


def mock_instance(model: type[BaseModel]) -> BaseModel:
    data = {}
    for name, field in model.model_fields.items():
        if not field.is_required():
            continue
        data[name] = _mock_value(field.annotation)
    return model.model_validate(data)


def hash_embedding(text: str, dim: int) -> list[float]:
    vec = [0.0] * dim
    toks = tokenize(text) or ["empty"]
    for tok in toks:
        for variant in (tok, tok[:5]):
            h = int(hashlib.md5(variant.encode()).hexdigest(), 16)
            vec[h % dim] += 1.0 if (h >> 8) & 1 else -1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class MockProvider:
    name = "mock"

    def generate(self, req: GenerateRequest) -> LLMResult:
        prompt = req.contents if isinstance(req.contents, str) else " ".join(c for c in req.contents if isinstance(c, str))
        parsed = mock_instance(req.schema) if req.schema is not None else None
        text = parsed.model_dump_json() if parsed is not None else f"[mock:{req.model}] " + prompt[:400]
        return LLMResult(text=text, parsed=parsed, model=req.model, model_version="mock",
                         input_tokens=len(prompt) // 4, output_tokens=len(text) // 4, latency_ms=1.0)

    def embed(self, model: str, items: list[Any], task: str, dim: int):
        vecs = [hash_embedding(it if isinstance(it, str) else hashlib.md5(it.get("image", b"")).hexdigest(), dim) for it in items]
        return vecs, sum(len(str(i)) // 4 for i in items)

    def decide(self, model: str, input: Any, questions: dict[str, dict]) -> DecisionResult:
        text = (input if isinstance(input, str) else json.dumps(input, default=str)).lower()
        toks = set(tokenize(text))
        answers = {}
        for name, q in questions.items():
            instr = set(tokenize(q.get("instructions", "")))
            if q["type"] == "noul":
                overlap = len(instr & toks) / (len(instr) or 1)
                p = max(0.02, min(0.98, 0.25 + overlap))
                if re.search(r"outage|down|failing|unavailable|500", text) and "outage" in instr:
                    p = 0.9
                answers[name] = DecisionAnswer(name, "noul", noul=p, probabilities={"yes": p, "no": 1 - p},
                                               confidence=abs(p - 0.5) * 2)
            else:
                crit = q.get("criteria", {})
                scores = {k: 1.0 + len(set(tokenize(f"{k} {v}")) & toks) for k, v in crit.items()}
                total = sum(scores.values()) or 1.0
                probs = {k: v / total for k, v in scores.items()}
                best = max(probs, key=probs.get) if probs else None
                ans = DecisionAnswer(name, q["type"], probabilities=probs, confidence=max(probs.values(), default=0))
                if q["type"] == "choice":
                    ans.choice = best
                else:
                    ans.score = sum(float(k) * p for k, p in probs.items() if k.replace(".", "").isdigit())
                answers[name] = ans
        return DecisionResult(answers=answers, model=model, input_tokens=len(text) // 4, latency_ms=1.0)

    def list_models(self) -> list[str]:
        from modules.gateway.catalog import catalog

        return [m["id"] for k in ("generative", "decision", "embedding") for m in catalog().get(k, [])]
