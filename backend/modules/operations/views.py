from datetime import timedelta

from core.dispatch import dispatch
from core.models import Job
from django.db.models import Q
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from modules.operations import serializers as s
from modules.operations.models import Customer, DataBatch, Incident, Release, Service, TelemetryPoint, Ticket


class TenantQS:
    def get_queryset(self):
        return self.model.objects.filter(tenant=self.request.tenant)


class ServiceViewSet(TenantQS, viewsets.ReadOnlyModelViewSet):
    model = Service
    serializer_class = s.ServiceSerializer
    lookup_field = "key"
    pagination_class = None


class IncidentViewSet(TenantQS, viewsets.ReadOnlyModelViewSet):
    model = Incident
    lookup_field = "key"

    def get_serializer_class(self):
        return s.IncidentDetailSerializer if self.action == "retrieve" else s.IncidentListSerializer

    def get_queryset(self):
        qs = super().get_queryset().select_related("service", "component", "customer", "release")
        p = self.request.query_params
        if p.get("service"):
            qs = qs.filter(service__key=p["service"])
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("critical") == "true":
            qs = qs.exclude(status="resolved").filter(severity__lte=2)
        if p.get("source"):
            qs = qs.filter(source=p["source"])
        if p.get("q"):
            qs = qs.filter(Q(title__icontains=p["q"]) | Q(description__icontains=p["q"]) | Q(key__icontains=p["q"]))
        return qs

    @action(detail=True)
    def telemetry(self, request, key=None):
        inc = self.get_object()
        if not inc.service:
            return Response([])
        pts = TelemetryPoint.objects.filter(tenant=request.tenant, service=inc.service,
                                            ts__gte=inc.opened_at - timedelta(hours=24),
                                            ts__lte=inc.opened_at + timedelta(hours=24)).order_by("ts")
        return Response([{"ts": p.ts, "metric": p.metric, "value": p.value} for p in pts])


class TicketViewSet(TenantQS, viewsets.ReadOnlyModelViewSet):
    model = Ticket
    serializer_class = s.TicketSerializer
    lookup_field = "key"


class ReleaseViewSet(TenantQS, viewsets.ReadOnlyModelViewSet):
    model = Release
    serializer_class = s.ReleaseSerializer

    def get_queryset(self):
        qs = super().get_queryset().select_related("service").prefetch_related("changes__component")
        if svc := self.request.query_params.get("service"):
            qs = qs.filter(service__key=svc)
        return qs


class BatchViewSet(TenantQS, viewsets.ReadOnlyModelViewSet):
    model = DataBatch
    serializer_class = s.DataBatchSerializer
    pagination_class = None


class CustomerViewSet(TenantQS, viewsets.ReadOnlyModelViewSet):
    model = Customer
    serializer_class = s.CustomerSerializer
    pagination_class = None


class GenerateDataView(APIView):
    def post(self, request):
        d = request.data
        name = str(d.get("batch") or "").strip()
        if not name:
            return Response({"detail": "batch name is required"}, status=400)
        if DataBatch.objects.filter(tenant=request.tenant, name=name).exists():
            return Response({"detail": "batch already exists (data is append-only; pick a new name)"}, status=400)
        params = {"batch": name, "incidents": int(d.get("incidents", 40)), "tickets": int(d.get("tickets", 60)),
                  "days": int(d.get("days", 45)), "seed": int(d.get("seed", 7)),
                  "with_documents": bool(d.get("with_documents", True)), "enrich": int(d.get("enrich", 0)),
                  "ingest": bool(d.get("ingest", True)), "tenant": request.tenant}
        job = Job.objects.create(tenant=request.tenant, kind="generate_data", params=params)
        dispatch("modules.operations.tasks.generate_data_task", str(job.id))
        return Response({"job_id": str(job.id)}, status=202)


class FetchPublicView(APIView):
    def post(self, request):
        job = Job.objects.create(tenant=request.tenant, kind="fetch_public",
                                 params={"tenant": request.tenant, "ingest": bool(request.data.get("ingest", True))})
        dispatch("modules.operations.tasks.fetch_public_task", str(job.id))
        return Response({"job_id": str(job.id)}, status=202)


class StatsView(APIView):
    def get(self, request):
        t = request.tenant
        from modules.agents.models import AgentRun
        from modules.knowledge.models import Document, Page
        from modules.memory.models import MemoryItem
        from modules.workflows.models import ApprovalRequest

        return Response({
            "services": Service.objects.filter(tenant=t).count(),
            "incidents": Incident.objects.filter(tenant=t).count(),
            "open_incidents": Incident.objects.filter(tenant=t).exclude(status="resolved").count(),
            "critical_incidents": Incident.objects.filter(tenant=t, severity__lte=2).exclude(status="resolved").count(),
            "pending_approvals": ApprovalRequest.objects.filter(tenant=t, status="pending").count(),
            "active_investigations": AgentRun.objects.filter(
                tenant=t, workflow="investigation", status__in=["queued", "running"]
            ).count(),
            "failed_investigations": AgentRun.objects.filter(
                tenant=t, workflow="investigation", status="failed"
            ).count(),
            "failed_document_indexes": Document.objects.filter(
                tenant=t, current_version__status="failed"
            ).count(),
            "tickets": Ticket.objects.filter(tenant=t).count(),
            "releases": Release.objects.filter(tenant=t).count(),
            "documents": Document.objects.filter(tenant=t).count(),
            "pages": Page.objects.filter(tenant=t).count(),
            "memories": MemoryItem.objects.filter(tenant=t, status="active").count(),
            "batches": DataBatch.objects.filter(tenant=t).count(),
        })
