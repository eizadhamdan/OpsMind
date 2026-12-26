from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    run_id: str
    tenant: str
    workflow: str
    request: str
    incident_key: str
    ticket_key: str
    models: dict[str, str]
    options: dict[str, Any]
    understanding: dict
    judgments: dict
    judgment_meta: dict
    plan: list[dict]
    evidence: list[dict]
    memories: list[dict]
    similar_incidents: list[dict]
    releases: list[dict]
    telemetry: dict
    graph_context: dict
    scratchpad: list[dict]
    investigation_notes: str
    hypotheses: list[dict]
    verification: dict
    iterations: int
    policy: dict
    actions: list[dict]
    report: dict
    memory_updates: list[dict]
    errors: list[str]

# Keys persisted to AgentRun.state_summary for the UI (cheap to read, no checkpoint decoding)
SUMMARY_KEYS = ["understanding", "judgments", "judgment_meta", "plan", "evidence", "memories", "similar_incidents",
                "releases", "telemetry", "graph_context", "scratchpad", "hypotheses", "verification", "policy", "actions",
                "report", "memory_updates", "errors", "iterations"]
