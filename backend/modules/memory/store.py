"""Persistence helpers keeping PostgreSQL (truth) and the Qdrant memory index in sync."""
from __future__ import annotations

from core.config import settings
from modules.knowledge.vectorstore import get_vector_store
from modules.memory.models import MemoryEvent, MemoryItem


def embed_memory_texts(texts: list[str], model: str | None = None) -> list[list[float]]:
    from modules.gateway.gateway import get_gateway

    return get_gateway().embed(texts, task="document", model=model, purpose="memory.embed")


def index(items: list[MemoryItem], vectors: list[list[float]] | None = None, model: str | None = None) -> None:
    if not items:
        return
    vectors = vectors or embed_memory_texts([m.content for m in items], model)
    get_vector_store().upsert("memories", [(str(m.id), v, payload(m)) for m, v in zip(items, vectors, strict=True)],
                              size=settings.embedding_dim)


def payload(m: MemoryItem) -> dict:
    return {"tenant": m.tenant, "mem_type": m.mem_type, "status": m.status, "subject": m.subject,
            "predicate": m.predicate}


def update_status(m: MemoryItem, status: str) -> None:
    m.status = status
    m.save(update_fields=["status", "valid_to", "updated_at"])
    try:
        from qdrant_client import models as qm

        store = get_vector_store()
        store.client.set_payload(store.ensure("memories", settings.embedding_dim), payload={"status": status},
                                 points=qm.PointIdsList(points=[str(m.id)]))
    except Exception:
        pass


def log_event(m: MemoryItem | None, event: str, details: dict | None = None, run_id: str | None = None,
              tenant: str = "default") -> None:
    MemoryEvent.objects.create(tenant=m.tenant if m else tenant, memory=m, event=event, details=details or {}, run_id=run_id)


def reindex_memories(tenant: str) -> int:
    items = list(MemoryItem.objects.filter(tenant=tenant).exclude(status=MemoryItem.Status.DELETED))
    index(items)
    return len(items)
