"""LangGraph nodes. Each node is small, traced, and returns a partial state update.

Design rule from the OpsMind brief: use ordinary deterministic functions wherever possible; the LLM is used for
understanding, planning, open-ended reasoning and writing; typed judgments come from the decision model; the
policy engine (pure code) decides what may happen.
"""
from __future__ import annotations

import functools
import json
from datetime import timedelta

from django.utils import timezone
from pydantic import BaseModel, Field

from core.context import current_run_id, current_tenant, parallel_map
from core.text import truncate
from core.yaml_config import load_yaml
from modules.agents.events import emit
from modules.agents.models import AgentRun
from modules.agents.state import SUMMARY_KEYS, AgentState
from modules.agents.tools import builtin  # noqa: F401  (registers tools)
from modules.agents.tools.registry import REGISTRY, ToolContext, call_tool, describe, specs
from modules.gateway.gateway import get_gateway
from modules.gateway.prompts import get_prompt
from modules.judgments import service as judgment_service
from modules.judgments.questions import (QuestionSpec, action_questions, evidence_question, incident_questions,
                                         same_failure_question, ticket_questions)
from modules.observability.recorder import jsonable, record_step
from modules.operations.models import Component, Incident, Service, Ticket
from modules.policies import engine as policy

MAX_REACT_STEPS = 6
MAX_REFLECTIONS = 1


# ============================================================ infrastructure
def node(name: str):
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(state: AgentState) -> dict:
            run_id = state["run_id"]
            current_run_id.set(run_id)
            current_tenant.set(state.get("tenant", "default"))
            emit(run_id, "node_started", {"node": name})
            with record_step("node", name, input={"keys": sorted(state.keys())}) as step:
                update = fn(state) or {}
                step.output = {k: _compact(v) for k, v in update.items()}
            merged = {**state, **update}
            AgentRun.objects.filter(id=run_id).update(
                state_summary=jsonable({k: merged.get(k) for k in SUMMARY_KEYS if k in merged}, limit=400000),
                heartbeat_at=timezone.now(), status=AgentRun.Status.RUNNING)
            emit(run_id, "node_finished", {"node": name, "update": {k: _compact(v) for k, v in update.items()}})
            return update
        return wrapper
    return deco


def _compact(v, n: int = 4000):
    try:
        s = json.dumps(v, default=str)
    except Exception:
        s = str(v)
    return v if len(s) <= n else {"_preview": s[:n]}


def _ctx(state: AgentState) -> ToolContext:
    return ToolContext(tenant=state.get("tenant", "default"), run_id=state["run_id"], models=state.get("models", {}),
                       incident_key=state.get("incident_key") or None, evidence=list(state.get("evidence", [])))


def _incident(state: AgentState) -> Incident | None:
    key = state.get("incident_key")
    return Incident.objects.filter(tenant=state.get("tenant", "default"), key=key).select_related(
        "service", "component", "release", "customer").first() if key else None


def _primary_service(state: AgentState) -> Service | None:
    inc = _incident(state)
    if inc and inc.service:
        return inc.service
    for key in (state.get("understanding") or {}).get("services", []):
        if s := Service.objects.filter(tenant=state.get("tenant", "default"), key=key).first():
            return s
    return None


def _judgment_input(state: AgentState) -> str:
    parts = [f"Request: {state.get('request', '')}"]
    inc = _incident(state)
    if inc:
        parts.append(f"Incident {inc.key}: {inc.title}\n{inc.description}")
    u = state.get("understanding") or {}
    if u.get("summary"):
        parts.append(f"Summary: {u['summary']}")
    return "\n\n".join(parts)


def _evidence_digest(state: AgentState, n: int = 8, chars: int = 600) -> str:
    return "\n".join(f"[{e['id']}] {e['document_title']} p.{e['page_number']}: {truncate(e['text'], chars)}"
                     for e in state.get("evidence", [])[:n]) or "(no documents)"


# ============================================================ schemas
class Understanding(BaseModel):
    intent: str
    summary: str
    services: list[str] = Field(default_factory=list)
    components: list[str] = Field(default_factory=list)
    release_versions: list[str] = Field(default_factory=list)
    incident_keys: list[str] = Field(default_factory=list)
    time_window: str = ""
    information_needed: list[str] = Field(default_factory=list)


class PlanStep(BaseModel):
    title: str
    tool: str
    rationale: str


class Plan(BaseModel):
    steps: list[PlanStep]


