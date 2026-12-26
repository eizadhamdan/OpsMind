from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from modules.gateway.types import DecisionResult, LLMResult


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON schema (object)


@dataclass
class GenerateRequest:
    model: str
    contents: Any  # str | list[str|bytes-image dict|native content]
    system: str | None = None
    schema: Any = None  # pydantic model class
    tools: list[ToolSpec] = field(default_factory=list)
    temperature: float = 0.2
    max_output_tokens: int | None = None
    timeout_s: int = 90


class Provider(Protocol):
    name: str

    def generate(self, req: GenerateRequest) -> LLMResult: ...
    def embed(self, model: str, items: list[Any], task: str, dim: int) -> tuple[list[list[float]], int]: ...
    def decide(self, model: str, input: Any, questions: dict[str, dict]) -> DecisionResult: ...
    def list_models(self) -> list[str]: ...
