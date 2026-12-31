"""Agent benchmark: end-to-end runs scored on task success, tool accuracy and trajectory."""
from __future__ import annotations

import uuid

from django.apps import apps
from django.db.models import Sum

from modules.agents.models import AgentRun
from modules.agents.runner import start_run
from modules.evaluation.suites.common import chart, table
from modules.gateway.models import ModelCall
from modules.operations.models import Incident

DEFAULTS = {"limit": 3, "workflow": "release_impact"}

FAILURE_ALIASES = {
    "pool_exhaustion": {"pool exhaustion", "connection pool", "database connections", "pgbouncer", "pool_exhaustion"},
    "cert_expiry": {"certificate", "tls", "x509", "expired certificate", "cert_expiry"},
    "memory_leak": {"memory leak", "oom", "oomkilled", "cache", "memory_leak"},
    "flag_misrollout": {"feature flag", "misconfigured flag", "rollout percentage", "flag_misrollout"},
    "dns_misconfig": {"dns", "nxdomain", "zone", "dns_misconfig"},
}


def normalize_failure_mode(text: str) -> str:
    text = text.lower()
    scores = []
    for mode, aliases in FAILURE_ALIASES.items():
        score = sum(alias in text for alias in aliases)
        if score:
            scores.append((score, mode))
    return max(scores)[1] if scores else ""


def _cleanup_benchmark_tenant(tenant: str) -> None:
    for model in apps.get_models():
        if any(field.name == "tenant" for field in model._meta.fields):
            model.objects.filter(tenant=tenant).delete()
    try:
        from modules.knowledge.vectorstore import get_vector_store
        store = get_vector_store()
        for name in ("chunks", "chunks_colbert", "pages_visual", "pages_colpali", "incidents", "memories"):
            store.delete(name, filters={"tenant": tenant})
    except Exception:
        pass


def run(params: dict, progress, tenant: str, models: dict) -> dict:
    p = {**DEFAULTS, **params}
    benchmark_tenant = f"bench-agent-{uuid.uuid4().hex}"
    benchmark_id = uuid.uuid4().hex
    rows = []
    try:
        from modules.operations.synthetic.generator import GenerateParams, generate_batch
        generate_batch(GenerateParams(batch=f"agent-bench-{benchmark_id}", incidents=max(10, int(p["limit"]) * 4),
                                      tickets=10, days=30, seed=42, with_documents=False, tenant=benchmark_tenant))
        incs = list(Incident.objects.filter(tenant=benchmark_tenant, source="synthetic", labels__release_related=True)
                    .select_related("component")[: int(p["limit"])])
        for i, inc in enumerate(incs):
            progress(i / max(1, len(incs)), f"running {inc.key}")
            run_ = start_run(user=None, workflow=p["workflow"], tenant=benchmark_tenant, models=models, incident_key=inc.key, background=False,
                             request=f"Investigate why {inc.service.key} started failing around {inc.opened_at.date()} ({inc.key}). "
                                     f"Identify similar historical incidents and the most likely root cause.",
                             options={"judgment_backend": "decision"})
            run_.refresh_from_db()
            s = run_.state_summary or {}
            best = ((s.get("verification") or {}).get("best") or {})
            predicted_text = f"{best.get('cause', '')} {best.get('component', '')} {best.get('mechanism', '')}"
            expected_mode = inc.labels["failure_mode"]
            predicted_mode = normalize_failure_mode(predicted_text)
            success = int(predicted_mode == expected_mode)
            tools = [x["tool"] for x in s.get("scratchpad", [])]
            expected = {"get_release_changes", "query_telemetry", "find_similar_incidents", "search_documents", "search_logs", "get_incident"}
            tool_acc = (sum(t in expected for t in tools) / len(tools)) if tools else 0.0
            cost = ModelCall.objects.filter(run_id=str(run_.id)).aggregate(c=Sum("cost_usd"), n=Sum("input_tokens"))
            rows.append({"incident": inc.key, "status": run_.status, "task_success": success, "verified": int(bool((s.get("verification") or {}).get("verified"))),
                         "tool_calls": len(tools), "tool_accuracy": round(tool_acc, 3), "iterations": s.get("iterations", 0),
                         "unique_tools": len(set(tools)), "input_tokens": cost["n"] or 0, "would_cost_usd": round(cost["c"] or 0, 5),
                         "duration_s": round(((run_.finished_at or run_.updated_at) - run_.created_at).total_seconds(), 1),
                         "run_id": str(run_.id), "benchmark_tenant": benchmark_tenant})
    finally:
        _cleanup_benchmark_tenant(benchmark_tenant)
    avg = lambda k: round(sum(r[k] for r in rows) / len(rows), 4) if rows else 0  # noqa: E731
    return {"metrics": {"runs": len(rows), "task_success_rate": avg("task_success"), "verified_rate": avg("verified"),
                        "avg_tool_calls": avg("tool_calls"), "avg_tool_accuracy": avg("tool_accuracy"),
                        "completion_rate": avg_status(rows)},
            "tables": [table("Agent runs", rows)],
            "charts": [chart("bar", "Per-run trajectory", rows, "incident", ["tool_calls", "unique_tools", "iterations"]),
                       chart("bar", "Per-run success", rows, "incident", ["task_success", "verified", "tool_accuracy"])]}


def avg_status(rows) -> float:
    return round(sum(r["status"] in {"completed", "awaiting_approval"} for r in rows) / len(rows), 4) if rows else 0.0
