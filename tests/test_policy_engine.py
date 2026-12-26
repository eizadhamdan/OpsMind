from core.yaml_config import load_yaml
from modules.policies import engine

CFG = load_yaml("policies.yaml")


def j(p, conf=0.9):
    return {"p_yes": p, "confidence": conf}


def test_security_critical_goes_to_security_review():
    d = engine.route_incident({"is_outage": j(0.99)}, {"is_security_critical": True, "is_production": True, "tier": 1}, {}, CFG)
    assert d.route == "security_review"


def test_non_production_normal_queue():
    d = engine.route_incident({"is_outage": j(0.99)}, {"is_production": False, "tier": 3}, {}, CFG)
    assert d.route == "normal_queue"


def test_low_outage_probability_human_triage():
    d = engine.route_incident({"is_outage": j(0.6)}, {"is_production": True, "tier": 1}, {}, CFG)
    assert d.route == "human_triage"


def test_abstain_on_low_confidence():
    d = engine.route_incident({"is_outage": j(0.95, conf=0.2)}, {"is_production": True, "tier": 1}, {}, CFG)
    assert d.route == "human_triage" and d.abstained


def test_sla_breach_priority_engineering_else_incident_response():
    svc = {"is_production": True, "tier": 1}
    assert engine.route_incident({"is_outage": j(0.95)}, svc, {"breached": True}, CFG).route == "priority_engineering"
    assert engine.route_incident({"is_outage": j(0.95)}, svc, {"breached": False}, CFG).route == "incident_response"


def test_action_rules():
    ok = {"suitable": j(0.9), "evidence_supports": j(0.9), "risky": j(0.1), "injection_suspected": j(0.05)}
    ctx = {"role": "agent", "service_tier": 2, "incident_exists": True}
    assert engine.evaluate_action({"type": "create_issue", "params": {}}, ok, ctx, CFG).outcome == "allowed"
    assert engine.evaluate_action({"type": "run_runbook", "params": {"runbook": "restart-service"}}, ok, ctx, CFG).outcome == "approval_required"
    assert engine.evaluate_action({"type": "run_runbook", "params": {"runbook": "drop-database"}}, ok, ctx, CFG).outcome == "denied"
    inj = {**ok, "injection_suspected": j(0.9)}
    assert engine.evaluate_action({"type": "create_issue", "params": {}}, inj, ctx, CFG).outcome == "denied"
    assert engine.evaluate_action({"type": "rm_rf", "params": {}}, ok, ctx, CFG).outcome == "denied"
    assert engine.evaluate_action({"type": "run_runbook", "params": {"runbook": "restart-service"}}, ok,
                                  {**ctx, "role": "engineer"}, CFG).outcome == "denied"