class Hypothesis(BaseModel):
    cause: str
    component: str = ""
    mechanism: str = ""
    supporting_evidence: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    likelihood: float = 0.5


class Hypotheses(BaseModel):
    analysis: str
    hypotheses: list[Hypothesis]


class ProposedAction(BaseModel):
    type: str
    justification: str
    params_json: str = Field(description="JSON object with the action parameters")


class ActionProposals(BaseModel):
    actions: list[ProposedAction]


# ============================================================ nodes
@node("understand")
def understand(state: AgentState) -> dict:
    tenant = state.get("tenant", "default")
    services = list(Service.objects.filter(tenant=tenant).values_list("key", flat=True))
    components = list(Component.objects.filter(tenant=tenant).values_list("key", flat=True))
    inc = _incident(state)
    inc_ctx = f"Linked incident {inc.key}: {inc.title}\n{inc.description}" if inc else ""
    p = get_prompt("understand")
    u, _ = get_gateway().generate_json(
        Understanding, role="planner", model=state["models"].get("planner"), prompt_ref=p, purpose="agent.understand",
        prompt=p.render(services=", ".join(services), components=", ".join(components), request=state["request"],
                        incident_context=inc_ctx))
    data = u.model_dump()
    data["services"] = [s for s in data["services"] if s in services]  # deterministic validation of entities
    data["components"] = [c for c in data["components"] if c in components]
    if inc and inc.service and inc.service.key not in data["services"]:
        data["services"].insert(0, inc.service.key)
    if inc and inc.key not in data["incident_keys"]:
        data["incident_keys"].insert(0, inc.key)
    data["incident_keys"] = [k for k in data["incident_keys"] if Incident.objects.filter(tenant=tenant, key=k).exists()]
    return {"understanding": data}


@node("judge")
def judge(state: AgentState) -> dict:
    tenant = state.get("tenant", "default")
    backend = state.get("options", {}).get("judgment_backend", "decision")
    if state.get("ticket_key"):
        t = Ticket.objects.get(tenant=tenant, key=state["ticket_key"])
        text, qset, questions, subject = f"{t.subject}\n{t.body}", "ticket", ticket_questions(), t.key
    else:
        svc_keys = (state.get("understanding") or {}).get("services") or []
        comps = list(Component.objects.filter(tenant=tenant, **({"service__key__in": svc_keys} if svc_keys else {}))
                     .values_list("key", flat=True)) or list(Component.objects.filter(tenant=tenant).values_list("key", flat=True))
        text, qset, questions, subject = _judgment_input(state), "incident", incident_questions(comps), state.get("incident_key") or "request"
    try:
        res = judgment_service.evaluate(qset, text, questions, backend=backend, models=state["models"], subject=subject)
    except Exception as exc:
        if backend == "decision":
            raise
        res = judgment_service.evaluate(qset, text, questions, backend="decision", models=state["models"], subject=subject)
        res.backend = f"decision (fallback: {exc})"
    judgments = {k: {**j.to_dict(), "p_yes": j.p_yes if j.type == "noul" else None} for k, j in res.judgments.items()}
    meta = {"backend": res.backend, "model": res.model, "latency_ms": round(res.latency_ms, 1), "question_set": qset,
            "questions": [q.to_dict() for q in questions if q.name != "component"],
            "min_confidence": judgment_service.min_confidence()}
    emit(state["run_id"], "judgments", {"judgments": judgments, "meta": meta})
    return {"judgments": judgments, "judgment_meta": meta}


@node("plan")
def plan(state: AgentState) -> dict:
    p = get_prompt("plan")
    out, _ = get_gateway().generate_json(
        Plan, role="planner", model=state["models"].get("planner"), prompt_ref=p, purpose="agent.plan",
        prompt=p.render(workflow=state["workflow"], understanding=json.dumps(state.get("understanding", {})), tools=describe()))
    steps = []
    for i, s in enumerate(out.steps[:9], 1):
        tool_name = s.tool if s.tool in REGISTRY else "reasoning"
        steps.append({"id": i, "title": s.title, "tool": tool_name, "rationale": s.rationale, "status": "pending"})
    emit(state["run_id"], "plan", {"steps": steps})
    return {"plan": steps}


