"""Memory benchmark in an isolated scratch tenant: recall, temporal accuracy, stale memories and conflict
resolution across five strategies (full history, summary, vector, structured, MeMo-inspired)."""
from __future__ import annotations

import uuid
from datetime import timedelta

from django.utils import timezone

from core.context import current_tenant
from core.text import sha256
from modules.evaluation.suites.common import chart, table
from modules.memory import store
from modules.memory.lifecycle import MemoryCandidate, ingest_candidates
from modules.memory.models import MemoryItem
from modules.memory.strategies import STRATEGIES, build_context
from modules.operations.models import Incident, ReleaseChange

DEFAULTS = {"limit": 12, "strategies": STRATEGIES, "with_llm_answers": False, "train_memo": True, "conflicts": 4}


def _mk(tenant, mem_type, content, subject="", predicate="", obj="", valid_from=None, valid_to=None, status="active", version=1):
    return MemoryItem(tenant=tenant, mem_type=mem_type, content=content, subject=subject, predicate=predicate, obj=obj,
                      valid_from=valid_from, valid_to=valid_to, status=status, version=version,
                      content_hash=sha256(f"{mem_type}|{content.lower()}"), importance=0.5)


def run(params: dict, progress, tenant: str, models: dict) -> dict:
    p = {**DEFAULTS, **params}
    scratch = f"bench-memory-{uuid.uuid4().hex[:6]}"
    token = current_tenant.set(scratch)
    try:
        return _run(p, progress, tenant, scratch, models)
    finally:
        from modules.knowledge.vectorstore import get_vector_store

        MemoryItem.objects.filter(tenant=scratch).delete()
        get_vector_store().delete("memories", filters={"tenant": scratch})
        current_tenant.reset(token)


