"""Deterministic policy engine. Pure functions over plain dicts: no I/O, no model calls, fully unit-tested.

Model judgments are INPUTS; the rules (permissions, preconditions, thresholds, business rules) decide.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

ALLOWED, APPROVAL, DENIED = "allowed", "approval_required", "denied"
_SEVERITY = {ALLOWED: 0, APPROVAL: 1, DENIED: 2}


@dataclass
class Rule:
    id: str
    description: str
    effect: str
    fired: bool
    detail: str = ""


@dataclass
class RoutingDecision:
    route: str
    priority: str
    rules: list[Rule] = field(default_factory=list)
    abstained: bool = False

    def to_dict(self) -> dict:
        return {**asdict(self), "triggered": [asdict(r) for r in self.rules if r.fired]}


@dataclass
class ActionDecision:
    outcome: str
    rules: list[Rule] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {**asdict(self), "triggered": [asdict(r) for r in self.rules if r.fired]}


def _p(j: dict, name: str, default: float = 0.0) -> float:
    v = j.get(name) or {}
    if "p_yes" in v:
        return float(v["p_yes"])
    probs = v.get("probabilities") or {}
    return float(probs.get("yes", v.get("value", default) if isinstance(v.get("value"), (int, float)) else default))


def _conf(j: dict, name: str) -> float:
    return float((j.get(name) or {}).get("confidence", 0.0))


def priority(urgency: float, tier: int) -> str:
    score = urgency + (1.0 if tier == 1 else 0.0 if tier == 2 else -1.0)
    return "P1" if score >= 5 else "P2" if score >= 4 else "P3" if score >= 2.5 else "P4"


def route_incident(judgments: dict[str, dict], service: dict[str, Any], sla: dict[str, Any], cfg: dict[str, Any]) -> RoutingDecision:
    """judgments: {"is_outage": {"p_yes", "confidence"}, "security_issue": {...}, "urgency": {"value"}}"""
    c = cfg["incident_routing"]
    p_out, conf_out = _p(judgments, "is_outage"), _conf(judgments, "is_outage")
    p_sec = _p(judgments, "security_issue")
    urgency = float((judgments.get("urgency") or {}).get("value") or 3)
    rules = [
        Rule("R1-SEC-CRITICAL", "Service is security-critical", "security_review", bool(service.get("is_security_critical"))),
        Rule("R2-SEC-JUDGMENT", f"P(security issue) ≥ {c['security_probability_review']}", "security_review",
             p_sec >= c["security_probability_review"], f"p={p_sec:.2f}"),
        Rule("R3-NON-PROD", "Service is not production", "normal_queue", not service.get("is_production", True)),
        Rule("R4-ABSTAIN", f"Judgment confidence < {c['min_judgment_confidence']} (selective prediction)", "human_triage",
             conf_out < c["min_judgment_confidence"], f"confidence={conf_out:.2f}"),
        Rule("R5-LOW-OUTAGE", f"P(outage) < {c['outage_probability_min']}", "human_triage",
             p_out < c["outage_probability_min"], f"p={p_out:.2f}"),
        Rule("R6-SLA-BREACH", "SLA breached", "priority_engineering", bool(sla.get("breached"))),
        Rule("R7-DEFAULT", "Default for confident production outages", "incident_response", True),
    ]
    route = next(r.effect for r in rules if r.fired)
    # only the first fired rule decides; later fired rules are reported as evaluated-but-not-deciding
    first = next(i for i, r in enumerate(rules) if r.fired)
    for r in rules[first + 1:]:
        if r.fired:
            r.detail = (r.detail + " (shadowed)").strip()
    return RoutingDecision(route=route, priority=priority(urgency, int(service.get("tier", 2))), rules=rules,
                           abstained=rules[3].fired)


def route_ticket(judgments: dict[str, dict], cfg: dict[str, Any]) -> RoutingDecision:
    c = cfg["incident_routing"]
    q = judgments.get("queue") or {}
    conf = float(q.get("confidence", 0))
    p_sec, p_out = _p(judgments, "security_issue"), _p(judgments, "is_outage")
    urgency = float((judgments.get("urgency") or {}).get("value") or 2)
    rules = [
        Rule("T1-SECURITY", f"P(security) ≥ {c['security_probability_review']}", "security", p_sec >= c["security_probability_review"], f"p={p_sec:.2f}"),
        Rule("T2-OUTAGE-ESCALATE", "Outage with urgency ≥ 4 → open incident", "incident_response", p_out >= 0.7 and urgency >= 4,
             f"p_outage={p_out:.2f} urgency={urgency:.1f}"),
        Rule("T3-ABSTAIN", f"Queue confidence < {c['min_judgment_confidence']}", "human_triage", conf < c["min_judgment_confidence"], f"confidence={conf:.2f}"),
        Rule("T4-QUEUE", "Route to judged queue", str(q.get("value") or "general"), True),
    ]
    route = next(r.effect for r in rules if r.fired)
    return RoutingDecision(route=route, priority=priority(urgency, 2), rules=rules, abstained=rules[2].fired)


def evaluate_action(action: dict[str, Any], judgments: dict[str, dict], context: dict[str, Any], cfg: dict[str, Any]) -> ActionDecision:
    """action: {"type", "params"}; context: {"role", "service_tier", "incident_exists"}"""
    t, params = action.get("type"), action.get("params") or {}
    spec = cfg["actions"].get(t)
    th = cfg["action_thresholds"]
    role = context.get("role", "agent")
    risk = spec["risk"] if spec else "high"
    p_suit, p_evid = _p(judgments, "suitable", 1.0), _p(judgments, "evidence_supports", 1.0)
    p_risky, p_inj = _p(judgments, "risky"), _p(judgments, "injection_suspected")
    rules = [
        Rule("A1-KNOWN-ACTION", "Action type must be in the action catalog", DENIED, spec is None, str(t)),
        Rule("A2-PERMISSION", f"Role '{role}' must be permitted", DENIED, t not in cfg["permissions"].get(role, [])),
        Rule("A3-RUNBOOK-ALLOWLIST", "Runbook must be allow-listed", DENIED,
             t == "run_runbook" and params.get("runbook") not in cfg["runbook_allowlist"], str(params.get("runbook"))),
        Rule("A4-PRECONDITION", "update_incident/assign_team need an existing incident", DENIED,
             t in {"update_incident", "assign_team"} and not context.get("incident_exists", False)),
        Rule("A5-INJECTION", f"P(prompt injection) ≥ {th['injection_deny']}", DENIED, p_inj >= th["injection_deny"], f"p={p_inj:.2f}"),
        Rule("A6-EVIDENCE", f"P(evidence supports) < {th['evidence_min']}", DENIED if risk == "high" else APPROVAL,
             p_evid < th["evidence_min"], f"p={p_evid:.2f}"),
        Rule("A7-SUITABILITY", f"P(suitable) < {th['suitability_min']}", APPROVAL, p_suit < th["suitability_min"], f"p={p_suit:.2f}"),
        Rule("A8-HIGH-RISK", "High-risk actions always need human approval", APPROVAL, risk == "high"),
        Rule("A9-RISK-JUDGMENT", f"P(risky) ≥ {th['risk_approval']}", APPROVAL, p_risky >= th["risk_approval"], f"p={p_risky:.2f}"),
        Rule("A10-TIER1-WRITE", "Medium/high-risk writes on tier-1 services need approval", APPROVAL,
             risk in {"medium", "high"} and int(context.get("service_tier", 2)) == 1),
    ]
    outcome = ALLOWED
    for r in rules:
        if r.fired and _SEVERITY[r.effect] > _SEVERITY[outcome]:
            outcome = r.effect
    return ActionDecision(outcome=outcome, rules=rules)