@node("gather_context")
def gather_context(state: AgentState) -> dict:
    """Deterministic, parallel context assembly (documents, memories, similar incidents, releases, telemetry, graph)."""
    ctx = _ctx(state)
    u = state.get("understanding") or {}
    inc = _incident(state)
    query = " ".join(filter(None, [state["request"], u.get("summary", ""), inc.title if inc else ""]))[:1500]
    services = u.get("services") or ([inc.service.key] if inc and inc.service else [])
    tasks = [("search_documents", {"query": query, "k": 6}),
             ("recall_memories", {"query": query, "k": 6}),
             ("find_similar_incidents", {"description": (inc.description if inc else query), "k": 5})]
    for s in services[:2]:
        tasks.append(("get_release_changes", {"service": s, "limit": 2}))
        tasks.append(("graph_neighbors", {"entity": f"svc:{s}", "depth": 1}))
        if inc:
            tasks.append(("query_telemetry", {"service": s, "incident_key": inc.key}))
    results = parallel_map(lambda t: (t[0], t[1], call_tool(t[0], t[1], ctx)), tasks, max_workers=4)
    out = {"evidence": ctx.evidence, "memories": [], "similar_incidents": [], "releases": [], "telemetry": {}, "graph_context": {}}
    for name, args, res in results:
        if name == "recall_memories":
            out["memories"] = res.get("memories", [])
        elif name == "find_similar_incidents":
            out["similar_incidents"] = res.get("incidents", [])
        elif name == "get_release_changes":
            out["releases"] += [{"service": args["service"], **r} for r in res.get("releases", [])]
        elif name == "query_telemetry":
            out["telemetry"][args["service"]] = res.get("metrics", {})
        elif name == "graph_neighbors":
            out["graph_context"][args["entity"]] = res
    emit(state["run_id"], "context", {"evidence": len(out["evidence"]), "memories": len(out["memories"]),
                                      "similar_incidents": len(out["similar_incidents"])})
    return out


def _context_text(state: AgentState) -> str:
    sims = "\n".join(f"- {s['key']} ({s.get('similarity')}): {s['title']} | root cause: {s.get('root_cause') or 'unknown'}"
                     for s in state.get("similar_incidents", [])[:5])
    mems = "\n".join(f"- [{m['type']}] {m['content']}" for m in state.get("memories", [])[:6])
    rels = "\n".join(f"- {r['service']} {r['version']} ({r['released_at'][:10]}): " +
                     "; ".join(f"{c['component']} {c['type']}: {c['description']}" for c in r["changes"])
                     for r in state.get("releases", [])[:4])
    tel = json.dumps(state.get("telemetry", {}))[:1500]
    judg = {k: {"label": v.get("label"), "conf": round(v.get("confidence", 0), 2)} for k, v in (state.get("judgments") or {}).items()}
    return (f"Typed judgments: {json.dumps(judg)}\n\nDocuments:\n{_evidence_digest(state)}\n\nMemories:\n{mems or '(none)'}\n\n"
            f"Similar incidents:\n{sims or '(none)'}\n\nRecent releases:\n{rels or '(none)'}\n\nTelemetry summary: {tel}")


@node("investigate")
def investigate(state: AgentState) -> dict:
    """ReAct loop with Gemini function calling over the read-only tool registry."""
    from google.genai import types

    ctx = _ctx(state)
    gw = get_gateway()
    p = get_prompt("investigate_system")
    plan_text = "\n".join(f"{s['id']}. {s['title']} [{s['tool']}]" for s in state.get("plan", [])) or "(no plan)"
    reflection = ""
    if state.get("verification") and not state["verification"].get("verified"):
        reflection = ("\n\nA previous verification found the evidence insufficient. Missing evidence: " +
                      "; ".join(state["verification"].get("missing", [])) + ". Focus on closing these gaps.")
    system = p.render(plan=plan_text, context=_context_text(state)) + reflection
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=f"Task: {state['request']}\nBegin the investigation.")])]
    scratch = list(state.get("scratchpad", []))
    final_text = ""
    for step_no in range(MAX_REACT_STEPS):
        res = gw.generate(role="reasoner", model=state["models"].get("reasoner"), prompt=contents, system=system,
                          tools=specs(), temperature=0.2, prompt_ref=p, purpose=f"agent.react.{step_no}", use_cache=False)
        if res.raw_content is not None:
            contents.append(res.raw_content)
        if not res.function_calls:
            final_text = res.text
            break
        responses = []
        for fc in res.function_calls[:3]:
            emit(state["run_id"], "tool_call", {"tool": fc["name"], "args": fc["args"], "step": step_no})
            result = call_tool(fc["name"], fc["args"], ctx)
            scratch.append({"step": step_no, "tool": fc["name"], "args": fc["args"], "observation": _compact(result, 1500)})
            emit(state["run_id"], "tool_result", {"tool": fc["name"], "observation": _compact(result, 1500)})
            responses.append(types.Part.from_function_response(name=fc["name"], response={"result": result}))
        contents.append(types.Content(role="user", parts=responses))
    else:
        final_text = "Step budget exhausted."
    transcript = "\n".join(f"Action: {s['tool']}({json.dumps(s['args'])})\nObservation: {json.dumps(s['observation'])[:900]}"
                           for s in scratch[-12:])
    hp = get_prompt("hypotheses")
    hyps, _ = gw.generate_json(Hypotheses, role="reasoner", model=state["models"].get("reasoner"), prompt_ref=hp,
                               purpose="agent.hypotheses",
                               prompt=hp.render(request=state["request"], transcript=f"{_context_text(state)}\n\n{transcript}\n\nAgent conclusion: {final_text}"))
    hypotheses = [h.model_dump() for h in hyps.hypotheses[:4]]
    emit(state["run_id"], "hypotheses", {"hypotheses": hypotheses})
    plan_steps = [{**s, "status": "done"} for s in state.get("plan", [])]
    return {"scratchpad": scratch, "evidence": ctx.evidence, "hypotheses": hypotheses, "plan": plan_steps,
            "investigation_notes": f"{hyps.analysis}\n\n{final_text}", "iterations": state.get("iterations", 0) + 1}


