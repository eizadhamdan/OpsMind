"""The model gateway: the ONLY path from application code to a model provider.

Responsibilities: model resolution & routing, fallback chains, rate limiting, concurrency limits,
circuit breakers, retries + timeouts, response caching, structured-output validation (with one
repair attempt), token & cost accounting, prompt/model version recording and tracing.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from functools import lru_cache
from typing import Any, TypeVar

from django.core.cache import cache
from pydantic import BaseModel, ValidationError
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from core.config import settings
from core.context import current_run_id, current_step_id, current_tenant
from core.text import stable_hash, truncate
from modules.gateway import catalog
from modules.gateway.prompts import Prompt
from modules.gateway.providers.base import GenerateRequest, ToolSpec
from modules.gateway.ratelimit import CircuitBreaker, SlidingWindowLimiter
from modules.gateway.types import DecisionResult, GatewayError, LLMResult, RetryableProviderError

log = logging.getLogger(__name__)
M = TypeVar("M", bound=BaseModel)
CACHE_TTL = 60 * 60 * 24


class ModelGateway:
    def __init__(self):
        if settings.llm_offline:
            from modules.gateway.providers.mock import MockProvider

            self.provider = MockProvider()
        else:
            from modules.gateway.providers.gemini import GeminiProvider

            self.provider = GeminiProvider(settings.gemini_api_key, settings.gemini_timeout_seconds)
        self.limiter = SlidingWindowLimiter()
        self.breaker = CircuitBreaker()
        self.semaphore = threading.BoundedSemaphore(settings.gemini_max_concurrency)

    # ================================================================ public API
    def generate(self, *, role: str, prompt: str | list[Any], model: str | None = None, system: str | None = None,
                 temperature: float = 0.2, tools: list[ToolSpec] | None = None, schema: type[BaseModel] | None = None,
                 prompt_ref: Prompt | None = None, purpose: str = "", use_cache: bool = True,
                 max_output_tokens: int | None = None) -> LLMResult:
        model = model or catalog.default_for_role(role)
        cacheable = use_cache and not tools and temperature <= 0.3 and _is_text_only(prompt)
        key = None
        if cacheable:
            key = "gen:" + stable_hash([model, prompt, system, temperature, schema.__name__ if schema else None])
            hit = cache.get(key)
            if hit:
                res = LLMResult(**hit)
                if schema is not None and res.text:
                    res.parsed = _safe_parse(schema, res.text)
                res.cache_hit = True
                self._record("generate", role, purpose, model, model, res, prompt_ref, prompt, cache_hit=True)
                return res

        def call(m: str) -> LLMResult:
            req = GenerateRequest(model=m, contents=prompt, system=system, schema=schema, tools=tools or [],
                                  temperature=temperature, max_output_tokens=max_output_tokens,
                                  timeout_s=settings.gemini_timeout_seconds)
            return self.provider.generate(req)

        res, used = self._with_resilience("generate", role, purpose, model, call, prompt_ref, prompt)
        if schema is not None and res.parsed is None and res.text:
            res.parsed = _safe_parse(schema, res.text)
        if key and not res.function_calls:
            cache.set(key, {k: v for k, v in res.__dict__.items() if k not in ("parsed", "raw_content")}, CACHE_TTL)
        return res

    def generate_json(self, schema: type[M], *, role: str, prompt: str | list[Any], **kwargs) -> tuple[M, LLMResult]:
        """Structured output with validation and one repair attempt."""
        res = self.generate(role=role, prompt=prompt, schema=schema, **kwargs)
        if isinstance(res.parsed, schema):
            return res.parsed, res
        repair = (f"Your previous answer was not valid JSON for the required schema.\nSchema: "
                  f"{json.dumps(schema.model_json_schema())}\nPrevious answer:\n{truncate(res.text, 6000)}\n"
                  "Return ONLY the corrected JSON.")
        kwargs = {**kwargs, "use_cache": False, "purpose": (kwargs.get("purpose", "") + ":repair")}
        res2 = self.generate(role=role, prompt=repair, schema=schema, **kwargs)
        if isinstance(res2.parsed, schema):
            return res2.parsed, res2
        raise GatewayError(f"Model output failed schema validation for {schema.__name__}")

    def embed(self, items: list[Any], *, task: str = "document", model: str | None = None, purpose: str = "",
              batch_size: int = 50) -> list[list[float]]:
        model = model or catalog.default_for_role("embedding")
        dim = settings.embedding_dim
        out: list[list[float] | None] = [None] * len(items)
        todo: list[int] = []
        keys: dict[int, str] = {}
        for i, it in enumerate(items):
            if isinstance(it, str):
                keys[i] = "emb:" + stable_hash([model, dim, task, it])
                hit = cache.get(keys[i])
                if hit is not None:
                    out[i] = hit
                    continue
            todo.append(i)
        for start in range(0, len(todo), batch_size):
            idx = todo[start:start + batch_size]
            batch = [items[i] for i in idx]

            def call(m: str, batch=batch) -> LLMResult:
                vecs, toks = self.provider.embed(m, batch, task, dim)
                return LLMResult(parsed=vecs, model=m, input_tokens=toks)

            res, _ = self._with_resilience("embed", "embedding", purpose, model, call, None,
                                           f"{len(batch)} items", allow_fallback=False)
            for i, vec in zip(idx, res.parsed, strict=True):
                vec = _normalize(vec)
                out[i] = vec
                if i in keys:
                    cache.set(keys[i], vec, CACHE_TTL * 7)
        return [v or [0.0] * dim for v in out]

    def decide(self, input: Any, questions: dict[str, dict], *, model: str | None = None, purpose: str = "",
               use_cache: bool = True) -> DecisionResult:
        model = model or catalog.default_for_role("decision")
        key = "dec:" + stable_hash([model, input, questions]) if use_cache else None
        if key and (hit := cache.get(key)):
            hit.cache_hit = True
            self._record("decide", "decision", purpose, model, model,
                         LLMResult(model=model, input_tokens=hit.input_tokens), None, input, cache_hit=True)
            return hit

        def call(m: str) -> LLMResult:
            d = self.provider.decide(m, input, questions)
            return LLMResult(parsed=d, model=m, input_tokens=d.input_tokens, latency_ms=d.latency_ms,
                             text=json.dumps({k: v.to_dict() for k, v in d.answers.items()})[:2000])

        res, used = self._with_resilience("decide", "decision", purpose, model, call, None, input)
        result: DecisionResult = res.parsed
        result.model = used
        if key:
            cache.set(key, result, CACHE_TTL)
        return result

    def list_available_models(self) -> list[str]:
        return self.provider.list_models()

    # ================================================================ internals
    def _with_resilience(self, kind: str, role: str, purpose: str, model: str, call, prompt_ref, request_preview,
                         allow_fallback: bool = True) -> tuple[LLMResult, str]:
        chain = catalog.fallback_chain(model) if allow_fallback else [model]
        last_exc: Exception | None = None
        for i, m in enumerate(chain):
            if not self.breaker.allow(m):
                last_exc = GatewayError(f"circuit open for {m}")
                continue
            attempts = {"n": 0}

            @retry(retry=retry_if_exception_type((RetryableProviderError, TimeoutError)),
                   stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=4, max=40), reraise=True)
            def attempt():
                attempts["n"] += 1
                self.limiter.acquire(m, catalog.rpm_for(m, settings.gemini_default_rpm))
                with self.semaphore:
                    return self._traced(kind, m, call)

            started = time.perf_counter()
            try:
                res = attempt()
                self.breaker.success(m)
                if not res.latency_ms:
                    res.latency_ms = (time.perf_counter() - started) * 1000
                self._record(kind, role, purpose, model, m, res, prompt_ref, request_preview,
                             attempts=attempts["n"], status="ok" if i == 0 else "fallback")
                return res, m
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                self.breaker.failure(m)
                log.warning("Model call failed (%s, %s): %s", kind, m, exc)
                self._record(kind, role, purpose, model, m, LLMResult(model=m), prompt_ref, request_preview,
                             attempts=attempts["n"], status="error", error=str(exc))
        raise GatewayError(f"All models failed for {kind} ({' -> '.join(chain)}): {last_exc}")

    def _traced(self, kind: str, model: str, call) -> LLMResult:
        from modules.observability.tracing import get_tracer

        with get_tracer().start_as_current_span(f"gateway.{kind}") as span:
            span.set_attribute("llm.model_name", model)
            span.set_attribute("opsmind.run_id", current_run_id.get() or "")
            res = call(model)
            span.set_attribute("llm.token_count.prompt", res.input_tokens)
            span.set_attribute("llm.token_count.completion", res.output_tokens)
            return res

    def _record(self, kind, role, purpose, requested, used, res: LLMResult, prompt_ref, request_preview, *,
                attempts: int = 1, status: str = "ok", error: str = "", cache_hit: bool = False) -> None:
        try:
            from modules.gateway.models import ModelCall

            ModelCall.objects.create(
                tenant=current_tenant.get(), run_id=current_run_id.get(), step_id=current_step_id.get(), kind=kind,
                role=role, purpose=purpose[:128], model_requested=requested, model_used=used,
                model_version=res.model_version, prompt_name=prompt_ref.name if prompt_ref else "",
                prompt_version=prompt_ref.version if prompt_ref else "", input_tokens=res.input_tokens,
                output_tokens=res.output_tokens, thinking_tokens=res.thinking_tokens, latency_ms=res.latency_ms,
                cost_usd=0.0 if cache_hit else catalog.cost_usd(used, res.input_tokens, res.output_tokens + res.thinking_tokens),
                cache_hit=cache_hit, attempts=attempts, status=status, error=error[:2000],
                request_preview=truncate(_preview(request_preview), 1500),
                response_preview=truncate(res.text or (json.dumps(res.function_calls) if res.function_calls else ""), 1500),
            )
        except Exception:  # never fail a model call because accounting failed
            log.debug("ModelCall record failed", exc_info=True)


def _is_text_only(prompt: Any) -> bool:
    return isinstance(prompt, str) or all(isinstance(p, str) for p in prompt)


def _preview(obj: Any) -> str:
    if isinstance(obj, str):
        return obj
    try:
        return json.dumps(obj, default=lambda o: f"<{type(o).__name__}>")
    except Exception:
        return str(obj)


def _safe_parse(schema: type[BaseModel], text: str):
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[t.find("{"):] if "{" in t else t
    if "{" in t:
        t = t[t.find("{"): t.rfind("}") + 1]
    try:
        return schema.model_validate_json(t)
    except (ValidationError, ValueError):
        return None


def _normalize(vec: list[float]) -> list[float]:
    n = sum(v * v for v in vec) ** 0.5 or 1.0
    return [v / n for v in vec]


@lru_cache(maxsize=1)
def get_gateway() -> ModelGateway:
    return ModelGateway()
