"""Qdrant wrapper. Vector indexes are DERIVED data and can be rebuilt from PostgreSQL at any time."""
from __future__ import annotations

import threading
from functools import lru_cache
from typing import Any

from core.config import settings

COLLECTIONS = {
    "chunks": "opsmind_chunks",
    "chunks_colbert": "opsmind_chunks_colbert",
    "pages_visual": "opsmind_pages_visual",
    "pages_colpali": "opsmind_pages_colpali",
    "incidents": "opsmind_incidents",
    "memories": "opsmind_memories",
}


class VectorStore:
    def __init__(self):
        from qdrant_client import QdrantClient

        if settings.qdrant_url:
            self.client = QdrantClient(url=settings.qdrant_url, timeout=60)
            self.mode = f"server {settings.qdrant_url}"
        else:
            settings.qdrant_path.mkdir(parents=True, exist_ok=True)
            self.client = QdrantClient(path=str(settings.qdrant_path))
            self.mode = f"embedded {settings.qdrant_path}"
        self._lock = threading.Lock()
        self._known: set[str] = set()

    def ensure(self, name: str, size: int, multivector: bool = False) -> str:
        from qdrant_client import models as qm

        coll = COLLECTIONS[name]
        if coll in self._known:
            return coll
        with self._lock:
            if not self.client.collection_exists(coll):
                params = qm.VectorParams(size=size, distance=qm.Distance.COSINE)
                if multivector:
                    params = qm.VectorParams(size=size, distance=qm.Distance.COSINE,
                                             multivector_config=qm.MultiVectorConfig(comparator=qm.MultiVectorComparator.MAX_SIM))
                self.client.create_collection(coll, vectors_config=params)
                for field in ("tenant", "document_id", "version_id", "is_current", "status", "mem_type", "key"):
                    try:
                        schema = qm.PayloadSchemaType.BOOL if field == "is_current" else qm.PayloadSchemaType.KEYWORD
                        self.client.create_payload_index(coll, field_name=field, field_schema=schema)
                    except Exception:
                        pass
            self._known.add(coll)
        return coll

    @staticmethod
    def _filter(filters: dict[str, Any] | None):
        from qdrant_client import models as qm

        if not filters:
            return None
        must = []
        for k, v in filters.items():
            if isinstance(v, (list, tuple, set)):
                must.append(qm.FieldCondition(key=k, match=qm.MatchAny(any=list(v))))
            else:
                must.append(qm.FieldCondition(key=k, match=qm.MatchValue(value=v)))
        return qm.Filter(must=must)

    def upsert(self, name: str, points: list[tuple[str, Any, dict]], size: int, multivector: bool = False,
               batch: int = 64) -> None:
        from qdrant_client import models as qm

        coll = self.ensure(name, size, multivector)
        for i in range(0, len(points), batch):
            self.client.upsert(coll, points=[qm.PointStruct(id=str(pid), vector=vec, payload=payload)
                                             for pid, vec, payload in points[i:i + batch]])

    def search(self, name: str, vector: Any, limit: int, filters: dict | None = None, size: int | None = None,
               multivector: bool = False) -> list[tuple[str, float, dict]]:
        coll = COLLECTIONS[name]
        if coll not in self._known and not self.client.collection_exists(coll):
            return []
        self._known.add(coll)
        res = self.client.query_points(coll, query=vector, limit=limit, query_filter=self._filter(filters),
                                       with_payload=True)
        return [(str(p.id), float(p.score), p.payload or {}) for p in res.points]

    def set_payload(self, name: str, payload: dict, filters: dict) -> None:
        coll = COLLECTIONS[name]
        if self.client.collection_exists(coll):
            self.client.set_payload(coll, payload=payload, points=self._filter(filters))

    def delete(self, name: str, ids: list[str] | None = None, filters: dict | None = None) -> None:
        from qdrant_client import models as qm

        coll = COLLECTIONS[name]
        if not self.client.collection_exists(coll):
            return
        if ids:
            self.client.delete(coll, points_selector=qm.PointIdsList(points=[str(i) for i in ids]))
        elif filters:
            self.client.delete(coll, points_selector=qm.FilterSelector(filter=self._filter(filters)))

    def count(self, name: str, filters: dict | None = None) -> int:
        coll = COLLECTIONS[name]
        if not self.client.collection_exists(coll):
            return 0
        return self.client.count(coll, count_filter=self._filter(filters), exact=True).count

    def drop(self, name: str) -> None:
        coll = COLLECTIONS[name]
        if self.client.collection_exists(coll):
            self.client.delete_collection(coll)
        self._known.discard(coll)

    def describe(self) -> str:
        names = [c.name for c in self.client.get_collections().collections]
        return f"{self.mode}; collections={len(names)}"


@lru_cache(maxsize=1)
def get_vector_store() -> VectorStore:
    return VectorStore()
