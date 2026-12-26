from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from core.dispatch import dispatch
from modules.evaluation.models import BenchmarkRun
from modules.evaluation.registry import SUITES


class BenchmarkSerializer(serializers.ModelSerializer):
    class Meta:
        model = BenchmarkRun
        fields = "__all__"


class SuitesView(APIView):
    def get(self, request):
        return Response([{"key": k, "description": d, "defaults": getattr(m, "DEFAULTS", {})} for k, (m, d) in SUITES.items()])


class BenchmarkRunsView(APIView):
    def get(self, request):
        qs = BenchmarkRun.objects.filter(tenant=request.tenant)
        if s := request.query_params.get("suite"):
            qs = qs.filter(suite=s)
        return Response(BenchmarkSerializer(qs[:100], many=True).data)

    def post(self, request):
        suite = request.data.get("suite")
        if suite not in SUITES:
            return Response({"detail": "unknown suite"}, status=400)
        br = BenchmarkRun.objects.create(tenant=request.tenant, suite=suite, params=request.data.get("params") or {})
        dispatch("modules.evaluation.tasks.run_benchmark_task", str(br.id))
        return Response(BenchmarkSerializer(br).data, status=201)


class BenchmarkDetailView(APIView):
    def get(self, request, run_id: str):
        return Response(BenchmarkSerializer(BenchmarkRun.objects.get(id=run_id, tenant=request.tenant)).data)
