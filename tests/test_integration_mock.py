"""End-to-end over Django with the mock model provider (needs a database: SQLite is fine).
Run: OPSMIND_MOCK_LLM=true DATABASE_URL=sqlite:///test.sqlite3 uv run pytest tests/test_integration_mock.py"""
import pytest

pytestmark = pytest.mark.django_db


def test_generate_batch_is_append_only(settings):
    from modules.operations.models import Incident
    from modules.operations.synthetic.generator import GenerateParams, generate_batch

    r1 = generate_batch(GenerateParams(batch="t1", incidents=5, tickets=5, with_documents=False))
    r2 = generate_batch(GenerateParams(batch="t2", incidents=5, tickets=5, with_documents=False))
    assert r1["counts"]["incidents"] == 5 and r2["counts"]["incidents"] == 5
    keys = sorted(Incident.objects.values_list("key", flat=True))
    assert len(keys) == 10 and len(set(keys)) == 10
    with pytest.raises(ValueError):
        generate_batch(GenerateParams(batch="t1", incidents=1, tickets=1, with_documents=False))


def test_idempotent_action_execution():
    from modules.workflows.actions import execute
    from modules.workflows.models import InternalIssue

    a = execute("create_issue", {"title": "x", "team": "sre"}, run_id="r1", tenant="default")
    b = execute("create_issue", {"title": "x", "team": "sre"}, run_id="r1", tenant="default")
    assert a["status"] == "succeeded" and b["idempotent_replay"]
    assert InternalIssue.objects.filter(run_id="r1").count() == 1


def test_retry_with_transient_failures():
    from modules.workflows.actions import execute

    r = execute("run_runbook", {"runbook": "restart-service", "_inject_failures": 2}, run_id="r2", tenant="default")
    assert r["status"] == "succeeded" and r["attempts"] == 3


def test_classifier_backend_trains_and_predicts():
    from modules.judgments.backends.classifier import ClassifierBackend
    from modules.judgments.datasets import train_classifiers
    from modules.judgments.questions import ticket_questions
    from modules.operations.synthetic.generator import GenerateParams, generate_batch

    generate_batch(GenerateParams(batch="cls", incidents=30, tickets=80, with_documents=False))
    train_classifiers("default")
    res = ClassifierBackend("ticket").judge("We were charged twice, please refund", ticket_questions())
    q = res.judgments["queue"]
    assert abs(sum(q.probabilities.values()) - 1) < 1e-6


def test_benchmark_incident_payload_does_not_leak_solution():
    from modules.agents.tools.builtin import get_incident
    from modules.agents.tools.registry import ToolContext
    from modules.operations.synthetic.generator import GenerateParams, generate_batch
    from modules.operations.models import Incident

    generate_batch(GenerateParams(batch="leak-test", incidents=12, tickets=12, with_documents=False, tenant="leak-test"))
    inc = Incident.objects.filter(tenant="leak-test", source="synthetic").first()
    payload = get_incident({"key": inc.key}, ToolContext(tenant="leak-test"))
    assert "root_cause" not in payload
    assert "resolution" not in payload
    assert "postmortem_id" not in payload
    assert "failure_mode" not in payload


def test_synthetic_titles_describe_symptoms_not_failure_modes():
    from modules.operations.synthetic.generator import GenerateParams, generate_batch
    from modules.operations.synthetic.catalog import FAILURE_MODES
    from modules.operations.models import Incident

    generate_batch(GenerateParams(batch="title-test", incidents=20, tickets=10, with_documents=False, tenant="title-test"))
    incident = Incident.objects.filter(tenant="title-test").first()
    failure_title_words = set()
    for mode in FAILURE_MODES.values():
        failure_title_words.update(w.lower() for w in mode["title"].split())
    title_words = set(incident.title.lower().split())
    assert not title_words.intersection(failure_title_words)
