"""Request/run scoped context propagated through threads via contextvars.

Every model call, tool call and judgment picks up the current run/step automatically,
which is what makes the trace explorer able to answer "which model was called for which step".
"""
from __future__ import annotations

import contextvars
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from typing import Any, TypeVar

current_tenant: contextvars.ContextVar[str] = contextvars.ContextVar("current_tenant", default="default")
current_run_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("current_run_id", default=None)
current_step_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("current_step_id", default=None)

T = TypeVar("T")


def parallel_map(fn: Callable[[Any], T], items: Iterable[Any], max_workers: int = 4) -> list[T]:
    """Run fn over items in threads while preserving contextvars for each task."""
    items = list(items)
    if not items:
        return []
    def task(item):
        try:
            return fn(item)
        finally:  # each worker thread opens its own DB connection; close it when the task ends
            from django.db import connections

            connections.close_all()

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [pool.submit(contextvars.copy_context().run, task, item) for item in items]
        return [f.result() for f in futures]
