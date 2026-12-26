"""Memory lifecycle: extraction -> dedup/merge -> contradiction detection -> versioning (temporal facts)
-> consolidation -> expiry -> deletion. Every transition is logged as a MemoryEvent (provenance)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Literal

import numpy as np
from django.utils import timezone
from pydantic import BaseModel, Field

from core.text import sha256
from modules.memory import store
from modules.memory.config import mcfg
from modules.memory.models import MemoryItem

log = logging.getLogger(__name__)


class MemoryCandidate(BaseModel):
    type: Literal["semantic", "episodic", "procedural", "temporal"]
    content: str
    subject: str = ""
    predicate: str = ""
    object: str = ""
    valid_from: str | None = None
    importance: float = Field(default=0.5, ge=0, le=1)
    confidence: float = Field(default=0.8, ge=0, le=1)


class MemoryCandidates(BaseModel):
    memories: list[MemoryCandidate]


def extract_from_report(report: str, model: str | None = None) -> list[MemoryCandidate]:
    from modules.gateway.gateway import get_gateway
    from modules.gateway.prompts import get_prompt

    p = get_prompt("memory_extract")
    out, _ = get_gateway().generate_json(MemoryCandidates, role="fast", model=model, prompt=p.render(report=report[:20000]),
                                         prompt_ref=p, purpose="memory.extract", temperature=0.1)
    return out.memories[:8]


def _parse_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _expiry(mem_type: str) -> datetime | None:
    days = mcfg()["ttl_days"].get(mem_type)
    return timezone.now() + timedelta(days=days) if days else None


def _conflicts(old: MemoryItem, new_text: str, model: str | None) -> float:
    from modules.gateway.gateway import get_gateway

    res = get_gateway().decide(
        f"Statement A (older): {old.content}\nStatement B (newer): {new_text}",
        {"conflict": {"type": "noul", "instructions":
                      "Do statements A and B make incompatible claims about the same subject, so that B replaces A?"}},
        model=model, purpose="memory.conflict")
    a = res.answers.get("conflict")
    return float(a.noul) if a and a.noul is not None else 0.0


def ingest_candidates(cands: list[MemoryCandidate], *, tenant: str, provenance: dict, models: dict | None = None) -> list[dict]:
    """Returns a list of {action, memory_id, content} describing what happened to each candidate."""
    from modules.knowledge.vectorstore import get_vector_store

    models = models or {}
    cfg = mcfg()
    if not cands:
        return []
    vectors = store.embed_memory_texts([c.content for c in cands], models.get("embedding"))
    results = []
    now = timezone.now()
    for cand, vec in zip(cands, vectors, strict=True):
        h = sha256(f"{cand.type}|{cand.content.strip().lower()}")
        exact = MemoryItem.objects.filter(tenant=tenant, content_hash=h, status=MemoryItem.Status.ACTIVE).first()
        if exact:
            _merge(exact, provenance, cand)
            results.append({"action": "merged_exact", "memory_id": str(exact.id), "content": cand.content})
            continue
        hits = get_vector_store().search("memories", vec, 5, {"tenant": tenant, "status": "active", "mem_type": cand.type})
        dup = next((h_ for h_ in hits if h_[1] >= cfg["dedup_similarity"]), None)
        if dup:
            existing = MemoryItem.objects.filter(id=dup[0]).first()
            if existing:
                _merge(existing, provenance, cand)
                results.append({"action": "merged_similar", "memory_id": str(existing.id), "similarity": round(dup[1], 3),
                                "content": cand.content})
                continue
        # contradiction / temporal change detection
        superseded: MemoryItem | None = None
        candidates_old: list[MemoryItem] = []
        if cand.subject and cand.predicate:
            candidates_old = list(MemoryItem.objects.filter(tenant=tenant, status=MemoryItem.Status.ACTIVE,
                                                            subject__iexact=cand.subject, predicate__iexact=cand.predicate)
                                  .exclude(obj__iexact=cand.object))
        candidates_old += [m for m in MemoryItem.objects.filter(id__in=[h_[0] for h_ in hits if h_[1] >= cfg["conflict_similarity"]])
                           if m not in candidates_old]
        for old in candidates_old[:3]:
            p_conflict = _conflicts(old, cand.content, models.get("decision"))
            if p_conflict >= cfg["conflict_probability"]:
                superseded = old
                break
        valid_from = _parse_dt(cand.valid_from) or now
        item = MemoryItem.objects.create(
            tenant=tenant, mem_type=cand.type, content=cand.content, subject=cand.subject[:200],
            predicate=cand.predicate[:120], obj=cand.object[:300], valid_from=valid_from,
            version=(superseded.version + 1) if superseded else 1, supersedes=superseded,
            importance=cand.importance, confidence=cand.confidence, expires_at=_expiry(cand.type),
            provenance=[{**provenance, "at": now.isoformat()}], content_hash=h)
        store.index([item], [vec])
        store.log_event(item, "created", {"candidate": cand.model_dump()}, provenance.get("run_id"))
        if superseded:
            superseded.valid_to = valid_from
            store.update_status(superseded, MemoryItem.Status.SUPERSEDED)
            store.log_event(superseded, "superseded", {"by": str(item.id)}, provenance.get("run_id"))
            results.append({"action": "superseded", "memory_id": str(item.id), "previous_id": str(superseded.id),
                            "content": cand.content})
        else:
            results.append({"action": "created", "memory_id": str(item.id), "content": cand.content})
    return results


def _merge(m: MemoryItem, provenance: dict, cand: MemoryCandidate) -> None:
    m.provenance = (m.provenance or []) + [{**provenance, "at": timezone.now().isoformat()}]
    m.importance = min(1.0, max(m.importance, cand.importance) + 0.05)
    m.confidence = min(1.0, max(m.confidence, cand.confidence))
    m.save(update_fields=["provenance", "importance", "confidence", "updated_at"])
    store.log_event(m, "merged", {"content": cand.content}, provenance.get("run_id"))


def expire(tenant: str | None = None) -> int:
    qs = MemoryItem.objects.filter(status=MemoryItem.Status.ACTIVE, expires_at__lte=timezone.now())
    if tenant:
        qs = qs.filter(tenant=tenant)
    n = 0
    for m in qs:
        store.update_status(m, MemoryItem.Status.EXPIRED)
        store.log_event(m, "expired")
        n += 1
    return n


def delete(m: MemoryItem, hard: bool = False) -> None:
    from modules.knowledge.vectorstore import get_vector_store

    get_vector_store().delete("memories", ids=[str(m.id)])
    if hard:
        store.log_event(None, "purged", {"id": str(m.id), "content": m.content}, tenant=m.tenant)
        m.delete()
    else:
        store.update_status(m, MemoryItem.Status.DELETED)
        store.log_event(m, "deleted")


def consolidate(tenant: str, models: dict | None = None) -> list[dict]:
    """Cluster similar old episodic memories and summarize each cluster into a semantic memory."""
    from modules.gateway.gateway import get_gateway
    from modules.gateway.prompts import get_prompt

    cfg = mcfg()["consolidation"]
    models = models or {}
    cutoff = timezone.now() - timedelta(days=cfg["min_age_days"])
    items = list(MemoryItem.objects.filter(tenant=tenant, mem_type="episodic", status="active", created_at__lte=cutoff)[:300])
    if len(items) < cfg["min_cluster_size"]:
        return []
    vecs = np.array(store.embed_memory_texts([m.content for m in items], models.get("embedding")))
    sims = vecs @ vecs.T
    used, created = set(), []
    p = get_prompt("memory_consolidate")
    for i in range(len(items)):
        if i in used:
            continue
        cluster = [j for j in range(len(items)) if j not in used and sims[i, j] >= cfg["similarity"]]
        if len(cluster) < cfg["min_cluster_size"]:
            continue
        used.update(cluster)
        members = [items[j] for j in cluster]
        res = get_gateway().generate(role="fast", model=models.get("fast"), prompt_ref=p, purpose="memory.consolidate",
                                     prompt=p.render(memories="\n".join(f"- {m.content}" for m in members)))
        summary = res.text.strip()
        if not summary:
            continue
        outcome = ingest_candidates([MemoryCandidate(type="semantic", content=summary, importance=0.7)], tenant=tenant,
                                    provenance={"consolidated_from": [str(m.id) for m in members]}, models=models)
        for m in members:
            store.update_status(m, MemoryItem.Status.CONSOLIDATED)
            store.log_event(m, "consolidated", {"into": outcome[0]["memory_id"] if outcome else None})
        created.append({"summary": summary, "members": len(members)})
    return created
