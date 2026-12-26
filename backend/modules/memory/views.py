from django.utils.dateparse import parse_datetime
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from core.dispatch import dispatch
from core.models import Job
from modules.gateway.catalog import effective_models
from modules.memory import lifecycle
from modules.memory.models import MemoryEvent, MemoryItem


class MemorySerializer(serializers.ModelSerializer):
    supersedes = serializers.CharField(source="supersedes_id", default=None)

    class Meta:
        model = MemoryItem
        fields = ["id", "mem_type", "content", "subject", "predicate", "obj", "valid_from", "valid_to", "version",
                  "supersedes", "status", "importance", "confidence", "access_count", "last_accessed_at", "expires_at",
                  "provenance", "created_at"]


class MemoryEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = MemoryEvent
        fields = ["id", "memory", "event", "details", "run_id", "created_at"]


class MemoryViewSet(viewsets.ModelViewSet):
    serializer_class = MemorySerializer
    http_method_names = ["get", "post", "delete"]

    def get_queryset(self):
        qs = MemoryItem.objects.filter(tenant=self.request.tenant)
        p = self.request.query_params
        if p.get("type"):
            qs = qs.filter(mem_type=p["type"])
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("q"):
            qs = qs.filter(content__icontains=p["q"])
        return qs

    def create(self, request):
        cand = lifecycle.MemoryCandidate.model_validate(request.data)
        res = lifecycle.ingest_candidates([cand], tenant=request.tenant, provenance={"source": "manual", "user": request.user.username},
                                          models=effective_models(request.user))
        return Response(res, status=201)

    def destroy(self, request, pk=None):
        lifecycle.delete(self.get_object(), hard=request.query_params.get("hard") == "true")
        return Response(status=204)

    @action(detail=True)
    def history(self, request, pk=None):
        m = self.get_object()
        chain, cur = [], m
        while cur:
            chain.append(cur)
            cur = cur.supersedes
        nxt = m.superseded_by.first()
        while nxt:
            chain.insert(0, nxt)
            nxt = nxt.superseded_by.first()
        return Response({"versions": MemorySerializer(chain, many=True).data,
                         "events": MemoryEventSerializer(MemoryEvent.objects.filter(memory__in=chain), many=True).data})


class RecallView(APIView):
    def post(self, request):
        from modules.memory.memo.trainer import memo_recall
        from modules.memory.retrieval import recall

        q = str(request.data.get("query", ""))
        as_of = parse_datetime(request.data["as_of"]) if request.data.get("as_of") else None
        models = effective_models(request.user)
        out = {"structured": [m.to_dict() for m in recall(q, tenant=request.tenant, k=int(request.data.get("k", 6)),
                                                          types=request.data.get("types"), as_of=as_of,
                                                          model=models["embedding"], touch=False)]}
        out["memo"] = memo_recall(q, request.tenant, 5, models["embedding"])
        return Response(out)


class EventsView(APIView):
    def get(self, request):
        return Response(MemoryEventSerializer(MemoryEvent.objects.filter(tenant=request.tenant)[:200], many=True).data)


class MaintenanceView(APIView):
    """POST {action: consolidate | expire | train_memo}"""

    def post(self, request):
        act = request.data.get("action")
        if act not in {"consolidate", "expire", "train_memo"}:
            return Response({"detail": "unknown action"}, status=400)
        job = Job.objects.create(tenant=request.tenant, kind=f"memory_{act}", params={"tenant": request.tenant})
        dispatch("modules.memory.tasks.maintenance_task", str(job.id), act)
        return Response({"job_id": str(job.id)}, status=202)


class StatsView(APIView):
    def get(self, request):
        from django.db.models import Count

        qs = MemoryItem.objects.filter(tenant=request.tenant)
        return Response({"by_type_status": list(qs.values("mem_type", "status").annotate(n=Count("id"))),
                         "total": qs.count()})
