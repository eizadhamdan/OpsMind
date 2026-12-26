"""Memory retrieval: relevance (vector) + recency (exponential decay) + importance, with temporal 'as-of' filters."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from datetime import datetime

from django.db.models import F, Q
from django.utils import timezone

from modules.knowledge.vectorstore import get_vector_store
from modules.memory.config import mcfg
from modules.memory.models import MemoryItem


@dataclass
class RecalledMemory:
    id: str
    type: str
    content: str
    score: float
    relevance: float
    recency: float
    importance: float
    status: str
    version: int
    valid_from: str | None
    valid_to: str | None
    provenance: list

    def to_dict(self):
        return asdict(self)


def score(relevance: float, age_days: float, importance: float, cfg: dict | None = None) -> tuple[float, float]:
    cfg = cfg or mcfg()["retrieval"]
    recency = math.exp(-math.log(2) * max(age_days, 0) / cfg["recency_half_life_days"])
    total = cfg["relevance_weight"] * relevance + cfg["recency_weight"] * recency + cfg["importance_weight"] * importance
    return total, recency


def recall(query: str, *, tenant: str, k: int = 6, types: list[str] | None = None, as_of: datetime | None = None,
           model: str | None = None, touch: bool = True) -> list[RecalledMemory]:
    from modules.gateway.gateway import get_gateway

    cfg = mcfg()["retrieval"]
    vec = get_gateway().embed([query], task="query", model=model, purpose="memory.recall")[0]
    filters = {"tenant": tenant}
    if types:
        filters["mem_type"] = types
    if as_of is None:
        filters["status"] = "active"
    hits = get_vector_store().search("memories", vec, cfg["candidate_pool"], filters)
    sims = {h[0]: h[1] for h in hits}
    qs = MemoryItem.objects.filter(id__in=list(sims)).exclude(status__in=["deleted", "expired"])
    if as_of is not None:  # temporal query: what was true at that time (includes superseded versions)
        qs = qs.filter(Q(valid_from__isnull=True) | Q(valid_from__lte=as_of)).filter(Q(valid_to__isnull=True) | Q(valid_to__gt=as_of))
    now = timezone.now()
    ranked = []
    for m in qs:
        age = (now - (m.last_accessed_at or m.created_at)).total_seconds() / 86400
        total, recency = score(sims[str(m.id)], age, m.importance, cfg)
        ranked.append(RecalledMemory(id=str(m.id), type=m.mem_type, content=m.content, score=round(total, 4),
                                     relevance=round(sims[str(m.id)], 4), recency=round(recency, 4), importance=m.importance,
                                     status=m.status, version=m.version,
                                     valid_from=m.valid_from.isoformat() if m.valid_from else None,
                                     valid_to=m.valid_to.isoformat() if m.valid_to else None, provenance=m.provenance))
    ranked.sort(key=lambda r: -r.score)
    top = ranked[:k]
    if touch and top:
        MemoryItem.objects.filter(id__in=[r.id for r in top]).update(access_count=F("access_count") + 1, last_accessed_at=now)
    return top
