"""Google AI Studio (Gemini API) provider using the official google-genai SDK."""
from __future__ import annotations

import json
import logging
import time
from typing import Any

from modules.gateway.catalog import is_open_weight
from modules.gateway.providers.base import GenerateRequest
from modules.gateway.types import DecisionAnswer, DecisionResult, LLMResult, RetryableProviderError

log = logging.getLogger(__name__)
RETRYABLE_CODES = {408, 429, 500, 502, 503, 504}


def _json_schema_to_genai(schema: dict[str, Any]) -> dict[str, Any]:
    """Convert a plain JSON schema (lowercase types) to the Gemini Schema dict shape."""
    out: dict[str, Any] = {}
    t = schema.get("type")
    if t:
        out["type"] = str(t).upper()
    for key in ("description", "enum", "format", "nullable"):
        if key in schema:
            out[key] = schema[key]
    if "properties" in schema:
        out["properties"] = {k: _json_schema_to_genai(v) for k, v in schema["properties"].items()}
    if "required" in schema:
        out["required"] = list(schema["required"])
    if "items" in schema:
        out["items"] = _json_schema_to_genai(schema["items"])
    return out


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, timeout_s: int):
        from google import genai
        from google.genai import types

        self.types = types
        self.client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=timeout_s * 1000))
        self.decision_client = genai.Client(
            api_key=api_key, http_options=types.HttpOptions(api_version="v1beta", timeout=timeout_s * 1000)
        )

    # ------------------------------------------------------------------ helpers
    def _wrap_errors(self, fn):
        from google.genai import errors

        try:
            return fn()
        except errors.APIError as exc:
            code = getattr(exc, "code", None)
            if code in RETRYABLE_CODES:
                raise RetryableProviderError(f"{code}: {exc}") from exc
            raise
        except Exception as exc:
            name = type(exc).__name__.lower()
            if "timeout" in name or "connect" in name:
                raise RetryableProviderError(str(exc)) from exc
            raise

    def _to_contents(self, contents: Any) -> Any:
        """Accepts str, list of str / {'image': bytes, 'mime': str} / native Content objects."""
        t = self.types
        if isinstance(contents, str):
            return contents
        parts_or_contents = []
        for item in contents:
            if isinstance(item, str):
                parts_or_contents.append(t.Part.from_text(text=item))
            elif isinstance(item, dict) and "image" in item:
                parts_or_contents.append(t.Part.from_bytes(data=item["image"], mime_type=item.get("mime", "image/png")))
            elif isinstance(item, dict) and "pdf" in item:
                parts_or_contents.append(t.Part.from_bytes(data=item["pdf"], mime_type="application/pdf"))
            else:
                parts_or_contents.append(item)  # native types.Content / Part
        if parts_or_contents and all(isinstance(p, t.Part) for p in parts_or_contents):
            return [t.Content(role="user", parts=parts_or_contents)]
        return parts_or_contents

    # ------------------------------------------------------------------ generate
    def generate(self, req: GenerateRequest) -> LLMResult:
        t = self.types
        open_weight = is_open_weight(req.model)
        contents = req.contents
        system = req.system
        schema_hint = None
        if req.schema is not None and open_weight:
            schema_json = json.dumps(req.schema.model_json_schema())
            schema_hint = f"\n\nRespond ONLY with a JSON object that validates against this JSON schema:\n{schema_json}"
        if open_weight and (system or schema_hint):
            prefix = (system or "") + (schema_hint or "")
            contents = [prefix + "\n\n" + contents] if isinstance(contents, str) else [prefix, *contents]
            system = None

        cfg: dict[str, Any] = {"temperature": req.temperature}
        if req.max_output_tokens:
            cfg["max_output_tokens"] = req.max_output_tokens
        if system:
            cfg["system_instruction"] = system
        if req.schema is not None and not open_weight:
            cfg["response_mime_type"] = "application/json"
            cfg["response_schema"] = req.schema
        if req.tools:
            decls = [t.FunctionDeclaration(name=s.name, description=s.description,
                                           parameters=t.Schema(**_json_schema_to_genai(s.parameters)))
                     for s in req.tools]
            cfg["tools"] = [t.Tool(function_declarations=decls)]
            cfg["automatic_function_calling"] = t.AutomaticFunctionCallingConfig(disable=True)

        started = time.perf_counter()
        resp = self._wrap_errors(lambda: self.client.models.generate_content(
            model=req.model, contents=self._to_contents(contents), config=t.GenerateContentConfig(**cfg)))
        latency = (time.perf_counter() - started) * 1000

        usage = getattr(resp, "usage_metadata", None)
        text = ""
        try:
            text = resp.text or ""
        except Exception:
            text = ""
        calls = []
        for fc in (getattr(resp, "function_calls", None) or []):
            calls.append({"name": fc.name, "args": dict(fc.args or {})})
        raw_content = None
        finish = ""
        if getattr(resp, "candidates", None):
            cand = resp.candidates[0]
            raw_content = cand.content
            finish = str(getattr(cand, "finish_reason", "") or "")
        parsed = getattr(resp, "parsed", None) if req.schema is not None and not open_weight else None
        return LLMResult(
            text=text, parsed=parsed, function_calls=calls, raw_content=raw_content, model=req.model,
            model_version=str(getattr(resp, "model_version", "") or ""),
            input_tokens=int(getattr(usage, "prompt_token_count", 0) or 0),
            output_tokens=int(getattr(usage, "candidates_token_count", 0) or 0),
            thinking_tokens=int(getattr(usage, "thoughts_token_count", 0) or 0),
            latency_ms=latency, finish_reason=finish,
        )

    # ------------------------------------------------------------------ embed
    def embed(self, model: str, items: list[Any], task: str, dim: int) -> tuple[list[list[float]], int]:
        t = self.types
        cfg: dict[str, Any] = {"output_dimensionality": dim}
        if model == "gemini-embedding-001":
            cfg["task_type"] = "RETRIEVAL_QUERY" if task == "query" else "RETRIEVAL_DOCUMENT"
        contents: list[Any] = []
        for it in items:
            if isinstance(it, dict) and "image" in it:
                contents.append(t.Content(parts=[t.Part.from_bytes(data=it["image"], mime_type=it.get("mime", "image/png"))]))
            else:
                contents.append(str(it))
        resp = self._wrap_errors(lambda: self.client.models.embed_content(
            model=model, contents=contents, config=t.EmbedContentConfig(**cfg)))
        vectors = [list(e.values) for e in resp.embeddings]
        if len(vectors) != len(items):  # provider aggregated multimodal parts -> embed one by one
            vectors = []
            for c in contents:
                r = self._wrap_errors(lambda c=c: self.client.models.embed_content(
                    model=model, contents=[c], config=t.EmbedContentConfig(**cfg)))
                vectors.append(list(r.embeddings[0].values))
        approx_tokens = sum(len(str(i)) // 4 if not isinstance(i, dict) else 258 for i in items)
        return vectors, approx_tokens

    # ------------------------------------------------------------------ decide
    def decide(self, model: str, input: Any, questions: dict[str, dict]) -> DecisionResult:
        if not hasattr(self.decision_client, "decisions"):
            raise RuntimeError("google-genai SDK without Decisions API support; run `uv sync --upgrade` (needs >= 3.2)")
        from google.genai import errors

        def call(qs):
            return self._wrap_errors(lambda: self.decision_client.decisions.create(model=model, input=input, questions=qs))

        emulated = False
        started = time.perf_counter()
        try:
            resp = call(questions)
        except errors.ClientError:
            # The exact rubric ("score") payload shape may differ across API revisions. Emulate score
            # questions as ordered choice questions and compute the expected level ourselves.
            if not any(q.get("type") == "score" for q in questions.values()):
                raise
            emulated = True
            converted = {k: ({**q, "type": "choice"} if q.get("type") == "score" else q) for k, q in questions.items()}
            resp = call(converted)
        latency = (time.perf_counter() - started) * 1000

        answers: dict[str, DecisionAnswer] = {}
        raw_answers = getattr(resp, "answers", {}) or {}
        for name, q in questions.items():
            a = raw_answers.get(name) if isinstance(raw_answers, dict) else getattr(raw_answers, name, None)
            if a is None:
                continue
            probs = dict(getattr(a, "probabilities", None) or {})
            ans = DecisionAnswer(name=name, type=q["type"], confidence=float(getattr(a, "confidence", 0) or 0),
                                 probabilities={str(k): float(v) for k, v in probs.items()})
            if q["type"] == "noul":
                ans.noul = float(getattr(a, "noul", 0) or 0)
                ans.probabilities = {"yes": ans.noul, "no": 1 - ans.noul}
            elif q["type"] == "choice":
                ans.choice = getattr(a, "choice", None)
            else:
                if emulated:
                    levels = list(q.get("criteria", {}).keys())
                    ans.score = sum(float(lv) * ans.probabilities.get(lv, 0) for lv in levels if _isnum(lv))
                    ans.choice = getattr(a, "choice", None)
                else:
                    ans.score = float(getattr(a, "score", 0) or 0)
                    ans.legend = dict(getattr(a, "legend", None) or {})
            answers[name] = ans
        usage = getattr(resp, "usage", None) or getattr(resp, "usage_metadata", None)
        tokens = int(getattr(usage, "input_tokens", 0) or getattr(usage, "prompt_token_count", 0) or 0)
        return DecisionResult(answers=answers, model=model, input_tokens=tokens, latency_ms=latency, score_emulated=emulated)

    def list_models(self) -> list[str]:
        names = []
        for m in self.client.models.list():
            names.append(str(m.name).removeprefix("models/"))
        return names


def _isnum(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        return False
