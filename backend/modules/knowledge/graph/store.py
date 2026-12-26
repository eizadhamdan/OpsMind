"""Knowledge graph store abstraction: Neo4j (default) or PostgreSQL tables (fallback)."""
from __future__ import annotations

from functools import lru_cache
from typing import Protocol

from core.config import settings

LABELS = {"Service", "Component", "Team", "Release", "Incident", "Customer", "Document"}
RELS = {"DEPENDS_ON", "HAS_COMPONENT", "OWNED_BY", "RELEASE_OF", "CHANGED", "AFFECTED", "INVOLVED", "AFTER_RELEASE",
        "REPORTED_BY", "MENTIONS", "USES", "REPLACED_BY", "AFFECTS", "DOCUMENTS"}


class GraphStore(Protocol):
    def upsert_nodes(self, tenant: str, label: str, rows: list[dict]) -> int: ...
    def upsert_edges(self, tenant: str, rel: str, rows: list[tuple[str, str, dict]]) -> int: ...
    def neighbors(self, tenant: str, key: str, depth: int = 1, limit: int = 80) -> dict: ...
    def overview(self, tenant: str, labels: list[str], limit: int = 200) -> dict: ...
    def clear(self, tenant: str) -> None: ...
    def describe(self) -> str: ...


@lru_cache(maxsize=1)
def get_graph_store() -> GraphStore:
    if settings.neo4j_enabled:
        try:
            from modules.knowledge.graph.neo4j_store import Neo4jStore

            return Neo4jStore()
        except Exception as exc:  # pragma: no cover
            import logging

            logging.getLogger(__name__).warning("Neo4j unavailable (%s); using PostgreSQL graph tables", exc)
    from modules.knowledge.graph.pg_store import PgGraphStore

    return PgGraphStore()
