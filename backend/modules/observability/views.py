"""Trace explorer API: answers the audit questions for a run in one payload."""
from collections import defaultdict

from django.db.models import Sum
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from modules.gateway.models import ModelCall
from modules.judgments.models import JudgmentRecord
from modules.observability.models import RunStep
from modules.workflows.models import ActionExecution, ApprovalRequest, AuditLog


class StepSerializer(serializers.ModelSerializer):
    class Meta:
        model = RunStep
        fields = "__all__"


class TraceView(APIView):
    def get(self, request, run_id: str):
        from modules.agents.models import AgentRun

        run = AgentRun.objects.filter(id=run_id, tenant=request.tenant).first()
        steps = list(RunStep.objects.filter(run_id=run_id))
        calls = ModelCall.objects.filter(run_id=run_id)
        judgments = JudgmentRecord.objects.filter(run_id=run_id)
        summary = run.state_summary if run else {}
        steps_by_kind = defaultdict(int)
        for s in steps:
            steps_by_kind[s.kind] += 1
        totals = calls.aggregate(input_tokens=Sum("input_tokens"), output_tokens=Sum("output_tokens"),
                                 thinking_tokens=Sum("thinking_tokens"), cost_usd=Sum("cost_usd"))
        node_ms = sum(s.latency_ms for s in steps if s.kind == "node")
        audit_answers = {
            "models_called": sorted({f"{c.model_used} ({c.kind})" for c in calls}),
            "documents_used": sorted({f"{e['document_title']} p.{e['page_number']}" for e in summary.get("evidence", [])}),
            "context_retrieved": {"evidence": len(summary.get("evidence", [])), "memories": len(summary.get("memories", [])),
                                  "similar_incidents": len(summary.get("similar_incidents", []))},
            "judgments": [{"question": j.question, "backend": j.backend, "model": j.model, "value": j.value,
                           "confidence": round(j.confidence, 3), "abstained": j.abstained, "probabilities": j.probabilities,
                           "subject": j.subject} for j in judgments],
            "rules_triggered": (summary.get("policy") or {}).get("triggered", []),
            "action_rules": [{"action": a.get("type"), "outcome": (a.get("policy") or {}).get("outcome"),
                              "triggered": (a.get("policy") or {}).get("triggered", [])} for a in summary.get("actions", [])],
            "tools_called": [s.name for s in steps if s.kind == "tool"],
            "execution_time_ms": round(node_ms, 1),
            "total_cost_usd": round(totals["cost_usd"] or 0, 6),
            "tokens": {k: v or 0 for k, v in totals.items() if k != "cost_usd"},
            "approval_reasons": [{"action": a.action.get("type"), "reason": a.reason, "status": a.status}
                                 for a in ApprovalRequest.objects.filter(run_id=run_id)],
        }
        return Response({
            "run": {"id": str(run.id), "workflow": run.workflow, "status": run.status, "request": run.request,
                    "created_at": run.created_at, "models": run.model_selection} if run else None,
            "steps": StepSerializer(steps, many=True).data,
            "steps_by_kind": steps_by_kind,
            "model_calls": [{"id": str(c.id), "step_id": c.step_id, "kind": c.kind, "role": c.role, "purpose": c.purpose,
                             "model": c.model_used, "requested": c.model_requested, "status": c.status,
                             "latency_ms": round(c.latency_ms, 1), "input_tokens": c.input_tokens,
                             "output_tokens": c.output_tokens, "cost_usd": c.cost_usd, "cache_hit": c.cache_hit,
                             "prompt": f"{c.prompt_name}:{c.prompt_version}" if c.prompt_name else "",
                             "created_at": c.created_at} for c in calls.order_by("created_at")],
            "audit": list(AuditLog.objects.filter(run_id=run_id).values("event", "actor", "details", "created_at")),
            "executions": list(ActionExecution.objects.filter(run_id=run_id).values("action_type", "status", "attempts", "result", "error")),
            "answers": audit_answers,
        })


class StepView(APIView):
    def get(self, request, step_id: str):
        s = RunStep.objects.get(id=step_id, tenant=request.tenant)
        calls = ModelCall.objects.filter(step_id=step_id).values()
        return Response({"step": StepSerializer(s).data, "model_calls": list(calls)})
