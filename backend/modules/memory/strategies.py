"""Five memory strategies compared by the memory benchmark (same question, same model, different memory)."""
from __future__ import annotations

from datetime import datetime

from modules.memory.models import MemoryItem

STRATEGIES = ["full_history", "summarized", "vector", "structured", "memo"]


def build_context(strategy: str, question: str, tenant: str, as_of: datetime | None, models: dict, k: int = 6) -> str:
    items = MemoryItem.objects.filter(tenant=tenant).exclude(status__in=["deleted", "expired"]).order_by("created_at")
    if strategy == "full_history":
        return "\n".join(f"- ({m.created_at.date()}) {m.content}" for m in items)[:60000]
    if strategy == "summarized":
        from django.core.cache import cache

        from modules.gateway.gateway import get_gateway
        from modules.gateway.prompts import get_prompt

        key = f"memsum:{tenant}:{items.count()}"
        if (hit := cache.get(key)) is None:
            p = get_prompt("summarize_history")
            hit = get_gateway().generate(role="fast", model=models.get("fast"), prompt_ref=p, purpose="bench.memory.summary",
                                         prompt=p.render(notes="\n".join(f"- ({m.created_at.date()}) {m.content}" for m in items)[:60000])).text
            cache.set(key, hit, 3600)
        return hit
    if strategy == "vector":  # plain similarity over all memories, no lifecycle / temporal logic
        from modules.gateway.gateway import get_gateway
        from modules.knowledge.vectorstore import get_vector_store

        vec = get_gateway().embed([question], task="query", model=models.get("embedding"), purpose="bench.memory.vector")[0]
        hits = get_vector_store().search("memories", vec, k, {"tenant": tenant})
        found = {str(m.id): m for m in MemoryItem.objects.filter(id__in=[h[0] for h in hits])}
        return "\n".join(f"- {found[h[0]].content}" for h in hits if h[0] in found)
    if strategy == "structured":
        from modules.memory.retrieval import recall

        mems = recall(question, tenant=tenant, k=k, as_of=as_of, model=models.get("embedding"), touch=False)
        return "\n".join(f"- [{m.type} v{m.version} valid {m.valid_from} → {m.valid_to or 'now'}] {m.content}" for m in mems)
    if strategy == "memo":
        from modules.memory.memo.trainer import memo_recall

        return "\n".join(f"- {m['content']} (p={m['p']})" for m in memo_recall(question, tenant, k, models.get("embedding")))
    raise ValueError(strategy)
