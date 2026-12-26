import uuid

from django.db import models


class ApprovalRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending"
        APPROVED = "approved"
        REJECTED = "rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.CharField(max_length=64, default="default", db_index=True)
    run_id = models.CharField(max_length=64, db_index=True)
    action_id = models.CharField(max_length=64)
    action = models.JSONField()
    policy = models.JSONField(default=dict)
    judgments = models.JSONField(default=dict)
    reason = models.TextField(blank=True, default="")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True)
    decided_by = models.CharField(max_length=128, blank=True, default="")
    decision_note = models.TextField(blank=True, default="")
    requested_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-requested_at"]


class ActionExecution(models.Model):
    """Idempotent action execution record (one row per idempotency key)."""

    tenant = models.CharField(max_length=64, default="default", db_index=True)
    idempotency_key = models.CharField(max_length=64, unique=True)
    run_id = models.CharField(max_length=64, db_index=True)
    action_type = models.CharField(max_length=48)
    params = models.JSONField(default=dict)
    status = models.CharField(max_length=16, default="pending")  # pending | succeeded | failed
    attempts = models.IntegerField(default=0)
    result = models.JSONField(default=dict)
    error = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]


class AuditLog(models.Model):
    tenant = models.CharField(max_length=64, default="default", db_index=True)
    actor = models.CharField(max_length=128)  # user:<name> | agent | system | policy
    event = models.CharField(max_length=64)
    run_id = models.CharField(max_length=64, null=True, blank=True, db_index=True)
    details = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class InternalIssue(models.Model):
    """Internal issue tracker / remediation plans (actions write here instead of external systems)."""

    tenant = models.CharField(max_length=64, default="default", db_index=True)
    key = models.CharField(max_length=32)
    kind = models.CharField(max_length=16, default="issue")  # issue | plan
    title = models.CharField(max_length=300)
    body = models.TextField(blank=True, default="")
    team = models.CharField(max_length=64, blank=True, default="")
    incident_key = models.CharField(max_length=32, blank=True, default="")
    status = models.CharField(max_length=16, default="open")
    run_id = models.CharField(max_length=64, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("tenant", "key")
        ordering = ["-created_at"]


def audit(event: str, *, actor: str, run_id: str | None = None, tenant: str = "default", **details) -> None:
    AuditLog.objects.create(tenant=tenant, actor=actor, event=event, run_id=run_id, details=details)
