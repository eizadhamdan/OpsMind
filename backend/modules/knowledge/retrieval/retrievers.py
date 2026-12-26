"""Individual retrievers: BM25 (sparse lexical), dense (Gemini text embeddings), ColBERT (late interaction),
Gemini visual (page-image embeddings), ColPali (visual late interaction)."""
from __future__ import annotations

import threading

from django.core.cache import cache

from core.config import settings
from core.text import tokenize
from modules.knowledge.models import Chunk
from modules.knowledge.retrieval.base import Candidate
from modules.knowledge.vectorstore import get_vector_store

_bm25_cache: dict[tuple[str, int], tuple[object, list[tuple[int, int, str]]]] = {}
_bm25_lock = threading.Lock()


class BM25Retriever:
    name = "bm25"

    def _index(self, tenant: str):
        from rank_bm25 import BM25Okapi

        ver = cache.get(f"bm25:ver:{tenant}") or 0
        key = (tenant, ver)
        with _bm25_lock:
            if key not in _bm25_cache:
                rows = list(Chunk.objects.filter(tenant=tenant, version__is_current=True)
                            .values_list("id", "page_id", "text", "document__title"))
                docs = [(cid, pid, text) for cid, pid, text, _ in rows]
                corpus = [tokenize(f"{title} {text}") or ["_"] for _, _, text, title in rows]
                _bm25_cache.clear()
                _bm25_cache[key] = (BM25Okapi(corpus) if corpus else None, docs)
            return _bm25_cache[key]

    def search(self, query: str, k: int, tenant: str) -> list[Candidate]:
        bm25, docs = self._index(tenant)
        if bm25 is None:
            return []
        scores = bm25.get_scores(tokenize(query))
        top = sorted(range(len(scores)), key=lambda i: -scores[i])[:k]
        return [Candidate(page_id=docs[i][1], chunk_id=docs[i][0], text=docs[i][2], score=float(scores[i]),
                          retriever=self.name) for i in top if scores[i] > 0]


class DenseRetriever:
    name = "dense"

    def __init__(self, model: str | None = None):
        self.model = model

    def search(self, query: str, k: int, tenant: str) -> list[Candidate]:
        from modules.gateway.gateway import get_gateway

        vec = get_gateway().embed([query], task="query", model=self.model, purpose="retrieval.dense")[0]
        hits = get_vector_store().search("chunks", vec, k, {"tenant": tenant, "is_current": True})
        texts = dict(Chunk.objects.filter(id__in=[h[2]["chunk_id"] for h in hits]).values_list("id", "text"))
        return [Candidate(page_id=p["page_id"], chunk_id=p["chunk_id"], text=texts.get(p["chunk_id"], ""), score=s,
                          retriever=self.name) for _, s, p in hits]


class ColBERTRetriever:
    name = "colbert"

    def search(self, query: str, k: int, tenant: str) -> list[Candidate]:
        if not settings.colbert_enabled:
            return []
        from modules.knowledge.encoders import colbert

        hits = get_vector_store().search("chunks_colbert", colbert.embed_query(query), k, {"tenant": tenant, "is_current": True})
        texts = dict(Chunk.objects.filter(id__in=[h[2]["chunk_id"] for h in hits]).values_list("id", "text"))
        return [Candidate(page_id=p["page_id"], chunk_id=p["chunk_id"], text=texts.get(p["chunk_id"], ""), score=s,
                          retriever=self.name) for _, s, p in hits]


class GeminiVisualRetriever:
    """Text query -> gemini-embedding-2 -> nearest rendered page images (cross-modal)."""

    name = "visual"

    def __init__(self, model: str | None = None):
        self.model = model

    def search(self, query: str, k: int, tenant: str) -> list[Candidate]:
        from modules.gateway.gateway import get_gateway

        vec = get_gateway().embed([query], task="query", model=self.model, purpose="retrieval.visual")[0]
        hits = get_vector_store().search("pages_visual", vec, k, {"tenant": tenant, "is_current": True})
        return [Candidate(page_id=p["page_id"], score=s, retriever=self.name) for _, s, p in hits]


class ColPaliRetriever:
    name = "colpali"

    def search(self, query: str, k: int, tenant: str) -> list[Candidate]:
        from modules.knowledge.encoders import colpali

        if not colpali.enabled():
            return []
        hits = get_vector_store().search("pages_colpali", colpali.embed_query(query), k, {"tenant": tenant, "is_current": True})
        return [Candidate(page_id=p["page_id"], score=s, retriever=self.name) for _, s, p in hits]


def available_retrievers() -> dict[str, bool]:
    from modules.gateway import catalog
    from modules.knowledge.encoders import colpali

    emb = catalog.effective_models_for_default_user().get("embedding", "")
    return {"bm25": True, "dense": True,
            "visual": settings.visual_embeddings_enabled and bool(catalog.model_info(emb).get("multimodal")),
            "colbert": settings.colbert_enabled, "colpali": colpali.enabled()}


def build(name: str, embedding_model: str | None = None):
    return {"bm25": lambda: BM25Retriever(), "dense": lambda: DenseRetriever(embedding_model),
            "colbert": lambda: ColBERTRetriever(), "visual": lambda: GeminiVisualRetriever(embedding_model),
            "colpali": lambda: ColPaliRetriever()}[name]()
