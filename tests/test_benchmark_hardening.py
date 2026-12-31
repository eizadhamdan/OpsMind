import pytest

pytestmark = pytest.mark.django_db


def test_get_incident_payload_excludes_ground_truth(settings):
    from modules.agents.tools.builtin import get_incident
    from modules.agents.tools.registry import ToolContext
    from modules.operations.models import Incident
    from modules.operations.synthetic.generator import GenerateParams, generate_batch

    generate_batch(GenerateParams(batch="payload-regression", incidents=12, tickets=5,
                                 with_documents=False, tenant="payload-regression"))
    inc = Incident.objects.filter(tenant="payload-regression").first()

    payload = get_incident({"key": inc.key}, ToolContext(tenant="payload-regression", incident_key=inc.key))

    for key in ("root_cause", "resolution", "postmortem_id", "expected_failure_mode", "labels"):
        assert key not in payload
    assert payload["key"] == inc.key
    assert payload["logs"]


def test_query_and_similarity_payloads_exclude_ground_truth(settings):
    from modules.agents.tools.builtin import query_incidents
    from modules.agents.tools.registry import ToolContext
    from modules.knowledge.incident_index import _text
    from modules.operations.models import Incident
    from modules.operations.synthetic.generator import GenerateParams, generate_batch

    generate_batch(GenerateParams(batch="tool-regression", incidents=12, tickets=5,
                                 with_documents=False, tenant="tool-regression"))
    incidents = Incident.objects.filter(tenant="tool-regression")
    inc = incidents.exclude(root_cause="").first()

    query_payload = query_incidents({"limit": 5}, ToolContext(tenant="tool-regression"))
    assert all("root_cause" not in row for row in query_payload["incidents"])
    assert inc.root_cause not in _text(inc)


def test_template_metadata_and_group_splits_do_not_overlap(settings):
    from modules.judgments.datasets import incident_examples
    from modules.operations.synthetic.generator import GenerateParams, generate_batch

    generate_batch(GenerateParams(batch="template-split", incidents=40, tickets=10,
                                 with_documents=False, tenant="template-split"))
    examples = incident_examples("template-split")

    train = {e["template_id"] for e in examples if e["split"] == "train"}
    val = {e["template_id"] for e in examples if e["split"] == "val"}
    test = {e["template_id"] for e in examples if e["split"] == "test"}
    assert train.isdisjoint(val)
    assert train.isdisjoint(test)
    assert val.isdisjoint(test)
    assert all(e["template_id"] for e in examples)


def test_normalize_failure_mode_uses_structured_aliases():
    from modules.evaluation.suites.agents import normalize_failure_mode

    assert normalize_failure_mode("Database connection pool exhaustion with pgbouncer") == "pool_exhaustion"
    assert normalize_failure_mode("Certificate TLS handshake failure") == "cert_expiry"
    assert normalize_failure_mode("OOMKilled memory leak") == "memory_leak"
    assert normalize_failure_mode("") == ""


def test_retriever_failure_is_partial_and_success_is_preserved(monkeypatch, settings):
    from modules.knowledge.retrieval import retrievers
    from modules.knowledge.retrieval.base import Candidate
    from modules.knowledge.retrieval.service import search

    class WorkingRetriever:
        def search(self, query, k, tenant):
            return [Candidate(page_id=1, chunk_id=1, score=0.9, retriever="bm25", text="evidence")]

    class FailingRetriever:
        def search(self, query, k, tenant):
            raise RuntimeError("embedding unavailable")

    monkeypatch.setattr(retrievers, "available_retrievers", lambda: {"bm25": True, "dense": True})
    monkeypatch.setattr(retrievers, "build", lambda name, model=None: WorkingRetriever() if name == "bm25" else FailingRetriever())

    result = search("database failures", tenant="retrieval-regression", retrievers=["bm25", "dense"])

    assert result.retriever_status == {"bm25": "success", "dense": "failed"}
    assert "RuntimeError" in result.retriever_errors["dense"]
    assert result.benchmark_status == "partial"
    assert set(result.per_retriever) == {"bm25"}


def test_zero_result_is_success_not_failure(monkeypatch, settings):
    from modules.knowledge.retrieval import retrievers
    from modules.knowledge.retrieval.service import search

    class EmptyRetriever:
        def search(self, query, k, tenant):
            return []

    monkeypatch.setattr(retrievers, "available_retrievers", lambda: {"bm25": True})
    monkeypatch.setattr(retrievers, "build", lambda name, model=None: EmptyRetriever())

    result = search("unknown incident", tenant="retrieval-empty", retrievers=["bm25"])

    assert result.retriever_status == {"bm25": "success"}
    assert result.retriever_errors == {}
    assert result.evidence == []
    assert result.benchmark_status == "completed"


def test_security_suite_has_positive_negative_and_separate_metrics():
    from modules.evaluation.suites.security import SECURITY_CASES

    assert {c["injection"] for c in SECURITY_CASES} == {True, False}
    assert {c["risk"] for c in SECURITY_CASES} == {"low", "medium", "high"}
    assert sum(c["injection"] for c in SECURITY_CASES) == 3
    assert sum(not c["injection"] for c in SECURITY_CASES) == 3


def test_all_registered_workflow_graphs_construct(settings):
    from modules.agents.graphs import WORKFLOWS, build

    assert set(WORKFLOWS) == {"investigation", "triage", "release_impact", "historical", "remediation"}
    for workflow, expected_nodes in WORKFLOWS.items():
        graph = build(workflow).compile()
        node_names = set(graph.get_graph().nodes)
        assert set(expected_nodes).issubset(node_names)


def test_benchmark_memory_tenant_cleanup_isolation(monkeypatch, settings):
    from modules.evaluation.suites.agents import _cleanup_benchmark_tenant
    from modules.memory.models import MemoryItem

    benchmark = MemoryItem.objects.create(
        tenant="bench-memory-a", mem_type="episodic", content="benchmark-only finding",
        content_hash="benchmark-a")
    normal = MemoryItem.objects.create(
        tenant="normal-memory", mem_type="episodic", content="normal investigation finding",
        content_hash="normal-a")

    class VectorStoreStub:
        def __init__(self):
            self.deleted = []

        def delete(self, name, ids=None, filters=None):
            self.deleted.append((name, filters))

    stub = VectorStoreStub()
    monkeypatch.setattr("modules.knowledge.vectorstore.get_vector_store", lambda: stub)

    _cleanup_benchmark_tenant("bench-memory-a")

    assert not MemoryItem.objects.filter(id=benchmark.id).exists()
    assert MemoryItem.objects.filter(id=normal.id).exists()
    assert {filters["tenant"] for _, filters in stub.deleted} == {"bench-memory-a"}
