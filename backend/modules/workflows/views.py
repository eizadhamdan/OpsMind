from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from modules.workflows.models import ActionExecution, ApprovalRequest, AuditLog, InternalIssue, audit


class ApprovalSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApprovalRequest
        fields = "__all__"


class AuditSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = "__all__"


class ExecutionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ActionExecution
        fields = "__all__"


class IssueSerializer(serializers.ModelSerializer):
    class Meta:
        model = InternalIssue
        fields = "__all__"


class ApprovalsView(APIView):
    def get(self, request):
        qs = ApprovalRequest.objects.filter(tenant=request.tenant)
        if s := request.query_params.get("status"):
            qs = qs.filter(status=s)
        if r := request.query_params.get("run_id"):
            qs = qs.filter(run_id=r)
        return Response(ApprovalSerializer(qs[:200], many=True).data)


class DecideApprovalsView(APIView):
    """POST {run_id, decisions: {approval_id: {"approved": bool, "note": str}}} -> resumes the paused run."""

    def post(self, request):
        from modules.agents.runner import resume_run

        run_id = request.data.get("run_id")
        decisions = request.data.get("decisions") or {}
        pending = ApprovalRequest.objects.filter(tenant=request.tenant, run_id=run_id, status="pending")
        if not pending.exists():
            return Response({"detail": "no pending approvals for this run"}, status=400)
        for a in pending:
            d = decisions.get(str(a.id), {"approved": False, "note": "not decided -> rejected"})
            a.status = "approved" if d.get("approved") else "rejected"
            a.decided_by = request.user.username
            a.decision_note = d.get("note", "")
            a.decided_at = timezone.now()
            a.save()
            audit(f"approval.{a.status}", actor=f"user:{request.user.username}", run_id=run_id, tenant=request.tenant,
                  action=a.action, note=a.decision_note)
        resume_run(run_id)
        return Response({"resumed": True})


class AuditView(APIView):
    def get(self, request):
        qs = AuditLog.objects.filter(tenant=request.tenant)
        if r := request.query_params.get("run_id"):
            qs = qs.filter(run_id=r)
        return Response(AuditSerializer(qs[:300], many=True).data)


class ExecutionsView(APIView):
    def get(self, request):
        qs = ActionExecution.objects.filter(tenant=request.tenant)
        if r := request.query_params.get("run_id"):
            qs = qs.filter(run_id=r)
        return Response(ExecutionSerializer(qs[:200], many=True).data)


class IssuesView(APIView):
    def get(self, request):
        return Response(IssueSerializer(InternalIssue.objects.filter(tenant=request.tenant)[:200], many=True).data)