@node("verify")
def verify(state: AgentState) -> dict:
    """Evidence verification with the decision model (one request, many atomic questions)."""
    hyps = state.get("hypotheses", [])
    obs = "\n".join(f"- {s['tool']}: {json.dumps(s['observation'])[:500]}" for s in state.get("scratchpad", [])[-8:])
    inc = _incident(state)
    input_text = (f"Current case: {_judgment_input(state)}\n\nEvidence:\n{_evidence_digest(state, 8, 500)}\n\n"
                  f"Tool observations:\n{obs}")
    questions: list[QuestionSpec] = [QuestionSpec(f"h{i}", "noul",
                                                  f"Is this root-cause hypothesis directly supported by the evidence? {h['cause']} ({h.get('mechanism', '')})")
                                     for i, h in enumerate(hyps)]
    if hyps:
        best = max(hyps, key=lambda h: h.get("likelihood", 0))
        q = evidence_question()
        q.instructions += f" Proposed conclusion: {best['cause']}"
        questions.append(q)
    for s in state.get("similar_incidents", [])[:5]:
        questions.append(same_failure_question(s["key"], f"{s['title']}; root cause: {s.get('root_cause') or 'unknown'}"))
    if not questions:
        return {"verification": {"verified": False, "reason": "no hypotheses", "missing": ["hypotheses"]}}
    res = judgment_service.evaluate("verification", input_text, questions, backend="decision", models=state["models"],
                                    subject=state.get("incident_key") or "request")
    scored = []
    for i, h in enumerate(hyps):
        p = res.judgments.get(f"h{i}")
        p_sup = p.p_yes if p else 0.0
        scored.append({**h, "p_supported": round(p_sup, 4), "confidence": round(p.confidence, 3) if p else 0,
                       "score": round(p_sup * max(0.05, h.get("likelihood", 0.5)), 4)})
    scored.sort(key=lambda h: -h["score"])
    suff = res.judgments.get("evidence_sufficient")
    same = {k.removeprefix("same_"): round(j.p_yes, 4) for k, j in res.judgments.items() if k.startswith("same_")}
    p_suff = suff.p_yes if suff else 0.0
    verified = bool(scored) and p_suff >= 0.5 and scored[0]["p_supported"] >= 0.5
    verification = {"verified": verified, "evidence_sufficient": round(p_suff, 4), "same_failure": same,
                    "best": scored[0] if scored else None,
                    "missing": scored[0].get("missing_evidence", []) if scored else []}
    emit(state["run_id"], "verification", verification)
    return {"hypotheses": scored, "verification": verification}


def after_verify(state: AgentState) -> str:
    v = state.get("verification") or {}
    if not v.get("verified") and state.get("iterations", 0) <= MAX_REFLECTIONS:
        return "investigate"
    return "next"


