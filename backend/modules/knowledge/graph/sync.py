"""Builds the knowledge graph from PostgreSQL (source of truth). Fully rebuildable."""
from __future__ import annotations

import re

from pydantic import BaseModel

from modules.knowledge.graph.store import get_graph_store
from modules.operations.models import Component, Customer, Incident, Release, ReleaseChange, Service, Team


def node_key(kind: str, ident: str) -> str:
    return f"{kind}:{ident}"


def sync_graph(tenant: str) -> dict:
    g = get_graph_store()
    counts = {}
    counts["teams"] = g.upsert_nodes(tenant, "Team", [{"key": node_key("team", t.key), "name": t.name}
                                                      for t in Team.objects.filter(tenant=tenant)])
    services = list(Service.objects.filter(tenant=tenant).select_related("owner_team"))
    counts["services"] = g.upsert_nodes(tenant, "Service", [
        {"key": node_key("svc", s.key), "name": s.name, "tier": s.tier, "production": s.is_production,
         "security_critical": s.is_security_critical} for s in services])
    comps = list(Component.objects.filter(tenant=tenant).select_related("service"))
    counts["components"] = g.upsert_nodes(tenant, "Component", [
        {"key": node_key("cmp", c.key), "name": c.name, "implementation": c.implementation} for c in comps])
    g.upsert_nodes(tenant, "Customer", [{"key": node_key("cust", c.key), "name": c.name, "plan": c.plan}
                                        for c in Customer.objects.filter(tenant=tenant)])
    releases = list(Release.objects.filter(tenant=tenant).select_related("service"))
    counts["releases"] = g.upsert_nodes(tenant, "Release", [
        {"key": node_key("rel", f"{r.service.key}@{r.version}"), "name": f"{r.service.key} {r.version}",
         "released_at": r.released_at.isoformat()} for r in releases])
    incidents = list(Incident.objects.filter(tenant=tenant).select_related("service", "component", "release", "customer"))
    counts["incidents"] = g.upsert_nodes(tenant, "Incident", [
        {"key": node_key("inc", i.key), "name": i.key, "title": i.title, "severity": i.severity, "status": i.status}
        for i in incidents])

    g.upsert_edges(tenant, "OWNED_BY", [(node_key("svc", s.key), node_key("team", s.owner_team.key), {})
                                        for s in services if s.owner_team])
    g.upsert_edges(tenant, "DEPENDS_ON", [(node_key("svc", s.key), node_key("svc", d.key), {})
                                          for s in services for d in s.depends_on.all()])
    g.upsert_edges(tenant, "HAS_COMPONENT", [(node_key("svc", c.service.key), node_key("cmp", c.key), {}) for c in comps])
    g.upsert_edges(tenant, "RELEASE_OF", [(node_key("rel", f"{r.service.key}@{r.version}"), node_key("svc", r.service.key), {})
                                          for r in releases])
    changes = ReleaseChange.objects.filter(tenant=tenant).select_related("release__service", "component")
    g.upsert_edges(tenant, "CHANGED", [(node_key("rel", f"{c.release.service.key}@{c.release.version}"),
                                        node_key("cmp", c.component.key),
                                        {"change_type": c.change_type, "risk": c.risk, "description": c.description})
                                       for c in changes if c.component])
    g.upsert_edges(tenant, "AFFECTED", [(node_key("inc", i.key), node_key("svc", i.service.key), {}) for i in incidents if i.service])
    g.upsert_edges(tenant, "INVOLVED", [(node_key("inc", i.key), node_key("cmp", i.component.key), {}) for i in incidents if i.component])
    g.upsert_edges(tenant, "AFTER_RELEASE", [(node_key("inc", i.key), node_key("rel", f"{i.release.service.key}@{i.release.version}"), {})
                                             for i in incidents if i.release])
    g.upsert_edges(tenant, "REPORTED_BY", [(node_key("inc", i.key), node_key("cust", i.customer.key), {}) for i in incidents if i.customer])
    counts["edges_synced"] = True
    return counts


def link_document(doc, pages) -> int:
    """Deterministic entity linking: services / incident keys / releases mentioned in page text."""
    tenant = doc.tenant
    g = get_graph_store()
    text = "\n".join(p.full_text for p in pages)
    services = set(Service.objects.filter(tenant=tenant).values_list("key", flat=True))
    found = {node_key("svc", s) for s in services if re.search(rf"\b{re.escape(s)}\b", text)}
    found |= {node_key("inc", k) for k in set(re.findall(r"\bINC-\d{3,6}\b", text))}
    for svc, ver in set(re.findall(r"\b([a-z]+(?:-[a-z]+)+)\s+(\d+\.\d+\.\d+)\b", text)):
        if svc in services:
            found.add(node_key("rel", f"{svc}@{ver}"))
    dkey = node_key("doc", str(doc.id))
    g.upsert_nodes(tenant, "Document", [{"key": dkey, "name": doc.title, "doc_type": doc.doc_type}])
    g.upsert_edges(tenant, "MENTIONS", [(dkey, k, {}) for k in found])
    return len(found)


class Relation(BaseModel):
    source: str
    relation: str
    target: str


class Relations(BaseModel):
    relations: list[Relation]


def llm_extract_relations(doc, model: str | None = None, max_chars: int = 12000) -> int:
    """Optional LLM relation extraction (uses free-tier quota; run via `manage.py extract_relations`)."""
    from modules.gateway.gateway import get_gateway
    from modules.gateway.prompts import get_prompt

    tenant = doc.tenant
    entities = [node_key("svc", k) for k in Service.objects.filter(tenant=tenant).values_list("key", flat=True)]
    entities += [node_key("cmp", k) for k in Component.objects.filter(tenant=tenant).values_list("key", flat=True)]
    text = "\n".join(p.full_text for p in doc.current_version.pages.all())[:max_chars]
    p = get_prompt("entity_extract")
    rels, _ = get_gateway().generate_json(Relations, role="fast", model=model, prompt=p.render(entities=", ".join(entities), text=text),
                                          prompt_ref=p, purpose="graph.extract")
    valid = set(entities)
    g = get_graph_store()
    n = 0
    for r in rels.relations:
        if r.source in valid and r.target in valid and r.relation in {"DEPENDS_ON", "USES", "REPLACED_BY", "AFFECTS"}:
            g.upsert_edges(tenant, r.relation, [(r.source, r.target, {"source": f"doc:{doc.id}", "extracted": True})])
            n += 1
    return n
