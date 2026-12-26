"""OpenTelemetry setup. With PHOENIX_ENABLED=true spans (incl. auto-instrumented google-genai and LangGraph/
LangChain spans via OpenInference) are exported to Arize Phoenix at PHOENIX_COLLECTOR_ENDPOINT."""
from __future__ import annotations

import logging

from opentelemetry import trace

from core.config import settings

log = logging.getLogger(__name__)
_initialised = False


def init_tracing() -> None:
    global _initialised
    if _initialised:
        return
    _initialised = True
    if not settings.phoenix_enabled:
        return
    try:
        from phoenix.otel import register

        register(project_name=settings.phoenix_project, endpoint=settings.phoenix_endpoint, auto_instrument=True,
                 batch=True, set_global_tracer_provider=True)
        log.info("Tracing to Phoenix at %s", settings.phoenix_endpoint)
    except Exception as exc:  # pragma: no cover
        log.warning("Phoenix tracing disabled: %s", exc)


def get_tracer():
    return trace.get_tracer("opsmind")


def current_trace_id() -> str:
    ctx = trace.get_current_span().get_span_context()
    return format(ctx.trace_id, "032x") if ctx and ctx.trace_id else ""
