"""Reranking strategies: none | decision (Gemini Decision noul per candidate) | llm (listwise Gemini)."""
from __future__ import annotations

from pydantic import BaseModel

from core.text import truncate
from modules.knowledge.retrieval.base import PageHit

RERANKERS = ["none", "decision", "llm"]


class ListwiseOrder(BaseModel):
    order: list[str]


def _page_texts(hits: list[PageHit]) -> dict[int, str]:
    from modules.knowledge.models import Page

    pages = {p.id: p for p in Page.objects.filter(id__in=[h.page_id for h in hits])}
    return {h.page_id: (h.text or (pages[h.page_id].full_text if h.page_id in pages else "")) for h in hits}


def rerank(query: str, hits: list[PageHit], strategy: str, models: dict | None = None, top_n: int = 15) -> list[PageHit]:
    if strategy == "none" or not hits:
        return hits
    head, tail = hits[:top_n], hits[top_n:]
    texts = _page_texts(head)
    models = models or {}
    if strategy == "decision":
        from modules.gateway.gateway import get_gateway

        questions = {f"c{i}": {"type": "noul", "instructions":
                               f"Does this passage contain information that answers the query?\nPassage:\n{truncate(texts[h.page_id], 1800)}"}
                     for i, h in enumerate(head)}
        res = get_gateway().decide(f"Query: {query}", questions, model=models.get("decision"), purpose="retrieval.rerank")
        for i, h in enumerate(head):
            a = res.answers.get(f"c{i}")
            p = a.noul if a and a.noul is not None else 0.0
            h.contributions["rerank_decision"] = {"p_relevant": round(p, 4)}
            h.score = p + h.score * 1e-3  # tie-break by fusion score
        return sorted(head, key=lambda h: -h.score) + tail
    if strategy == "llm":
        from modules.gateway.gateway import get_gateway
        from modules.gateway.prompts import get_prompt

        p = get_prompt("rerank_listwise")
        cands = "\n\n".join(f"[{h.page_id}] {truncate(texts[h.page_id], 700)}" for h in head)
        try:
            order, _ = get_gateway().generate_json(ListwiseOrder, role="fast", model=models.get("fast"),
                                                   prompt=p.render(query=query, candidates=cands), prompt_ref=p,
                                                   purpose="retrieval.rerank_llm", temperature=0.0)
            rank = {int(x): i for i, x in enumerate(order.order) if str(x).isdigit()}
        except Exception:
            return hits
        for h in head:
            h.contributions["rerank_llm"] = {"rank": rank.get(h.page_id, len(head)) + 1}
        return sorted(head, key=lambda h: rank.get(h.page_id, 10_000)) + tail
    raise ValueError(f"unknown reranker {strategy}")
