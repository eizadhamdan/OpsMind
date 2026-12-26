from modules.knowledge.retrieval.base import Candidate, rrf_fuse


def test_rrf_rewards_agreement():
    ranked = {
        "bm25": [Candidate(1, 9.0, "bm25", 10, "a"), Candidate(2, 5.0, "bm25", 11, "b")],
        "dense": [Candidate(2, 0.9, "dense", 11, "b"), Candidate(3, 0.8, "dense", 12, "c")],
        "visual": [Candidate(2, 0.7, "visual")],
    }
    hits = rrf_fuse(ranked)
    assert hits[0].page_id == 2
    assert set(hits[0].contributions) == {"bm25", "dense", "visual"}
    assert hits[0].chunk_id == 11


def test_dedupes_pages_within_retriever():
    ranked = {"bm25": [Candidate(1, 3.0, "bm25", 1), Candidate(1, 2.0, "bm25", 2), Candidate(5, 1.0, "bm25", 3)]}
    hits = rrf_fuse(ranked)
    assert [h.page_id for h in hits] == [1, 5]
