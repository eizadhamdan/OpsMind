"""Trains the parametric memory from the current active memories using Gemini-generated paraphrases."""
from __future__ import annotations

import numpy as np
from pydantic import BaseModel

from core.config import DATA_DIR
from modules.memory.config import mcfg
from modules.memory.memo.model import ParametricMemory
from modules.memory.models import MemoryItem


class ParaItem(BaseModel):
    id: str
    questions: list[str]


class ParaOut(BaseModel):
    items: list[ParaItem]


def model_path(tenant: str):
    return DATA_DIR / "models" / f"memo_{tenant}.npz"


def generate_paraphrases(items: list[MemoryItem], n: int, model: str | None = None, batch: int = 15) -> dict[str, list[str]]:
    from modules.gateway.gateway import get_gateway
    from modules.gateway.prompts import get_prompt

    p = get_prompt("memo_paraphrase")
    out: dict[str, list[str]] = {}
    for i in range(0, len(items), batch):
        part = items[i:i + batch]
        text = "\n".join(f"[{m.id}] {m.content}" for m in part)
        try:
            res, _ = get_gateway().generate_json(ParaOut, role="fast", model=model, prompt=p.render(n=n, memories=text),
                                                 prompt_ref=p, purpose="memo.paraphrase", temperature=0.8)
            for it in res.items:
                out[it.id] = it.questions[:n]
        except Exception:
            continue
    for m in items:  # always include the memory text itself and its subject as weak queries
        out.setdefault(str(m.id), [])
        out[str(m.id)] += [m.content] + ([f"{m.subject} {m.predicate}"] if m.subject else [])
    return out


def train(tenant: str, models: dict | None = None, items: list[MemoryItem] | None = None) -> dict:
    from modules.gateway.gateway import get_gateway

    models = models or {}
    cfg = mcfg()["memo"]
    items = items or list(MemoryItem.objects.filter(tenant=tenant, status="active"))
    if len(items) < 2:
        return {"trained": False, "reason": "need at least 2 active memories"}
    paras = generate_paraphrases(items, cfg["paraphrases_per_memory"], models.get("fast"))
    gw = get_gateway()
    mem_vecs = np.array(gw.embed([m.content for m in items], model=models.get("embedding"), purpose="memo.embed_memories"))
    ids = [str(m.id) for m in items]
    queries, labels = [], []
    for j, mid in enumerate(ids):
        for q in paras.get(mid, []):
            queries.append(q)
            labels.append(j)
    Q = np.array(gw.embed(queries, task="query", model=models.get("embedding"), purpose="memo.embed_queries"))
    pm = ParametricMemory.init(mem_vecs, ids, cfg["temperature"]).fit(Q, np.array(labels), epochs=cfg["epochs"],
                                                                        lr=cfg["learning_rate"], l2=cfg["l2"])
    pm.save(model_path(tenant))
    acc = float((pm.predict_proba(Q).argmax(axis=1) == np.array(labels)).mean())
    return {"trained": True, "memories": len(ids), "training_queries": len(queries), "train_accuracy": round(acc, 4),
            "final_loss": round(pm.history[-1], 4)}


def memo_recall(query: str, tenant: str, k: int = 5, model: str | None = None) -> list[dict]:
    from modules.gateway.gateway import get_gateway

    path = model_path(tenant)
    if not path.exists():
        return []
    pm = ParametricMemory.load(path)
    q = np.array(get_gateway().embed([query], task="query", model=model, purpose="memo.recall"))
    top = pm.top_k(q, k)
    items = {str(m.id): m for m in MemoryItem.objects.filter(id__in=[i for i, _ in top])}
    return [{"id": i, "p": round(p, 4), "content": items[i].content, "type": items[i].mem_type, "status": items[i].status}
            for i, p in top if i in items]
