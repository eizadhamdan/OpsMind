import uuid

from django.db import models


class TenantModel(models.Model):
    """Abstract base: every business row carries a tenant id (tenant isolation)."""

    tenant = models.CharField(max_length=64, default="default", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class Job(models.Model):
    """A background job (ingestion, data generation, benchmark...) with progress for the UI."""

    class Status(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        SUCCEEDED = "succeeded"
        FAILED = "failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.CharField(max_length=64, default="default", db_index=True)
    kind = models.CharField(max_length=64)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.QUEUED)
    progress = models.FloatField(default=0.0)
    message = models.TextField(blank=True, default="")
    params = models.JSONField(default=dict, blank=True)
    result = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def update(self, *, status: str | None = None, progress: float | None = None, message: str | None = None,
               result: dict | None = None) -> None:
        if status:
            self.status = status
        if progress is not None:
            self.progress = max(0.0, min(1.0, progress))
        if message is not None:
            self.message = message[:4000]
        if result is not None:
            self.result = result
        self.save(update_fields=["status", "progress", "message", "result", "updated_at"])
