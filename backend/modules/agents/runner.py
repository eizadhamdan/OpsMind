"""Run lifecycle: start -> execute (background) -> [pause for approval -> resume] -> complete.

Durability: every node transition is checkpointed by LangGraph. A crashed run is recovered by invoking the graph
with `None`, which continues from the last checkpoint (see resume_stuck_runs)."""
from __future__ import annotations

import logging
from datetime import timedelta

from django.utils import timezone

from core.context import current_run_id, current_tenant
from core.dispatch import dispatch
from modules.agents.events import emit
from modules.agents.graphs import WORKFLOWS, compiled
from modules.agents.models import AgentRun
from modules.workflows.models import audit

log = logging.getLogger(__name__)


def _config(run_id: str) -> dict:
    return {"configurable": {"thread_id": run_id}, "recursion_limit": 80}


def start_run(*, user, workflow: str, request: str, models: dict, incident_key: str = "", ticket_key: str = "",
              options: dict | None = None, tenant: str = "default", background: bool = True) -> AgentRun:
    if workflow not in WORKFLOWS:
        raise ValueError(f"unknown workflow {workflow}")
    run = AgentRun.objects.create(tenant=tenant, workflow=workflow, request=request, incident_key=incident_key or "",
                                  ticket_key=ticket_key or "", model_selection=models, options=options or {},
                                  created_by=getattr(user, "username", "") or "system")
    audit("run.started", actor=f"user:{run.created_by}", run_id=str(run.id), tenant=tenant, workflow=workflow, request=request)
    emit(str(run.id), "run_queued", {"workflow": workflow, "models": models})
    if background:
        dispatch("modules.agents.tasks.execute_run_task", str(run.id))
    else:
        execute_run(str(run.id))
    return run


def _finish(run: AgentRun, graph) -> None:
    snap = graph.get_state(_config(str(run.id)))
    run.refresh_from_db()
    if snap.next:
        run.status = AgentRun.Status.AWAITING_APPROVAL
        emit(str(run.id), "awaiting_approval", {"next": list(snap.next)})
    else:
        run.status = AgentRun.Status.COMPLETED
        run.finished_at = timezone.now()
        emit(str(run.id), "run_completed", {"report": (snap.values.get("report") or {}).get("title")})
        audit("run.completed", actor="agent", run_id=str(run.id), tenant=run.tenant)
    run.save(update_fields=["status", "finished_at", "updated_at"])


def _invoke(run_id: str, payload) -> None:
    run = AgentRun.objects.get(id=run_id)
    current_run_id.set(run_id)
    current_tenant.set(run.tenant)
    graph = compiled(run.workflow)
    run.status = AgentRun.Status.RUNNING
    run.heartbeat_at = timezone.now()
    run.save(update_fields=["status", "heartbeat_at", "updated_at"])
    try:
        graph.invoke(payload, _config(run_id))
        _finish(run, graph)
    except Exception as exc:
        log.exception("run %s failed", run_id)
        run.refresh_from_db()
        run.status = AgentRun.Status.FAILED
        run.error = f"{type(exc).__name__}: {exc}"[:4000]
        run.finished_at = timezone.now()
        run.save(update_fields=["status", "error", "finished_at", "updated_at"])
        emit(run_id, "run_failed", {"error": run.error})
        audit("run.failed", actor="agent", run_id=run_id, tenant=run.tenant, error=run.error)


def execute_run(run_id: str) -> None:
    run = AgentRun.objects.get(id=run_id)
    initial = {"run_id": run_id, "tenant": run.tenant, "workflow": run.workflow, "request": run.request,
               "incident_key": run.incident_key, "ticket_key": run.ticket_key, "models": run.model_selection,
               "options": run.options, "iterations": 0, "evidence": [], "scratchpad": [], "errors": []}
    emit(run_id, "run_started", {"workflow": run.workflow})
    _invoke(run_id, initial)


def resume_run(run_id: str, background: bool = True) -> None:
    emit(run_id, "run_resumed", {})
    if background:
        dispatch("modules.agents.tasks.resume_run_task", run_id)
    else:
        resume_run_now(run_id)


def resume_run_now(run_id: str) -> None:
    from langgraph.types import Command

    _invoke(run_id, Command(resume={"decided": True}))


def recover_run(run_id: str) -> None:
    """Continue a crashed run from its last checkpoint."""
    emit(run_id, "run_recovered", {})
    _invoke(run_id, None)


def resume_stuck_runs(stale_minutes: int = 10) -> list[str]:
    cutoff = timezone.now() - timedelta(minutes=stale_minutes)
    stuck = AgentRun.objects.filter(status=AgentRun.Status.RUNNING, heartbeat_at__lt=cutoff)
    ids = [str(r.id) for r in stuck]
    for rid in ids:
        dispatch("modules.agents.tasks.recover_run_task", rid)
    return ids
