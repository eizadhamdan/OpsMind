"""Infrastructure benchmark: p50/p95 latency per model & kind (from the gateway ledger), retrieval throughput
under concurrency, cache hit rate and cost."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.db import close_old_connections
from django.db.models import Count, Sum
from django.utils import timezone

from core.context import current_tenant
from modules.evaluation import metrics as M
from modules.evaluation.suites.common import chart, table
from modules.gateway.models import ModelCall
from modules.knowledge.retrieval.retrievers import BM25Retriever

DEFAULTS = {"days": 7, "concurrency": [1, 4, 8], "requests": 40}
QUERIES = ["connection pool exhaustion", "certificate expired", "rollback release", "rate limiter 429", "memory leak OOMKilled",
           "consumer lag", "replica lag stale data", "feature flag rollout"]


def run(params: dict, progress, tenant: str, models: dict) -> dict:
    p = {**DEFAULTS, **params}
    since = timezone.now() - timedelta(days=int(p["days"]))
    qs = ModelCall.objects.filter(tenant=tenant, created_at__gte=since)
    rows = []
    for g in qs.values("model_used", "kind").annotate(n=Count("id"), cost=Sum("cost_usd"), tin=Sum("input_tokens"), tout=Sum("output_tokens")):
        lats = list(qs.filter(model_used=g["model_used"], kind=g["kind"], cache_hit=False, status__in=["ok", "fallback"]).values_list("latency_ms", flat=True))
        rows.append({"model": g["model_used"], "kind": g["kind"], "calls": g["n"], "p50_ms": round(M.percentile(lats, 50), 1),
                     "p95_ms": round(M.percentile(lats, 95), 1), "input_tokens": g["tin"] or 0, "output_tokens": g["tout"] or 0,
                     "would_cost_usd": round(g["cost"] or 0, 5),
                     "error_rate": round(qs.filter(model_used=g["model_used"], kind=g["kind"], status="error").count() / max(1, g["n"]), 4)})
    total = qs.count()
    cache_rate = qs.filter(cache_hit=True).count() / max(1, total)
    bm25 = BM25Retriever()
    bm25.search("warmup", 5, tenant)
    tp_rows = []
    for ci, c in enumerate(p["concurrency"]):
        progress(ci / len(p["concurrency"]), f"throughput c={c}")
        lat = []

        def one(i):
            current_tenant.set(tenant)
            t = time.perf_counter()
            bm25.search(QUERIES[i % len(QUERIES)], 10, tenant)
            lat.append((time.perf_counter() - t) * 1000)
            close_old_connections()

        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=c) as ex:
            list(ex.map(one, range(int(p["requests"]))))
        wall = time.perf_counter() - t0
        tp_rows.append({"concurrency": c, "throughput_rps": round(int(p["requests"]) / wall, 1), "p50_ms": round(M.percentile(lat, 50), 1),
                        "p95_ms": round(M.percentile(lat, 95), 1)})
    return {"metrics": {"model_calls": total, "cache_hit_rate": round(cache_rate, 4),
                        "total_would_cost_usd": round(qs.aggregate(s=Sum("cost_usd"))["s"] or 0, 5)},
            "tables": [table(f"Model latency & cost (last {p['days']} days)", rows), table("BM25 retrieval throughput", tp_rows)],
            "charts": [chart("bar", "Model latency p50/p95 (ms)", rows, "model", ["p50_ms", "p95_ms"]),
                       chart("line", "Throughput vs concurrency", tp_rows, "concurrency", ["throughput_rps", "p95_ms"])]}
