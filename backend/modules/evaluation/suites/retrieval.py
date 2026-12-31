"""Retrieval benchmark: BM25 vs dense vs ColBERT vs Gemini-visual vs ColPali vs hybrid (+ rerankers).
Recall@K, nDCG@10, MRR, latency, indexing cost and the effect of document complexity."""
from __future__ import annotations

import time
import logging
from collections import defaultdict

from django.db.models import Sum

from modules.evaluation import metrics as M
from modules.evaluation.suites.common import chart, load_jsonl, stratified_sample, table
from modules.knowledge.models import DocumentVersion, Page
from modules.knowledge.retrieval import retrievers as R
from modules.knowledge.retrieval.base import rrf_fuse
from modules.knowledge.retrieval.rerank import rerank
from modules.knowledge.retrieval.service import search

log = logging.getLogger(__name__)

DEFAULTS = {"limit": 30, "rerankers": ["none", "decision"], "k": 10}


def _resolve(tenant: str, qrels: list[dict]) -> list[dict]:
    out = []
    for q in qrels:
        page = Page.objects.filter(tenant=tenant, document__title=q["doc_title"], number=q["page"], version__is_current=True).first()
        if page:
            out.append({**q, "page_id": page.id})
    return out


def run(params: dict, progress, tenant: str, models: dict) -> dict:
    p = {**DEFAULTS, **params}
    qrels = _resolve(tenant, load_jsonl("retrieval_qrels.jsonl"))
    if not qrels:
        return {"metrics": {}, "notes": ["No qrels resolved. Generate data with documents and ingest it first."]}
    sample = stratified_sample(qrels, "complexity", int(p["limit"]))
    available = [n for n, ok in R.available_retrievers().items() if ok]
    configs = [(n, [n], "none") for n in available]
    configs += [(f"hybrid+{rr}", available, rr) for rr in p["rerankers"]]
    k = int(p["k"])
    per_cfg = defaultdict(lambda: defaultdict(list))
    retriever_statuses = defaultdict(lambda: defaultdict(int))
    retriever_errors = {}
    for qi, q in enumerate(sample):
        progress(qi / len(sample), f"query {qi + 1}/{len(sample)}")
        ranked_by: dict = {}
        lat: dict = {}
        for n in available:
            t = time.perf_counter()
            try:
                ranked_by[n] = R.build(n, models.get("embedding")).search(q["query"], 20, tenant)
            except Exception as exc:
                ranked_by[n] = []
                retriever_errors[n] = f"{type(exc).__name__}: {exc}"
                retriever_statuses[n]["failed"] += 1
                log.exception("retrieval benchmark retriever %s failed for query %s", n, q["query"])
            else:
                retriever_statuses[n]["success"] += 1
            lat[n] = (time.perf_counter() - t) * 1000
        for name, names, rr in configs:
            t = time.perf_counter()
            hits = rrf_fuse({n: ranked_by[n] for n in names})
            if rr != "none":
                hits = rerank(q["query"], hits, rr, models)
            extra = (time.perf_counter() - t) * 1000
            ranked = [h.page_id for h in hits]
            rel = {q["page_id"]}
            m = per_cfg[name]
            m["recall@1"].append(M.recall_at_k(ranked, rel, 1))
            m["recall@5"].append(M.recall_at_k(ranked, rel, 5))
            m[f"recall@{k}"].append(M.recall_at_k(ranked, rel, k))
            m["ndcg@10"].append(M.ndcg_at_k(ranked, rel, 10))
            m["mrr"].append(M.reciprocal_rank(ranked, rel))
            m["latency_ms"].append(sum(lat[n] for n in names) + extra)
            m[f"recall@5|{q['complexity']}"].append(M.recall_at_k(ranked, rel, 5))
    rows, by_complexity = [], []
    complexities = sorted({q["complexity"] for q in sample})
    for name, m in per_cfg.items():
        rows.append({"config": name, **{key: round(sum(v) / len(v), 4) for key, v in m.items() if "|" not in key and key != "latency_ms"},
                     "p50_ms": round(M.percentile(m["latency_ms"], 50), 1), "p95_ms": round(M.percentile(m["latency_ms"], 95), 1)})
        by_complexity.append({"config": name, **{c: round(sum(m[f"recall@5|{c}"]) / max(1, len(m[f"recall@5|{c}"])), 4) for c in complexities}})
    versions = DocumentVersion.objects.filter(tenant=tenant, is_current=True, status="indexed")
    stage_ms = defaultdict(float)
    pages = 0
    for v in versions:
        pages += v.index_stats.get("pages", 0)
        for s, ms in v.index_stats.get("timings_ms", {}).items():
            stage_ms[s] += ms
    from modules.gateway.models import ModelCall

    ingest_tokens = ModelCall.objects.filter(tenant=tenant, purpose__startswith="ingest.").aggregate(t=Sum("input_tokens"), c=Sum("cost_usd"))
    indexing = [{"stage": s, "total_ms": round(ms, 1), "ms_per_page": round(ms / max(1, pages), 1)} for s, ms in sorted(stage_ms.items())]
    retriever_status = {
        name: ("failed" if counts["failed"] else "success")
        for name, counts in retriever_statuses.items()
    }
    benchmark_status = "partial" if "failed" in retriever_status.values() else "completed"
    return {
        "metrics": {"queries": len(sample), "retrievers": available, "indexed_pages": pages,
                    "ingest_input_tokens": ingest_tokens["t"] or 0, "ingest_would_cost_usd": round(ingest_tokens["c"] or 0, 5)},
        "benchmark_status": benchmark_status,
        "retrievers": retriever_status,
        "retriever_errors": retriever_errors,
        "tables": [table("Retrieval quality and latency", rows), table("Recall@5 by document complexity", by_complexity),
                   table("Indexing cost by stage", indexing)],
        "charts": [chart("bar", "Recall@5 / nDCG@10 / MRR", rows, "config", ["recall@5", "ndcg@10", "mrr"]),
                   chart("bar", "Recall@5 by document complexity", by_complexity, "config", complexities),
                   chart("bar", "Latency p50 / p95 (ms)", rows, "config", ["p50_ms", "p95_ms"]),
                   chart("bar", "Indexing ms per page by stage", indexing, "stage", ["ms_per_page"])],
    }
