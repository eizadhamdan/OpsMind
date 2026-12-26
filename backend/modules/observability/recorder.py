"""record_step(): one context manager that creates a RunStep row, an OpenTelemetry span and sets the
current-step contextvar so nested model calls / judgments are attributed to the step."""
from __future__ import annotations

import json
import time
from contextlib import contextmanager
from typing import Any

from django.utils import timezone

from core.context import current_run_id, current_step_id, current_tenant
from modules.observability.models import RunStep
from modules.observability.tracing import current_trace_id, get_tracer


def jsonable(obj: Any, limit: int = 20000) -> Any:
    try:
        text = json.dumps(obj, default=str)
    except Exception:
        text = json.dumps(str(obj))
    if len(text) > limit:
        return {"_truncated": True, "preview": text[:limit]}
    return json.loads(text)


class StepHandle:
    def __init__(self, step: RunStep):
        self.step = step
        self.output: Any = None

    @property
    def id(self) -> str:
        return str(self.step.id)


@contextmanager
def record_step(kind: str, name: str, input: Any = None, run_id: str | None = None):
    run_id = run_id or current_run_id.get()
    if not run_id:
        yield StepHandle(RunStep(kind=kind, name=name))
        return
    step = RunStep.objects.create(tenant=current_tenant.get(), run_id=run_id, parent_id=current_step_id.get(), kind=kind,
                                  name=name, input=jsonable(input or {}))
    handle = StepHandle(step)
    token = current_step_id.set(str(step.id))
    t = time.perf_counter()
    with get_tracer().start_as_current_span(f"{kind}.{name}") as span:
        span.set_attribute("opsmind.run_id", run_id)
        span.set_attribute("opsmind.step_id", str(step.id))
        step.otel_trace_id = current_trace_id()
        try:
            yield handle
            step.status = "ok"
        except Exception as exc:
            interrupted = type(exc).__name__ in {"GraphInterrupt", "NodeInterrupt", "Interrupt"}
            step.status = "interrupted" if interrupted else "error"
            step.error = "" if interrupted else f"{type(exc).__name__}: {exc}"[:4000]
            raise
        finally:
            step.output = jsonable(handle.output if handle.output is not None else {})
            step.latency_ms = round((time.perf_counter() - t) * 1000, 1)
            step.ended_at = timezone.now()
            step.save()
            current_step_id.reset(token)