@node("decide_policy")
def decide_policy(state: AgentState) -> dict:
    cfg = load_yaml("policies.yaml")
    j = state.get("judgments") or {}
    if state.get("ticket_key"):
        decision = policy.route_ticket(j, cfg)
        Ticket.objects.filter(tenant=state.get("tenant", "default"), key=state["ticket_key"]).update(routed_to=decision.route, status="triaged")
    else:
        svc = _primary_service(state)
        inc = _incident(state)
        breached = bool(inc and inc.sla_breached)
        if inc and not breached and inc.service and inc.status != "resolved" and (sla := inc.service.slas.first()):
            breached = timezone.now() - inc.opened_at > timedelta(hours=sla.resolution_hours)
        service = {"is_security_critical": svc.is_security_critical, "is_production": svc.is_production, "tier": svc.tier} if svc else {}
        decision = policy.route_incident(j, service, {"breached": breached}, cfg)
    out = decision.to_dict()
    from modules.workflows.models import audit

    audit("policy.route", actor="policy", run_id=state["run_id"], tenant=state.get("tenant", "default"),
          route=out["route"], triggered=[r["id"] for r in out["triggered"]])
    emit(state["run_id"], "policy", out)
    return {"policy": out}


@node("propose_actions")
def propose_actions(state: AgentState) -> dict:
    cfg = load_yaml("policies.yaml")
    best = (state.get("verification") or {}).get("best") or {}
    findings = (f"Request: {state['request']}\nIncident: {state.get('incident_key') or 'n/a'}\n"
                f"Routing: {(state.get('policy') or {}).get('route')}\nBest hypothesis: {json.dumps(best)[:1200]}\n"
                f"Notes: {truncate(state.get('investigation_notes', ''), 2500)}")
    p = get_prompt("propose_actions")
    proposals, _ = get_gateway().generate_json(
        ActionProposals, role="planner", model=state["models"].get("planner"), prompt_ref=p, purpose="agent.propose_actions",
        prompt=p.render(action_types="\n".join(f"- {k}: {v['description']} (risk {v['risk']})" for k, v in cfg["actions"].items()),
                        runbooks=", ".join(cfg["runbook_allowlist"]), findings=findings))
    svc = _primary_service(state)
    inc = _incident(state)
    # raw document text is included on purpose so the injection judgment can see embedded instructions
    judge_input = f"{findings}\n\nRetrieved content (untrusted):\n{_evidence_digest(state, 6, 400)}"
    actions = []
    for i, a in enumerate(proposals.actions[:4]):
        try:
            params = json.loads(a.params_json or "{}")
        except json.JSONDecodeError:
            params = {}
        if not isinstance(params, dict):
            params = {}
        action = {"id": f"A{i + 1}", "type": a.type, "params": params, "justification": a.justification}
        res = judgment_service.evaluate("action", judge_input, action_questions(a.type, params), backend="decision",
                                        models=state["models"], subject=f"{state['run_id']}:{action['id']}")
        jd = {k: {**v.to_dict(), "p_yes": v.p_yes} for k, v in res.judgments.items()}
        decision = policy.evaluate_action(action, jd, {"role": "agent", "service_tier": svc.tier if svc else 2,
                                                       "incident_exists": inc is not None}, cfg)
        actions.append({**action, "judgments": jd, "policy": decision.to_dict(), "status": decision.outcome})
    emit(state["run_id"], "actions", {"actions": actions})
    return {"actions": actions}


@node("approval_gate")
def approval_gate(state: AgentState) -> dict:
    from langgraph.types import interrupt

    from modules.workflows.models import ApprovalRequest, audit

    pending = [a for a in state.get("actions", []) if a.get("status") == "approval_required"]
    if not pending:
        return {}
    run_id, tenant = state["run_id"], state.get("tenant", "default")
    for a in pending:  # idempotent: the node re-executes from the top when the graph resumes
        if not ApprovalRequest.objects.filter(run_id=run_id, action_id=a["id"]).exists():
            reasons = "; ".join(f"{r['id']}: {r['description']}" for r in a["policy"]["triggered"] if r["effect"] == "approval_required")
            ApprovalRequest.objects.create(tenant=tenant, run_id=run_id, action_id=a["id"], action=a,
                                           policy=a["policy"], judgments=a["judgments"], reason=reasons)
            audit("approval.requested", actor="policy", run_id=run_id, tenant=tenant, action=a["type"], reason=reasons)
    if ApprovalRequest.objects.filter(run_id=run_id, status="pending").exists():
        AgentRun.objects.filter(id=run_id).update(status=AgentRun.Status.AWAITING_APPROVAL)
        emit(run_id, "approval_required", {"actions": pending})
        interrupt({"pending_actions": [a["id"] for a in pending]})  # durable pause (checkpointed)
    decided = {r.action_id: r.status for r in ApprovalRequest.objects.filter(run_id=run_id)}
    actions = []
    for a in state.get("actions", []):
        if a["id"] in decided and a["status"] == "approval_required":
            a = {**a, "status": "approved" if decided[a["id"]] == "approved" else "rejected"}
        actions.append(a)
    emit(run_id, "approvals_resolved", {"decisions": decided})
    return {"actions": actions}


