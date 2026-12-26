"""Tool registry shared by the ReAct agent (Gemini function calling) and the MCP server."""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from modules.gateway.providers.base import ToolSpec
from modules.observability.recorder import record_step


@dataclass
class ToolContext:
    tenant: str
    run_id: str | None = None
    models: dict = field(default_factory=dict)
    incident_key: str | None = None
    evidence: list[dict] = field(default_factory=list)  # sink for documents found during the run


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    fn: Callable[[dict, ToolContext], Any]
    risk: str = "read"

    def spec(self) -> ToolSpec:
        return ToolSpec(self.name, self.description, self.parameters)


REGISTRY: dict[str, Tool] = {}


def tool(name: str, description: str, properties: dict[str, Any], required: list[str] | None = None):
    def deco(fn):
        REGISTRY[name] = Tool(name, description, {"type": "object", "properties": properties, "required": required or []}, fn)
        return fn
    return deco


def call_tool(name: str, args: dict, ctx: ToolContext, max_chars: int = 6000) -> dict:
    t = REGISTRY.get(name)
    if t is None:
        return {"error": f"unknown tool {name}"}
    with record_step("tool", name, input=args, run_id=ctx.run_id) as step:
        try:
            result = t.fn(args or {}, ctx)
        except Exception as exc:  # tool errors are returned to the model, not raised
            result = {"error": f"{type(exc).__name__}: {exc}"}
        text = json.dumps(result, default=str)
        if len(text) > max_chars:
            result = {"truncated": True, "data": text[:max_chars]}
        step.output = result
    return result if isinstance(result, dict) else {"result": result}


def specs(names: list[str] | None = None) -> list[ToolSpec]:
    return [t.spec() for n, t in REGISTRY.items() if names is None or n in names]


def describe() -> str:
    return "\n".join(f"- {t.name}: {t.description}" for t in REGISTRY.values())
