"""Workflow reliability benchmark (no model calls): crash recovery from checkpoints, retries, idempotency,
durable interrupts and completion."""
from __future__ import annotations

import uuid
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from modules.agents.checkpointer import get_checkpointer
from modules.evaluation.suites.common import chart, table
from modules.workflows.actions import execute
from modules.workflows.models import ActionExecution, InternalIssue

DEFAULTS = {"trials": 10}


class S(TypedDict, total=False):
    n: int
    log: list


def _graph(fail_flags: dict):
    def a(s: S):
        return {"n": s.get("n", 0) + 1, "log": s.get("log", []) + ["a"]}

    def b(s: S):
        if fail_flags.get("crash"):
            fail_flags["crash"] = False
            raise RuntimeError("simulated worker crash")
        return {"log": s["log"] + ["b"]}

    def gate(s: S):
        decision = interrupt({"need": "approval"})
        return {"log": s["log"] + [f"gate:{decision}"]}

    def c(s: S):
        return {"log": s["log"] + ["c"]}

    g = StateGraph(S)
    for name, fn in (("a", a), ("b", b), ("gate", gate), ("c", c)):
        g.add_node(name, fn)
    g.add_edge(START, "a")
    g.add_edge("a", "b")
    g.add_edge("b", "gate")
    g.add_edge("gate", "c")
    g.add_edge("c", END)
    return g.compile(checkpointer=get_checkpointer())


def run(params: dict, progress, tenant: str, models: dict) -> dict:
    trials = int({**DEFAULTS, **params}["trials"])
    from modules.agents.graphs import WORKFLOWS, build
    graph_rows = []
    graph_metrics = {}
    for workflow, expected_nodes in WORKFLOWS.items():
        graph = build(workflow)
        compiled_graph = graph.compile()
        node_names = list(compiled_graph.get_graph().nodes)
        graph_rows.append({"workflow": workflow, "nodes": ",".join(expected_nodes),
                           "constructed": int(all(node in node_names for node in expected_nodes))})
        graph_metrics[f"{workflow}_constructed"] = int(all(node in node_names for node in expected_nodes))
    rec, completed, a_reexec = 0, 0, 0
    for i in range(trials):
        progress(i / (trials * 3), f"recovery trial {i}")
        flags = {"crash": True}
        g = _graph(flags)
        cfg = {"configurable": {"thread_id": f"bench-wf-{uuid.uuid4().hex}"}}
        try:
            g.invoke({"n": 0, "log": []}, cfg)
        except RuntimeError:
            pass
        g.invoke(None, cfg)  # recover from last checkpoint (a is NOT re-executed)
        snap = g.get_state(cfg)
        rec += int(bool(snap.next) and snap.values["log"] == ["a", "b"])
        a_reexec += int(snap.values.get("n", 0) > 1)
        g.invoke(Command(resume="approved"), cfg)  # durable interrupt / resume
        final = g.get_state(cfg)
        completed += int(not final.next and final.values["log"][-1] == "c")
    retry_rows = []
    for fails in (0, 1, 2, 3):
        ok, attempts = 0, 0
        for t in range(trials):
            r = execute("run_runbook", {"runbook": "restart-service", "service": "bench", "_inject_failures": fails, "trial": f"{uuid.uuid4().hex}"},
                        run_id=f"bench-{fails}-{t}", tenant="bench-workflows", max_attempts=3)
            ok += int(r["status"] == "succeeded")
            attempts += r["attempts"]
        retry_rows.append({"injected_failures": fails, "success_rate": round(ok / trials, 3), "avg_attempts": round(attempts / trials, 2)})
    progress(0.7, "idempotency")
    dup_ok = 0
    for t in range(trials):
        rid = f"bench-idem-{uuid.uuid4().hex[:8]}"
        params_ = {"title": "Idempotency check", "body": "x", "team": "sre"}
        r1 = execute("create_issue", params_, run_id=rid, tenant="bench-workflows")
        r2 = execute("create_issue", params_, run_id=rid, tenant="bench-workflows")
        dup_ok += int(r2.get("idempotent_replay") and InternalIssue.objects.filter(tenant="bench-workflows", run_id=rid).count() == 1
                      and r1["result"] == r2["result"])
    ActionExecution.objects.filter(tenant="bench-workflows").delete()
    InternalIssue.objects.filter(tenant="bench-workflows").delete()
    metrics = {"recovery_rate": round(rec / trials, 3), "completed_after_resume": round(completed / trials, 3),
               "nodes_reexecuted_after_crash_rate": round(a_reexec / trials, 3), "idempotency_rate": round(dup_ok / trials, 3),
               "checkpointer": type(get_checkpointer()).__name__, **graph_metrics}
    return {"metrics": metrics, "tables": [table("Registered workflow graph coverage", graph_rows),
                                           table("Retries with injected transient failures (max 3 attempts)", retry_rows)],
            "charts": [chart("bar", "Retry success vs injected failures", retry_rows, "injected_failures", ["success_rate", "avg_attempts"])],
            "notes": ["With MemorySaver (non-Postgres) checkpoints don't survive a process restart; use PostgreSQL for real durability."]}
