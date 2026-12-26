"""Agent benchmark: end-to-end runs scored on task success, tool accuracy and trajectory."""
from __future__ import annotations

from django.db.models import Sum

from modules.agents.models import AgentRun
from modules.agents.runner import start_run
from modules.evaluation.suites.common import chart, table
from modules.gateway.models import ModelCall
from modules.operations.models import Incident
from modules.operations.synthetic.catalog import FAILURE_MODES

DEFAULTS = {"limit": 3, "workflow": "release_impact"}


def run(params: dict, progress, tenant: str, models: dict) -> dict:
    p = {**DEFAULTS, **params}
    incs = list(Incident.objects.filter(tenant=tenant, source="synthetic", labels__release_related=True)
                .select_related("component")[: int(p["limit"])])
    rows = []
    for i, inc in enumerate(incs):
        progress(i / max(1, len(incs)), f"running {inc.key}")
        run_ = start_run(user=None, workflow=p["workflow"], tenant=tenant, models=models, incident_key=inc.key, background=False,
                         request=f"Investigate why {inc.service.key} started failing around {inc.opened_at.date()} ({inc.key}). "
                                 f"Identify similar historical incidents and the most likely root cause.",
                         options={"judgment_backend": "decision"})
        run_.refresh_from_db()
        s = run_.state_summary or {}
        best = ((s.get("verification") or {}).get("best") or {})
        text = f"{best.get('cause', '')} {best.get('component', '')} {best.get('mechanism', '')}".lower()
        fm = FAILURE_MODES[inc.labels["failure_mode"]]
        kw = [w for w in fm["title"].lower().split() if len(w) > 3]
        success = int(inc.component.name.lower() in text or sum(w in text for w in kw) >= max(1, len(kw) // 2))
        tools = [x["tool"] for x in s.get("scratchpad", [])]
        expected = {"get_release_changes", "query_telemetry", "find_similar_incidents", "search_documents", "search_logs", "get_incident"}
        tool_acc = (sum(t in expected for t in tools) / len(tools)) if tools else 0.0
        cost = ModelCall.objects.filter(run_id=str(run_.id)).aggregate(c=Sum("cost_usd"), n=Sum("input_tokens"))
        rows.append({"incident": inc.key, "status": run_.status, "task_success": success, "verified": int(bool((s.get("verification") or {}).get("verified"))),
                     "tool_calls": len(tools), "tool_accuracy": round(tool_acc, 3), "iterations": s.get("iterations", 0),
                     "unique_tools": len(set(tools)), "input_tokens": cost["n"] or 0, "would_cost_usd": round(cost["c"] or 0, 5),
                     "duration_s": round(((run_.finished_at or run_.updated_at) - run_.created_at).total_seconds(), 1),
                     "run_id": str(run_.id)})
    avg = lambda k: round(sum(r[k] for r in rows) / len(rows), 4) if rows else 0  # noqa: E731
    return {"metrics": {"runs": len(rows), "task_success_rate": avg("task_success"), "verified_rate": avg("verified"),
                        "avg_tool_calls": avg("tool_calls"), "avg_tool_accuracy": avg("tool_accuracy"),
                        "completion_rate": avg_status(rows)},
            "tables": [table("Agent runs", rows)],
            "charts": [chart("bar", "Per-run trajectory", rows, "incident", ["tool_calls", "unique_tools", "iterations"]),
                       chart("bar", "Per-run success", rows, "incident", ["task_success", "verified", "tool_accuracy"])]}


def avg_status(rows) -> float:
    return round(sum(r["status"] in {"completed", "awaiting_approval"} for r in rows) / len(rows), 4) if rows else 0.0
