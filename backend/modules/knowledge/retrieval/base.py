from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class Candidate:
    page_id: int
    score: float
    retriever: str
    chunk_id: int | None = None
    text: str = ""


@dataclass
class PageHit:
    page_id: int
    score: float
    contributions: dict[str, dict] = field(default_factory=dict)  # retriever -> {rank, score}
    chunk_id: int | None = None
    text: str = ""


class Retriever(Protocol):
    name: str

    def search(self, query: str, k: int, tenant: str) -> list[Candidate]: ...


def dedupe_pages(cands: list[Candidate]) -> list[Candidate]:
    """Keep the best candidate per page (rank order preserved)."""
    seen, out = set(), []
    for c in sorted(cands, key=lambda c: -c.score):
        if c.page_id in seen:
            continue
        seen.add(c.page_id)
        out.append(c)
    return out


def rrf_fuse(ranked: dict[str, list[Candidate]], k: int = 60, weights: dict[str, float] | None = None) -> list[PageHit]:
    """Reciprocal Rank Fusion at page level. Pure function (unit-tested)."""
    weights = weights or {}
    hits: dict[int, PageHit] = {}
    for name, cands in ranked.items():
        w = weights.get(name, 1.0)
        for rank, c in enumerate(dedupe_pages(cands), start=1):
            hit = hits.setdefault(c.page_id, PageHit(page_id=c.page_id, score=0.0))
            hit.score += w / (k + rank)
            hit.contributions[name] = {"rank": rank, "score": round(c.score, 4)}
            if c.chunk_id is not None and (hit.chunk_id is None or not hit.text):
                hit.chunk_id, hit.text = c.chunk_id, c.text
    return sorted(hits.values(), key=lambda h: -h.score)