def _run(p, progress, tenant, scratch, models) -> dict:
    limit = int(p["limit"])
    items, queries = [], []
    # temporal facts: component implementation replaced in a release
    for ch in ReleaseChange.objects.filter(tenant=tenant, change_type="replacement").select_related("release", "component")[:limit]:
        when = ch.release.released_at
        subj = ch.component.key
        old = _mk(scratch, "temporal", f"{subj} uses implementation {ch.previous_implementation}.", subj, "implementation",
                  ch.previous_implementation, when - timedelta(days=200), when, "superseded")
        new = _mk(scratch, "temporal", f"{subj} uses implementation {ch.new_implementation} since release {ch.release.version}.",
                  subj, "implementation", ch.new_implementation, when, None, "active", 2)
        items += [old, new]
        queries.append({"kind": "temporal_past", "q": f"Which implementation did {subj} use?", "as_of": when - timedelta(days=3),
                        "answer": ch.previous_implementation, "stale": None})
        queries.append({"kind": "temporal_current", "q": f"Which implementation does {subj} use now?", "as_of": None,
                        "answer": ch.new_implementation, "stale": ch.previous_implementation})
    # episodic memories from resolved incidents
    for inc in Incident.objects.filter(tenant=tenant, status="resolved", source="synthetic").exclude(root_cause="")[:limit]:
        items.append(_mk(scratch, "episodic", f"{inc.key} on {inc.service.key}: {inc.title}. Root cause: {inc.root_cause}. "
                                              f"Fix: {inc.resolution}.", inc.key, "root_cause", inc.root_cause[:300], inc.opened_at))
        queries.append({"kind": "recall", "q": f"What caused {inc.key} and how was it fixed?", "as_of": None,
                        "answer": inc.root_cause[:40], "stale": None})
    if not items:
        return {"metrics": {}, "notes": ["No source data. Generate at least one synthetic batch first."]}
    MemoryItem.objects.bulk_create(items)
    saved = list(MemoryItem.objects.filter(tenant=scratch))
    store.index(saved, model=models.get("embedding"))
    for m in saved:  # link supersession chains
        if m.status == "superseded":
            newer = next((x for x in saved if x.subject == m.subject and x.status == "active" and x.predicate == m.predicate), None)
            if newer:
                newer.supersedes = m
                newer.save(update_fields=["supersedes"])
    progress(0.15, f"seeded {len(saved)} memories")

    # conflict resolution: ingest contradicting facts through the real lifecycle (decision model detects conflicts)
    conflict_results = []
    actives = [m for m in saved if m.mem_type == "temporal" and m.status == "active"][: int(p["conflicts"])]
    for m in actives:
        new_obj = m.obj.split("-v")[0] + "-v99"
        res = ingest_candidates([MemoryCandidate(type="temporal", content=f"{m.subject} uses implementation {new_obj} since a hotfix.",
                                                 subject=m.subject, predicate="implementation", object=new_obj, importance=0.6)],
                                tenant=scratch, provenance={"benchmark": "conflict"}, models=models)
        m.refresh_from_db()
        conflict_results.append({"subject": m.subject, "outcome": res[0]["action"] if res else "none",
                                 "old_superseded": m.status == "superseded"})
        queries.append({"kind": "conflict", "q": f"Which implementation does {m.subject} use now?", "as_of": None,
                        "answer": new_obj, "stale": m.obj})
    progress(0.3, "conflicts ingested")

    memo_info = {}
    if "memo" in p["strategies"] and p["train_memo"]:
        from modules.memory.memo.trainer import train

        memo_info = train(scratch, models, items=list(MemoryItem.objects.filter(tenant=scratch, status="active")))
    progress(0.45, "memo trained")

    rows, per_kind = [], []
    for si, strategy in enumerate(p["strategies"]):
        hits = {"recall": [], "temporal_past": [], "temporal_current": [], "conflict": []}
        stale_hits, answer_ok = [], []
        for q in queries:
            try:
                ctx = build_context(strategy, q["q"], scratch, q["as_of"], models)
            except Exception as exc:
                ctx = f"(error {exc})"
            found = q["answer"].lower() in ctx.lower()
            hits[q["kind"]].append(int(found))
            if q["stale"]:
                stale_only = q["stale"].lower() in ctx.lower() and (not found or ctx.lower().find(q["stale"].lower()) < ctx.lower().find(q["answer"].lower()))
                stale_hits.append(int(stale_only))
            if p["with_llm_answers"]:
                from modules.gateway.gateway import get_gateway
                from modules.gateway.prompts import get_prompt

                pr = get_prompt("answer_with_context")
                ans = get_gateway().generate(role="fast", model=models.get("fast"), prompt_ref=pr, purpose="bench.memory.answer",
                                             prompt=pr.render(question=q["q"], as_of=str(q["as_of"] or timezone.now().date()),
                                                              context=ctx[:30000])).text
                answer_ok.append(int(q["answer"].lower()[:25] in ans.lower()))
        progress(0.45 + 0.5 * (si + 1) / len(p["strategies"]), strategy)
        avg = lambda xs: round(sum(xs) / len(xs), 4) if xs else None  # noqa: E731
        row = {"strategy": strategy, "recall": avg(hits["recall"]), "temporal_accuracy": avg(hits["temporal_past"]),
               "current_fact_accuracy": avg(hits["temporal_current"]), "conflict_resolution": avg(hits["conflict"]),
               "stale_rate": avg(stale_hits)}
        if p["with_llm_answers"]:
            row["llm_answer_accuracy"] = avg(answer_ok)
        rows.append(row)
    lifecycle_ok = sum(r["old_superseded"] for r in conflict_results) / max(1, len(conflict_results))
    return {
        "metrics": {"memories": len(saved), "queries": len(queries), "conflict_detection_rate": round(lifecycle_ok, 4), "memo": memo_info},
        "tables": [table("Strategy comparison (context contains correct answer)", rows), table("Conflict ingestion outcomes", conflict_results)],
        "charts": [chart("bar", "Memory strategies", rows, "strategy",
                         ["recall", "temporal_accuracy", "current_fact_accuracy", "conflict_resolution", "stale_rate"])],
        "notes": ["temporal_accuracy = answer valid at a past date is in the context; stale_rate = superseded value appears "
                  "without (or before) the current value. Run with with_llm_answers=true to also grade final answers."],
    }
