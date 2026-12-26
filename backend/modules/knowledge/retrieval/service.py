"""Unified retrieval entry point: parallel retrievers -> RRF fusion -> rerank -> evidence assembly."""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field

from core.context import parallel_map
from modules.knowledge.models import Page
from modules.knowledge.retrieval import retrievers as R
from modules.knowledge.retrieval.base import Candidate, rrf_fuse
from modules.knowledge.retrieval.rerank import rerank


@dataclass
class Evidence:
    id: str
    page_id: int
    document_id: int
    document_title: str
    doc_type: str
    version: int
    page_number: int
    image_key: str
    text: str
    highlights: list
    complexity: str
    score: float
    retrievers: dict
    source_type: str = ""


@dataclass
class SearchResult:
    query: str
    evidence: list[Evidence]
    per_retriever: dict[str, list[dict]] = field(default_factory=dict)
    timings_ms: dict[str, float] = field(default_factory=dict)
    retrievers: list[str] = field(default_factory=list)
    rerank: str = "none"

    def to_dict(self) -> dict:
        return asdict(self)


def default_retrievers() -> list[str]:
    return [n for n, ok in R.available_retrievers().items() if ok]


def search(query: str, *, tenant: str, retrievers: list[str] | None = None, k: int = 8, rerank_strategy: str = "none",
           models: dict | None = None, per_retriever_k: int = 20, weights: dict | None = None) -> SearchResult:
    models = models or {}
    names = [n for n in (retrievers or default_retrievers()) if R.available_retrievers().get(n)]
    timings: dict[str, float] = {}

    def run(name: str) -> tuple[str, list[Candidate]]:
        t = time.perf_counter()
        try:
            out = R.build(name, models.get("embedding")).search(query, per_retriever_k, tenant)
        except Exception:
            out = []
        timings[name] = round((time.perf_counter() - t) * 1000, 1)
        return name, out

    ranked = dict(parallel_map(run, names, max_workers=len(names) or 1))
    t = time.perf_counter()
    fused = rrf_fuse(ranked, weights=weights)
    timings["fusion"] = round((time.perf_counter() - t) * 1000, 1)
    t = time.perf_counter()
    fused = rerank(query, fused, rerank_strategy, models)
    timings["rerank"] = round((time.perf_counter() - t) * 1000, 1)
    evidence = assemble_evidence(fused[:k])
    per = {n: [{"page_id": c.page_id, "score": round(c.score, 4)} for c in cands[:k]] for n, cands in ranked.items()}
    return SearchResult(query=query, evidence=evidence, per_retriever=per, timings_ms=timings, retrievers=names,
                        rerank=rerank_strategy)


def assemble_evidence(hits) -> list[Evidence]:
    pages = {p.id: p for p in Page.objects.filter(id__in=[h.page_id for h in hits]).select_related("document", "version")}
    from modules.knowledge.models import Chunk

    chunks = {c.id: c for c in Chunk.objects.filter(id__in=[h.chunk_id for h in hits if h.chunk_id])}
    out = []
    for i, h in enumerate(hits, start=1):
        p = pages.get(h.page_id)
        if p is None:
            continue
        ch = chunks.get(h.chunk_id) if h.chunk_id else None
        text = ch.text if ch else (p.caption or p.ocr_text or p.text)[:1200]
        out.append(Evidence(id=f"E{i}", page_id=p.id, document_id=p.document_id, document_title=p.document.title,
                            doc_type=p.document.doc_type, version=p.version.version, page_number=p.number,
                            image_key=p.image_key, text=text, highlights=ch.bboxes if ch else [],
                            complexity=p.complexity, score=round(h.score, 5), retrievers=h.contributions,
                            source_type=p.document.source_type))
    return out
