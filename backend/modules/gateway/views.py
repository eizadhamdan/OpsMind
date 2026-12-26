from django.db.models import Avg, Count, Sum
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from modules.gateway import catalog
from modules.gateway.models import ModelCall, ModelPreference


class ModelCallSerializer(serializers.ModelSerializer):
    class Meta:
        model = ModelCall
        fields = "__all__"


class CatalogView(APIView):
    def get(self, request):
        effective = catalog.effective_models(request.user)
        roles = {}
        for role, spec in catalog.roles().items():
            roles[role] = {**spec, "effective": effective[role], "options": catalog.models_of_kind(spec["kind"])}
        from modules.gateway.gateway import get_gateway

        return Response({"roles": roles, "circuit_breakers": get_gateway().breaker.state()})


class PreferencesView(APIView):
    def put(self, request):
        valid_roles = catalog.roles()
        for role, model_id in request.data.items():
            if role not in valid_roles:
                continue
            ids = {m["id"] for m in catalog.models_of_kind(valid_roles[role]["kind"])}
            if model_id not in ids:
                return Response({"detail": f"{model_id} is not a valid {role} model"}, status=400)
            ModelPreference.objects.update_or_create(user=request.user, role=role, defaults={"model_id": model_id})
        return Response(catalog.effective_models(request.user))


class RefreshAvailabilityView(APIView):
    def post(self, request):
        from modules.gateway.gateway import get_gateway

        try:
            available = set(get_gateway().list_available_models())
        except Exception as exc:
            return Response({"detail": str(exc)}, status=502)
        result = {}
        for kind in ("generative", "decision", "embedding"):
            for m in catalog.models_of_kind(kind):
                result[m["id"]] = m["id"] in available
        return Response({"availability": result, "total_visible": len(available)})


class UsageView(APIView):
    def get(self, request):
        qs = ModelCall.objects.filter(tenant=request.tenant)
        run_id = request.query_params.get("run_id")
        if run_id:
            qs = qs.filter(run_id=run_id)
        by_model = list(qs.values("model_used", "kind").annotate(
            calls=Count("id"), input_tokens=Sum("input_tokens"), output_tokens=Sum("output_tokens"),
            avg_latency_ms=Avg("latency_ms"), cost_usd=Sum("cost_usd")).order_by("-calls"))
        for row in by_model:
            lats = sorted(qs.filter(model_used=row["model_used"], kind=row["kind"], cache_hit=False)
                          .values_list("latency_ms", flat=True)[:2000])
            row["p50_ms"] = lats[len(lats) // 2] if lats else 0
            row["p95_ms"] = lats[int(len(lats) * 0.95) - 1] if len(lats) >= 2 else (lats[0] if lats else 0)
            row["errors"] = qs.filter(model_used=row["model_used"], kind=row["kind"], status="error").count()
            row["cache_hits"] = qs.filter(model_used=row["model_used"], kind=row["kind"], cache_hit=True).count()
        return Response({"by_model": by_model, "total_calls": qs.count(),
                         "total_cost_usd": qs.aggregate(s=Sum("cost_usd"))["s"] or 0})


class CallsView(APIView):
    def get(self, request):
        qs = ModelCall.objects.filter(tenant=request.tenant)
        if run_id := request.query_params.get("run_id"):
            qs = qs.filter(run_id=run_id)
        return Response(ModelCallSerializer(qs[:300], many=True).data)


class PromptsView(APIView):
    def get(self, request):
        from modules.gateway.prompts import all_prompts

        return Response([{"name": p.name, "version": p.version, "sha256": p.sha, "template": p.template}
                         for p in all_prompts()])
