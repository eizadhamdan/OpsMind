"""MCP server exposing OpsMind's read-only tools (and a policy-guarded action proposal) to any MCP client.

Run:  uv run python backend/manage.py run_mcp_server            (stdio, e.g. for desktop MCP clients)
      uv run python backend/manage.py run_mcp_server --http     (streamable HTTP on :8765)
"""
from __future__ import annotations

import json

from mcp.server.fastmcp import FastMCP

from modules.agents.tools import builtin  # noqa: F401
from modules.agents.tools.registry import ToolContext, call_tool


def build_server(tenant: str = "default") -> FastMCP:
    from modules.gateway.catalog import effective_models_for_default_user

    mcp = FastMCP("opsmind", port=8765)
    models = effective_models_for_default_user()

    def ctx() -> ToolContext:
        return ToolContext(tenant=tenant, models=models)

    @mcp.tool()
    def search_documents(query: str, k: int = 5) -> str:
        """Hybrid multimodal search over OpsMind technical documents."""
        return json.dumps(call_tool("search_documents", {"query": query, "k": k}, ctx()))

    @mcp.tool()
    def find_similar_incidents(description: str, k: int = 5) -> str:
        """Find historical incidents similar to a description."""
        return json.dumps(call_tool("find_similar_incidents", {"description": description, "k": k}, ctx()))

    @mcp.tool()
    def get_incident(key: str) -> str:
        """Get an incident (e.g. INC-1042) with logs and release."""
        return json.dumps(call_tool("get_incident", {"key": key}, ctx()), default=str)

    @mcp.tool()
    def query_incidents(service: str = "", component: str = "", status: str = "", days: int = 0, limit: int = 10) -> str:
        """Query incidents by service/component/status."""
        args = {k: v for k, v in {"service": service, "component": component, "status": status, "days": days, "limit": limit}.items() if v}
        return json.dumps(call_tool("query_incidents", args, ctx()), default=str)

    @mcp.tool()
    def get_release_changes(service: str, version: str = "", limit: int = 3) -> str:
        """Recent releases and component changes for a service."""
        return json.dumps(call_tool("get_release_changes", {"service": service, "version": version or None, "limit": limit}, ctx()), default=str)

    @mcp.tool()
    def query_telemetry(service: str, metric: str = "", incident_key: str = "", hours: int = 24) -> str:
        """Baseline vs peak summary of a service metric."""
        args = {k: v for k, v in {"service": service, "metric": metric, "incident_key": incident_key, "hours": hours}.items() if v}
        return json.dumps(call_tool("query_telemetry", args, ctx()), default=str)

    @mcp.tool()
    def recall_memories(query: str, k: int = 5) -> str:
        """Recall persistent agent memories."""
        return json.dumps(call_tool("recall_memories", {"query": query, "k": k}, ctx()), default=str)

    @mcp.tool()
    def graph_neighbors(entity: str, depth: int = 1) -> str:
        """Knowledge-graph neighbourhood of an entity (svc:, cmp:, inc:, rel:)."""
        return json.dumps(call_tool("graph_neighbors", {"entity": entity, "depth": depth}, ctx()))

    @mcp.tool()
    def propose_action(action_type: str, params_json: str, context: str) -> str:
        """Ask OpsMind whether an action WOULD be allowed (judgments + deterministic policy). Never executes."""
        from core.yaml_config import load_yaml
        from modules.judgments import service
        from modules.judgments.questions import action_questions
        from modules.policies.engine import evaluate_action

        params = json.loads(params_json or "{}")
        res = service.evaluate("action", context, action_questions(action_type, params), backend="decision", models=models,
                               subject="mcp", persist=True)
        jd = {k: {**v.to_dict(), "p_yes": v.p_yes} for k, v in res.judgments.items()}
        decision = evaluate_action({"type": action_type, "params": params}, jd, {"role": "engineer"}, load_yaml("policies.yaml"))
        return json.dumps({"judgments": jd, "policy": decision.to_dict()})

    return mcp
