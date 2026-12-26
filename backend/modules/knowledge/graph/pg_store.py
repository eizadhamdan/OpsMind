from __future__ import annotations

from collections import deque

from django.db.models import Q

from modules.knowledge.graph.store import LABELS, RELS
from modules.knowledge.models import GraphEdge, GraphNode


class PgGraphStore:
    def upsert_nodes(self, tenant: str, label: str, rows: list[dict]) -> int:
        assert label in LABELS
        for row in rows:
            GraphNode.objects.update_or_create(tenant=tenant, key=row["key"], defaults={"label": label, "props": row})
        return len(rows)

    def upsert_edges(self, tenant: str, rel: str, rows: list[tuple[str, str, dict]]) -> int:
        assert rel in RELS
        for src, dst, props in rows:
            GraphEdge.objects.update_or_create(tenant=tenant, src=src, dst=dst, rel=rel, defaults={"props": props})
        return len(rows)

    def _pack(self, tenant: str, keys: set[str], edges: list[GraphEdge]) -> dict:
        nodes = GraphNode.objects.filter(tenant=tenant, key__in=keys)
        return {"nodes": [{"key": n.key, "label": n.label, "props": n.props} for n in nodes],
                "edges": [{"src": e.src, "dst": e.dst, "rel": e.rel} for e in edges]}

    def neighbors(self, tenant: str, key: str, depth: int = 1, limit: int = 80) -> dict:
        seen, frontier, edges = {key}, deque([(key, 0)]), []
        while frontier and len(edges) < limit:
            cur, d = frontier.popleft()
            if d >= depth:
                continue
            for e in GraphEdge.objects.filter(Q(src=cur) | Q(dst=cur), tenant=tenant)[:limit]:
                edges.append(e)
                other = e.dst if e.src == cur else e.src
                if other not in seen:
                    seen.add(other)
                    frontier.append((other, d + 1))
        return self._pack(tenant, seen, edges[:limit])

    def overview(self, tenant: str, labels: list[str], limit: int = 200) -> dict:
        keys = set(GraphNode.objects.filter(tenant=tenant, label__in=labels).values_list("key", flat=True))
        edges = list(GraphEdge.objects.filter(tenant=tenant, src__in=keys, dst__in=keys)[:limit])
        used = {e.src for e in edges} | {e.dst for e in edges}
        return self._pack(tenant, used or keys, edges)

    def clear(self, tenant: str) -> None:
        GraphNode.objects.filter(tenant=tenant).delete()
        GraphEdge.objects.filter(tenant=tenant).delete()

    def describe(self) -> str:
        return f"postgres graph tables; nodes={GraphNode.objects.count()}"
