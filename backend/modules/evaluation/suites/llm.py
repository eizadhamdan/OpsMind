"""LLM benchmark: different Gemini models for planning (tool coverage + decision-model grading) and reasoning
(does the top hypothesis identify the labelled component / failure mode?)."""
from __future__ import annotations

import json
import time

from modules.agents.nodes import Hypotheses, Plan
from modules.agents.tools import builtin  # noqa: F401
from modules.agents.tools.registry import describe
from modules.evaluation import metrics as M
from modules.evaluation.suites.common import chart, table
from modules.gateway.gateway import get_gateway
from modules.gateway.prompts import get_prompt
from modules.operations.models import Incident
from modules.operations.synthetic.catalog import FAILURE_MODES

DEFAULTS = {"models": ["gemini-3.8-flash", "gemini-3.5-flash-lite"], "limit": 5}


def _expected_tools(inc: Incident) -> set[str]:
    s = {"search_documents", "find_similar_incidents", "query_telemetry"}
    if inc.labels.get("release_related"):
        s.add("get_release_changes")
    return s


def run(params: dict, progress, tenant: str, models: dict) -> dict:
    p = {**DEFAULTS, **params}
    incs = list(Incident.objects.filter(tenant=tenant, source="synthetic").select_related("service", "component", "release")[: int(p["limit"])])
    if not incs:
        return {"metrics": {}, "notes": ["No incidents."]}
    gw = get_gateway()
    pp, hp = get_prompt("plan"), get_prompt("hypotheses")
    rows = []
    total = len(p["models"]) * len(incs)
    n = 0
    for model in p["models"]:
        cov, graded, correct, lat, toks = [], [], [], [], []
        for inc in incs:
            n += 1
            progress(n / total, f"{model} {inc.key}")
            u = {"intent": "investigate", "summary": inc.description, "services": [inc.service.key], "incident_keys": [inc.key]}
            t = time.perf_counter()
            try:
                plan, res = gw.generate_json(Plan, role="planner", model=model, prompt_ref=pp, purpose="bench.llm.plan",
                                             prompt=pp.render(workflow="investigation", understanding=json.dumps(u), tools=describe()))
            except Exception:
                cov.append(0.0)
                continue
            lat.append((time.perf_counter() - t) * 1000)
            toks.append(res.input_tokens + res.output_tokens)
            exp = _expected_tools(inc)
            cov.append(len({s.tool for s in plan.steps} & exp) / len(exp))
            dec = gw.decide(f"Task: investigate {inc.key}: {inc.description}\nPlan:\n" + "\n".join(f"{i+1}. {s.title} [{s.tool}]" for i, s in enumerate(plan.steps)),
                            {"good": {"type": "noul", "instructions": "Is this a complete, well-ordered plan that checks recent changes, "
                                      "telemetry, similar incidents and documentation before concluding?"}},
                            model=models.get("decision"), purpose="bench.llm.grade")
            graded.append(dec.answers["good"].noul or 0.0)
            changes = "; ".join(f"{c.component.key if c.component else ''} {c.change_type}: {c.description}" for c in inc.release.changes.all()) if inc.release else "none"
            logs = "; ".join(x.message for x in inc.logs.all()[:5])
            ctx = f"Incident: {inc.description}\nRelease changes: {changes}\nLogs: {logs}"
            try:
                hyps, _ = gw.generate_json(Hypotheses, role="reasoner", model=model, prompt_ref=hp, purpose="bench.llm.reason",
                                           prompt=hp.render(request=f"Find the root cause of {inc.key}", transcript=ctx))
                top = (hyps.hypotheses[0].cause + " " + hyps.hypotheses[0].component + " " + hyps.hypotheses[0].mechanism).lower() if hyps.hypotheses else ""
            except Exception:
                top = ""
            fm = FAILURE_MODES[inc.labels["failure_mode"]]
            keywords = [w for w in fm["title"].lower().split() if len(w) > 3]
            correct.append(int(inc.component.name.lower() in top or sum(w in top for w in keywords) >= max(1, len(keywords) // 2)))
        avg = lambda xs: round(sum(xs) / len(xs), 4) if xs else 0  # noqa: E731
        rows.append({"model": model, "plan_tool_coverage": avg(cov), "plan_quality_p": avg(graded), "root_cause_accuracy": avg(correct),
                     "p50_plan_ms": round(M.percentile(lat, 50), 1), "avg_tokens": round(avg(toks), 1)})
    return {"metrics": {"incidents": len(incs)}, "tables": [table("Planning & reasoning by model", rows)],
            "charts": [chart("bar", "Planning and reasoning quality", rows, "model", ["plan_tool_coverage", "plan_quality_p", "root_cause_accuracy"]),
                       chart("bar", "Plan latency (ms)", rows, "model", ["p50_plan_ms"])]}
