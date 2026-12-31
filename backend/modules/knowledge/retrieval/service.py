"""Unified retrieval entry point: parallel retrievers -> RRF fusion -> rerank -> evidence assembly."""
from __future__ import annotations

import time
import logging
from dataclasses import asdict, dataclass, field

from core.context import parallel_map
from modules.knowledge.models import Page
from modules.knowledge.retrieval import retrievers as R
from modules.knowledge.retrieval.base import Candidate, rrf_fuse
from modules.knowledge.retrieval.rerank import rerank

log = logging.getLogger(__name__)


@dataclass
class RetrieverResult:
    retriever: str
    status: str
    documents: list
    elapsed_ms: float
    error: str | None = None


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
    retriever_status: dict[str, str] = field(default_factory=dict)
    retriever_errors: dict[str, str] = field(default_factory=dict)
    benchmark_status: str = "completed"

    def to_dict(self) -> dict:
        return asdict(self)


def default_retrievers() -> list[str]:
    return [n for n, ok in R.available_retrievers().items() if ok]


def search(query: str, *, tenant: str, retrievers: list[str] | None = None, k: int = 8, rerank_strategy: str = "none",
           models: dict | None = None, per_retriever_k: int = 20, weights: dict | None = None) -> SearchResult:
    models = models or {}
    names = list(retrievers or default_retrievers())
    available = R.available_retrievers()
    timings: dict[str, float] = {}
    statuses: dict[str, str] = {}
    errors: dict[str, str] = {}

    def run(name: str) -> tuple[str, RetrieverResult]:
        t = time.perf_counter()
        if not available.get(name):
            timings[name] = 0.0
            statuses[name] = "disabled"
            return name, RetrieverResult(name, "disabled", [], 0.0)
        try:
            out = R.build(name, models.get("embedding")).search(query, per_retriever_k, tenant)
            elapsed = round((time.perf_counter() - t) * 1000, 1)
            timings[name] = elapsed
            statuses[name] = "success"
            return name, RetrieverResult(name, "success", out, elapsed)
        except Exception as exc:
            elapsed = round((time.perf_counter() - t) * 1000, 1)
            timings[name] = elapsed
            statuses[name] = "failed"
            errors[name] = f"{type(exc).__name__}: {exc}"
            log.exception("retriever %s failed for tenant=%s query=%r", name, tenant, query)
            return name, RetrieverResult(name, "failed", [], elapsed, errors[name])

    results = dict(parallel_map(run, names, max_workers=len(names) or 1))
    ranked = {name: result.documents for name, result in results.items() if result.status == "success"}
    t = time.perf_counter()
    fused = rrf_fuse(ranked, weights=weights)
    timings["fusion"] = round((time.perf_counter() - t) * 1000, 1)
    t = time.perf_counter()
    fused = rerank(query, fused, rerank_strategy, models)
    timings["rerank"] = round((time.perf_counter() - t) * 1000, 1)
    evidence = assemble_evidence(fused[:k])
    per = {n: [{"page_id": c.page_id, "score": round(c.score, 4)} for c in cands[:k]] for n, cands in ranked.items()}
    benchmark_status = "partial" if "failed" in statuses.values() else "completed"
    return SearchResult(query=query, evidence=evidence, per_retriever=per, timings_ms=timings, retrievers=names,
                        rerank=rerank_strategy, retriever_status=statuses, retriever_errors=errors,
                        benchmark_status=benchmark_status)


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
