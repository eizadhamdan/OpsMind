"""Action handlers + idempotent executor with retries. All actions are internal (no external systems)."""
from __future__ import annotations

import time
from collections.abc import Callable

from django.db import IntegrityError, transaction

from core.text import stable_hash
from modules.operations.models import Incident
from modules.workflows.models import ActionExecution, InternalIssue, audit

RUNBOOK_STEPS = {
    "restart-service": ["drain traffic", "rolling restart", "verify health checks"],
    "rollback-release": ["freeze deploys", "redeploy previous version", "verify error rate"],
    "scale-out": ["increase replicas", "raise connection pool", "verify saturation metrics"],
    "flush-cache": ["enable request coalescing", "flush hot keys", "verify hit ratio"],
    "rotate-certificate": ["issue new certificate", "deploy to terminators", "verify handshake"],
    "disable-feature-flag": ["disable flag", "purge flag cache", "verify error rate"],
}


class TransientActionError(RuntimeError):
    pass


def _next_issue_key(tenant: str) -> str:
    n = InternalIssue.objects.filter(tenant=tenant).count() + 1
    while InternalIssue.objects.filter(tenant=tenant, key=f"ISS-{n}").exists():
        n += 1
    return f"ISS-{n}"


def _create_issue(p: dict, ctx: dict) -> dict:
    issue = InternalIssue.objects.create(tenant=ctx["tenant"], key=_next_issue_key(ctx["tenant"]), title=p.get("title", "Investigation follow-up")[:300],
                                         body=p.get("body", ""), team=p.get("team", ""), incident_key=ctx.get("incident_key") or "",
                                         run_id=ctx["run_id"])
    return {"issue": issue.key}


def _draft_plan(p: dict, ctx: dict) -> dict:
    steps = p.get("steps") or []
    body = "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1))
    issue = InternalIssue.objects.create(tenant=ctx["tenant"], key=_next_issue_key(ctx["tenant"]), kind="plan",
                                         title=p.get("title", "Remediation plan")[:300], body=body,
                                         incident_key=ctx.get("incident_key") or "", run_id=ctx["run_id"])
    return {"plan": issue.key, "steps": len(steps)}


def _assign_team(p: dict, ctx: dict) -> dict:
    key = p.get("incident_key") or ctx.get("incident_key")
    n = Incident.objects.filter(tenant=ctx["tenant"], key=key).update(assigned_team=p.get("team", ""))
    return {"incident": key, "team": p.get("team"), "updated": n}


def _update_incident(p: dict, ctx: dict) -> dict:
    key = p.get("incident_key") or ctx.get("incident_key")
    fields = {k: v for k, v in {"status": p.get("status"), "root_cause": p.get("root_cause")}.items() if v}
    n = Incident.objects.filter(tenant=ctx["tenant"], key=key).update(**fields)
    return {"incident": key, "updated_fields": list(fields), "updated": n}


def _run_runbook(p: dict, ctx: dict) -> dict:
    fail_first = int(p.get("_inject_failures", 0))  # benchmark-only failure injection
    if ctx["attempt"] <= fail_first:
        raise TransientActionError(f"simulated transient failure (attempt {ctx['attempt']})")
    steps = RUNBOOK_STEPS.get(p.get("runbook", ""), [])
    log = []
    for s in steps:
        time.sleep(0.05)
        log.append({"step": s, "status": "ok"})
    return {"runbook": p.get("runbook"), "service": p.get("service"), "steps": log, "simulated": True}


def _request_approval(p: dict, ctx: dict) -> dict:
    return {"noted": p.get("reason", "")}


HANDLERS: dict[str, Callable[[dict, dict], dict]] = {
    "create_issue": _create_issue, "draft_remediation_plan": _draft_plan, "assign_team": _assign_team,
    "update_incident": _update_incident, "run_runbook": _run_runbook, "request_approval": _request_approval,
}


def idempotency_key(run_id: str, action_type: str, params: dict) -> str:
    return stable_hash([run_id, action_type, {k: v for k, v in params.items() if not k.startswith("_")}])[:64]


def execute(action_type: str, params: dict, *, run_id: str, tenant: str, incident_key: str | None = None,
            max_attempts: int = 3, actor: str = "agent") -> dict:
    """Idempotent: the same (run, action, params) executes at most once successfully."""
    key = idempotency_key(run_id, action_type, params)
    try:
        with transaction.atomic():
            rec, created = ActionExecution.objects.get_or_create(
                idempotency_key=key, defaults={"tenant": tenant, "run_id": run_id, "action_type": action_type, "params": params})
    except IntegrityError:
        rec, created = ActionExecution.objects.get(idempotency_key=key), False
    if rec.status == "succeeded":
        audit("action.replayed", actor=actor, run_id=run_id, tenant=tenant, action=action_type, key=key)
        return {"status": "succeeded", "idempotent_replay": True, "result": rec.result, "attempts": rec.attempts}
    handler = HANDLERS[action_type]
    last_error = ""
    for _ in range(max_attempts):
        rec.attempts += 1
        try:
            result = handler(params, {"tenant": tenant, "run_id": run_id, "incident_key": incident_key, "attempt": rec.attempts})
            rec.status, rec.result, rec.error = "succeeded", result, ""
            rec.save()
            audit("action.executed", actor=actor, run_id=run_id, tenant=tenant, action=action_type, params=params,
                  result=result, attempts=rec.attempts)
            return {"status": "succeeded", "idempotent_replay": False, "result": result, "attempts": rec.attempts}
        except TransientActionError as exc:
            last_error = str(exc)
            rec.save(update_fields=["attempts"])
            time.sleep(0.2 * rec.attempts)
        except Exception as exc:
            last_error = str(exc)
            break
    rec.status, rec.error = "failed", last_error
    rec.save()
    audit("action.failed", actor=actor, run_id=run_id, tenant=tenant, action=action_type, error=last_error)
    return {"status": "failed", "error": last_error, "attempts": rec.attempts}
