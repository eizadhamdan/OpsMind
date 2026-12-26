"""Incident similarity index (Gemini embeddings in Qdrant) used for "find similar historical incidents"."""
from __future__ import annotations

import uuid

from core.config import settings
from modules.knowledge.vectorstore import get_vector_store
from modules.operations.models import Incident


def _text(i: Incident) -> str:
    parts = [i.key, i.title, i.description]
    if i.root_cause:
        parts.append(f"Root cause: {i.root_cause}")
    return "\n".join(parts)


def _pid(i: Incident) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"opsmind:incident:{i.tenant}:{i.key}"))


def index_incidents(tenant: str, only_missing: bool = True, model: str | None = None) -> int:
    from modules.gateway.gateway import get_gateway

    store = get_vector_store()
    qs = list(Incident.objects.filter(tenant=tenant).select_related("service", "component"))
    if only_missing:
        existing = store.count("incidents", {"tenant": tenant})
        if existing >= len(qs):
            return 0
    vecs = get_gateway().embed([_text(i) for i in qs], task="document", model=model, purpose="index.incidents")
    store.upsert("incidents", [(_pid(i), v, {"tenant": tenant, "key": i.key, "service": i.service.key if i.service else "",
                                              "component": i.component.key if i.component else "", "status": i.status,
                                              "source": i.source}) for i, v in zip(qs, vecs, strict=True)],
                 size=settings.embedding_dim)
    return len(qs)


def similar_incidents(text: str, tenant: str, k: int = 5, exclude: str | None = None, model: str | None = None) -> list[dict]:
    from modules.gateway.gateway import get_gateway

    vec = get_gateway().embed([text], task="query", model=model, purpose="retrieval.similar_incidents")[0]
    hits = get_vector_store().search("incidents", vec, k + 1, {"tenant": tenant})
    keys = [p["key"] for _, _, p in hits if p.get("key") != exclude][:k]
    incs = {i.key: i for i in Incident.objects.filter(tenant=tenant, key__in=keys).select_related("service", "component", "release")}
    scores = {p["key"]: s for _, s, p in hits}
    out = []
    for key in keys:
        i = incs.get(key)
        if i:
            out.append({"key": i.key, "title": i.title, "similarity": round(scores[key], 4), "status": i.status,
                        "service": i.service.key if i.service else None, "component": i.component.key if i.component else None,
                        "release": i.release.version if i.release else None, "root_cause": i.root_cause,
                        "resolution": i.resolution, "opened_at": i.opened_at.isoformat(), "description": i.description})
    return out
