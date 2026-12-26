"""Workflow graphs. Five workflows reuse the same nodes in different orders."""
from __future__ import annotations

import threading

from langgraph.graph import END, START, StateGraph

from modules.agents import nodes as N
from modules.agents.state import AgentState

WORKFLOWS: dict[str, list[str]] = {
    "investigation": ["understand", "judge", "plan", "gather_context", "investigate", "verify", "decide_policy",
                      "propose_actions", "approval_gate", "execute_actions", "report", "consolidate_memory"],
    "triage": ["judge", "decide_policy", "report"],
    "release_impact": ["understand", "judge", "plan", "gather_context", "investigate", "verify", "report", "consolidate_memory"],
    "historical": ["understand", "plan", "gather_context", "investigate", "verify", "report", "consolidate_memory"],
    "remediation": ["understand", "judge", "gather_context", "decide_policy", "propose_actions", "approval_gate",
                    "execute_actions", "report"],
}
DESCRIPTIONS = {
    "investigation": "Autonomous incident investigation (all engines, approval-gated actions)",
    "triage": "Ticket triage: typed judgments + deterministic routing",
    "release_impact": "Release impact analysis: retrieval, graph relationships and reasoning",
    "historical": "Historical incident investigation: memory, multi-hop retrieval and planning",
    "remediation": "Remediation execution: tool use, durable workflow and human approval",
}
NODE_FNS = {name: getattr(N, name) for name in {n for seq in WORKFLOWS.values() for n in seq}}

_cache: dict[str, object] = {}
_lock = threading.Lock()


def build(workflow: str) -> StateGraph:
    seq = WORKFLOWS[workflow]
    g = StateGraph(AgentState)
    for name in seq:
        g.add_node(name, NODE_FNS[name])
    g.add_edge(START, seq[0])
    for a, b in zip(seq, seq[1:] + [None], strict=True):
        nxt = b or END
        if a == "verify":
            g.add_conditional_edges("verify", N.after_verify, {"investigate": "investigate", "next": nxt})
        else:
            g.add_edge(a, nxt)
    return g


def compiled(workflow: str):
    from modules.agents.checkpointer import get_checkpointer

    with _lock:
        if workflow not in _cache:
            _cache[workflow] = build(workflow).compile(checkpointer=get_checkpointer())
        return _cache[workflow]


def mermaid(workflow: str) -> str:
    return build(workflow).compile().get_graph().draw_mermaid()
