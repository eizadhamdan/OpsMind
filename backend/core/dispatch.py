"""Background execution abstraction.

With USE_CELERY=true tasks go to Celery (Redis/Memurai broker). Without it they run on an
in-process thread pool so the app still works on a bare Windows laptop.
"""
from __future__ import annotations

import contextvars
import importlib
import logging
from concurrent.futures import ThreadPoolExecutor

from core.config import settings

log = logging.getLogger(__name__)
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="opsmind-bg")


def _resolve(path: str):
    module, _, attr = path.rpartition(".")
    return getattr(importlib.import_module(module), attr)


def dispatch(task_path: str, *args, **kwargs) -> None:
    """task_path: dotted path to a celery shared_task, e.g. 'modules.knowledge.tasks.ingest_version'."""
    task = _resolve(task_path)
    if settings.use_celery:
        try:
            task.delay(*args, **kwargs)
            return
        except Exception as exc:  # broker down -> degrade gracefully
            log.warning("Celery dispatch failed (%s); running %s in-process", exc, task_path)
    fn = getattr(task, "run", task)
    ctx = contextvars.copy_context()

    def _runner():
        from django.db import close_old_connections

        try:
            ctx.run(fn, *args, **kwargs)
        except Exception:
            log.exception("Background task %s failed", task_path)
        finally:
            close_old_connections()

    _pool.submit(_runner)
