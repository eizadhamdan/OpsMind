from __future__ import annotations

from core.config import settings
from modules.knowledge.graph.store import LABELS, RELS


class Neo4jStore:
    def __init__(self):
        from neo4j import GraphDatabase

        self.driver = GraphDatabase.driver(settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password))
        self.driver.verify_connectivity()
        with self.driver.session() as s:
            s.run("CREATE INDEX entity_tenant_key IF NOT EXISTS FOR (n:Entity) ON (n.tenant, n.key)")

    def upsert_nodes(self, tenant: str, label: str, rows: list[dict]) -> int:
        assert label in LABELS
        q = (f"UNWIND $rows AS row MERGE (n:Entity {{tenant: $tenant, key: row.key}}) "
             f"SET n:{label}, n += row, n.label = '{label}'")
        with self.driver.session() as s:
            s.run(q, rows=rows, tenant=tenant)
        return len(rows)

    def upsert_edges(self, tenant: str, rel: str, rows: list[tuple[str, str, dict]]) -> int:
        assert rel in RELS
        q = (f"UNWIND $rows AS row MATCH (a:Entity {{tenant: $tenant, key: row.src}}) "
             f"MATCH (b:Entity {{tenant: $tenant, key: row.dst}}) MERGE (a)-[r:{rel}]->(b) SET r += row.props")
        with self.driver.session() as s:
            s.run(q, rows=[{"src": a, "dst": b, "props": p} for a, b, p in rows], tenant=tenant)
        return len(rows)

    def _to_graph(self, records) -> dict:
        nodes, edges = {}, set()
        for rec in records:
            for n in rec["nodes"]:
                d = dict(n)
                nodes[d["key"]] = {"key": d["key"], "label": d.get("label", ""), "props": d}
            for r in rec["rels"]:
                edges.add((r.start_node["key"], r.end_node["key"], r.type))
        return {"nodes": list(nodes.values()), "edges": [{"src": a, "dst": b, "rel": t} for a, b, t in edges]}

    def neighbors(self, tenant: str, key: str, depth: int = 1, limit: int = 80) -> dict:
        depth = max(1, min(3, depth))
        q = (f"MATCH p=(n:Entity {{tenant:$tenant, key:$key}})-[*1..{depth}]-(m:Entity {{tenant:$tenant}}) "
             "WITH p LIMIT $limit RETURN nodes(p) AS nodes, relationships(p) AS rels")
        with self.driver.session() as s:
            return self._to_graph(list(s.run(q, tenant=tenant, key=key, limit=limit)))

    def overview(self, tenant: str, labels: list[str], limit: int = 200) -> dict:
        labels = [lb for lb in labels if lb in LABELS]
        q = ("MATCH p=(a:Entity {tenant:$tenant})-[r]->(b:Entity {tenant:$tenant}) "
             "WHERE a.label IN $labels AND b.label IN $labels WITH p LIMIT $limit "
             "RETURN nodes(p) AS nodes, relationships(p) AS rels")
        with self.driver.session() as s:
            return self._to_graph(list(s.run(q, tenant=tenant, labels=labels, limit=limit)))

    def clear(self, tenant: str) -> None:
        with self.driver.session() as s:
            s.run("MATCH (n:Entity {tenant:$tenant}) DETACH DELETE n", tenant=tenant)

    def describe(self) -> str:
        with self.driver.session() as s:
            n = s.run("MATCH (n:Entity) RETURN count(n) AS c").single()["c"]
        return f"neo4j {settings.neo4j_uri}; nodes={n}"