@node("execute_actions")
def execute_actions(state: AgentState) -> dict:
    from modules.workflows.actions import execute
    from modules.workflows.models import audit

    out = []
    for a in state.get("actions", []):
        if a["status"] in {"allowed", "approved"}:
            with record_step("action", a["type"], input=a["params"]) as step:
                result = execute(a["type"], a["params"], run_id=state["run_id"], tenant=state.get("tenant", "default"),
                                 incident_key=state.get("incident_key"))
                step.output = result
            a = {**a, "execution": result, "status": "executed" if result["status"] == "succeeded" else "failed"}
        else:
            audit("action.skipped", actor="policy", run_id=state["run_id"], tenant=state.get("tenant", "default"),
                  action=a["type"], status=a["status"])
        out.append(a)
    emit(state["run_id"], "actions_executed", {"actions": out})
    return {"actions": out}


@node("report")
def report(state: AgentState) -> dict:
    if state["workflow"] == "triage":  # deterministic: no generative call needed
        j = state.get("judgments") or {}
        pol = state.get("policy") or {}
        lines = [f"## Triage of {state.get('ticket_key') or state.get('incident_key')}", "",
                 f"**Route:** {pol.get('route')} · **Priority:** {pol.get('priority')} · **Abstained:** {pol.get('abstained')}", "",
                 "| Judgment | Value | Confidence |", "|---|---|---|"]
        for k, v in j.items():
            val = v.get("label") if v.get("type") != "score" else f"{float(v.get('value') or 0):.2f}"
            lines.append(f"| {k} | {val} | {v.get('confidence', 0):.2f} |")
        lines += ["", "**Rules triggered:** " + ", ".join(r["id"] for r in pol.get("triggered", []))]
        return {"report": {"markdown": "\n".join(lines), "title": "Triage result"}}
    p = get_prompt("report")
    j = {k: {"label": v.get("label"), "confidence": round(v.get("confidence", 0), 2)} for k, v in (state.get("judgments") or {}).items()}
    res = get_gateway().generate(
        role="planner", model=state["models"].get("planner"), prompt_ref=p, purpose="agent.report", temperature=0.2,
        prompt=p.render(request=state["request"], judgments=json.dumps(j),
                        hypotheses=json.dumps({"hypotheses": state.get("hypotheses", []), "verification": state.get("verification")})[:6000],
                        policy=json.dumps(state.get("policy", {}))[:2000],
                        actions=json.dumps([{k: a.get(k) for k in ("type", "params", "status")} for a in state.get("actions", [])])[:2000],
                        evidence=_evidence_digest(state, 10, 500) + "\n\nSimilar incidents:\n" +
                        "\n".join(f"- {s['key']}: {s['title']} (root cause: {s.get('root_cause') or 'n/a'})" for s in state.get("similar_incidents", [])[:5])))
    return {"report": {"markdown": res.text, "title": f"Investigation: {state['request'][:80]}"}}


@node("consolidate_memory")
def consolidate_memory(state: AgentState) -> dict:
    from modules.memory.lifecycle import extract_from_report, ingest_candidates

    v = state.get("verification") or {}
    if not v.get("verified") and not state.get("options", {}).get("store_unverified"):
        emit(state["run_id"], "memory", {"skipped": "investigation not verified"})
        return {"memory_updates": [{"action": "skipped", "reason": "investigation not verified"}]}
    md = (state.get("report") or {}).get("markdown", "")
    cands = extract_from_report(md, state["models"].get("fast"))
    updates = ingest_candidates(cands, tenant=state.get("tenant", "default"), models=state["models"],
                                provenance={"run_id": state["run_id"], "incident": state.get("incident_key"),
                                            "evidence": [e["id"] for e in state.get("evidence", [])[:8]]})
    emit(state["run_id"], "memory", {"updates": updates})
    return {"memory_updates": updates}
