"""JudgmentService: runs a question set on a chosen backend, applies selective prediction, persists records."""
from __future__ import annotations

from core.context import current_run_id, current_step_id, current_tenant
from core.yaml_config import load_yaml
from modules.judgments.backends.base import BackendResult
from modules.judgments.backends.classifier import ClassifierBackend
from modules.judgments.backends.decision import DecisionBackend
from modules.judgments.backends.ensemble import EnsembleBackend
from modules.judgments.backends.llm import LLMBackend
from modules.judgments.backends.open_weight import OpenWeightBackend
from modules.judgments.models import JudgmentRecord
from modules.judgments.questions import QuestionSpec

BACKENDS = ["decision", "llm", "open_weight", "classifier", "ensemble"]


def min_confidence() -> float:
    return float(load_yaml("policies.yaml")["incident_routing"]["min_judgment_confidence"])


def run_backend(backend: str, question_set: str, input_text: str, questions: list[QuestionSpec], models: dict) -> BackendResult:
    if backend == "decision":
        return DecisionBackend().judge(input_text, questions, models.get("decision"))
    if backend == "llm":
        return LLMBackend().judge(input_text, questions, models.get("fast"))
    if backend == "open_weight":
        return OpenWeightBackend().judge(input_text, questions, models.get("open_weight"))
    if backend == "classifier":
        return ClassifierBackend(question_set).judge(input_text, questions)
    if backend == "ensemble":
        return EnsembleBackend().judge(input_text, questions, models=models)
    raise ValueError(f"unknown backend {backend}")


def evaluate(question_set: str, input_text: str, questions: list[QuestionSpec], *, backend: str = "decision",
             models: dict | None = None, subject: str = "", persist: bool = True) -> BackendResult:
    result = run_backend(backend, question_set, input_text, questions, models or {})
    if persist:
        threshold = min_confidence()
        by_name = {q.name: q for q in questions}
        JudgmentRecord.objects.bulk_create([
            JudgmentRecord(tenant=current_tenant.get(), run_id=current_run_id.get(), step_id=current_step_id.get(),
                           subject=subject, question_set=question_set, question=name, qtype=j.type,
                           instructions=by_name[name].instructions[:2000] if name in by_name else "",
                           backend=backend, model=result.model, value=j.value, probabilities=j.probabilities,
                           confidence=j.confidence, abstained=j.confidence < threshold,
                           latency_ms=result.latency_ms)
            for name, j in result.judgments.items()])
    return result
