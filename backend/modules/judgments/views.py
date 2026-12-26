from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from core.dispatch import dispatch
from core.models import Job
from modules.gateway.catalog import effective_models
from modules.judgments import service
from modules.judgments.models import JudgmentRecord
from modules.judgments.questions import QuestionSpec, incident_questions, question_sets_catalog, ticket_questions


class RecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = JudgmentRecord
        fields = "__all__"


class QuestionSetsView(APIView):
    def get(self, request):
        return Response({"sets": question_sets_catalog(), "backends": service.BACKENDS,
                         "min_confidence": service.min_confidence()})


class EvaluateView(APIView):
    """Judgment Lab: run the same questions on several backends side by side."""

    def post(self, request):
        from modules.judgments.datasets import components

        d = request.data
        text = str(d.get("input", "")).strip()
        if not text:
            return Response({"detail": "input is required"}, status=400)
        qset = d.get("question_set", "incident")
        if d.get("questions"):
            questions = [QuestionSpec(q["name"], q["type"], q["instructions"], q.get("criteria") or {}) for q in d["questions"]]
            qset = "custom"
        elif qset == "ticket":
            questions = ticket_questions()
        else:
            questions = incident_questions(components(request.tenant))
        models = effective_models(request.user, d.get("models"))
        out = {}
        for backend in d.get("backends", ["decision"]):
            try:
                out[backend] = service.evaluate(qset, text, questions, backend=backend, models=models,
                                                subject=d.get("subject", "lab")).to_dict()
            except Exception as exc:
                out[backend] = {"error": str(exc)}
        return Response({"questions": [q.to_dict() for q in questions], "results": out,
                         "min_confidence": service.min_confidence()})


class RecordsView(APIView):
    def get(self, request):
        qs = JudgmentRecord.objects.filter(tenant=request.tenant)
        for f in ("run_id", "subject", "backend", "question_set"):
            if v := request.query_params.get(f):
                qs = qs.filter(**{f: v})
        return Response(RecordSerializer(qs[:500], many=True).data)


class TrainClassifiersView(APIView):
    def post(self, request):
        job = Job.objects.create(tenant=request.tenant, kind="train_classifiers", params={"tenant": request.tenant})
        dispatch("modules.judgments.tasks.train_classifiers_task", str(job.id))
        return Response({"job_id": str(job.id)}, status=202)
