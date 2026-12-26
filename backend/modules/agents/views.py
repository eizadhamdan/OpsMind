import asyncio
import json
import time

from asgiref.sync import sync_to_async
from django.http import HttpResponseForbidden, StreamingHttpResponse
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from api.auth import authenticate_raw_token
from modules.agents.graphs import DESCRIPTIONS, WORKFLOWS, mermaid
from modules.agents.models import AgentRun, RunEvent
from modules.agents.runner import start_run
from modules.gateway.catalog import effective_models

TERMINAL = {"completed", "failed", "cancelled"}


class RunListSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentRun
        fields = ["id", "workflow", "request", "incident_key", "ticket_key", "status", "created_at", "finished_at",
                  "created_by", "error"]


class RunDetailSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentRun
        fields = "__all__"


class WorkflowsView(APIView):
    def get(self, request):
        return Response([{"key": k, "description": DESCRIPTIONS[k], "nodes": v} for k, v in WORKFLOWS.items()])


class WorkflowGraphView(APIView):
    def get(self, request, workflow: str):
        if workflow not in WORKFLOWS:
            return Response({"detail": "unknown workflow"}, status=404)
        return Response({"workflow": workflow, "mermaid": mermaid(workflow)})


class RunsView(APIView):
    def get(self, request):
        qs = AgentRun.objects.filter(tenant=request.tenant)
        if s := request.query_params.get("status"):
            qs = qs.filter(status=s)
        if w := request.query_params.get("workflow"):
            qs = qs.filter(workflow=w)
        if k := request.query_params.get("incident_key"):
            qs = qs.filter(incident_key=k)
        return Response(RunListSerializer(qs[:100], many=True).data)

    def post(self, request):
        d = request.data
        workflow = d.get("workflow", "investigation")
        text = str(d.get("request", "")).strip()
        if not text and d.get("incident_key"):
            text = f"Investigate incident {d['incident_key']}, find similar historical incidents and prepare a resolution plan."
        if not text and d.get("ticket_key"):
            text = f"Triage ticket {d['ticket_key']}."
        if not text:
            return Response({"detail": "request text, incident_key or ticket_key is required"}, status=400)
        models = effective_models(request.user, d.get("models"))
        options = {"judgment_backend": d.get("judgment_backend", "decision"),
                   "store_unverified": bool(d.get("store_unverified", False))}
        run = start_run(user=request.user, workflow=workflow, request=text, models=models,
                        incident_key=d.get("incident_key", ""), ticket_key=d.get("ticket_key", ""),
                        options=options, tenant=request.tenant)
        return Response(RunListSerializer(run).data, status=201)


class RunDetailView(APIView):
    def get(self, request, run_id: str):
        run = AgentRun.objects.get(id=run_id, tenant=request.tenant)
        return Response(RunDetailSerializer(run).data)


class RunRecoverView(APIView):
    def post(self, request, run_id: str):
        from core.dispatch import dispatch

        dispatch("modules.agents.tasks.recover_run_task", run_id)
        return Response({"recovering": True}, status=202)


async def run_events(request, run_id: str):
    """Server-Sent Events stream. Auth: ?token=<JWT> (EventSource cannot send headers)."""
    user = await sync_to_async(authenticate_raw_token)(request.GET.get("token"))
    if user is None:
        return HttpResponseForbidden("invalid token")
    after = int(request.GET.get("after", 0))

    async def stream():
        nonlocal after
        started, last_beat = time.monotonic(), time.monotonic()
        while time.monotonic() - started < 1800:
            events = await sync_to_async(lambda: list(RunEvent.objects.filter(run_id=run_id, id__gt=after).order_by("id")[:200]))()
            for e in events:
                after = e.id
                data = json.dumps({"id": e.id, "type": e.type, "payload": e.payload, "at": e.created_at.isoformat()})
                yield f"id: {e.id}\nevent: message\ndata: {data}\n\n"
            status = await sync_to_async(lambda: AgentRun.objects.filter(id=run_id).values_list("status", flat=True).first())()
            if not events and status in TERMINAL:
                yield f"event: end\ndata: {json.dumps({'status': status})}\n\n"
                return
            if time.monotonic() - last_beat > 15:
                last_beat = time.monotonic()
                yield ": keep-alive\n\n"
            await asyncio.sleep(0.6)

    resp = StreamingHttpResponse(stream(), content_type="text/event-stream")
    resp["Cache-Control"] = "no-cache"
    resp["X-Accel-Buffering"] = "no"
    return resp
