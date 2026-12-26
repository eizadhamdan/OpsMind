import uuid

from django.db import models


class RunStep(models.Model):
    """A span in the in-app trace explorer (node, llm, tool, retrieval, judgment, policy, memory, action)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.CharField(max_length=64, default="default", db_index=True)
    run_id = models.CharField(max_length=64, db_index=True)
    parent_id = models.CharField(max_length=64, null=True, blank=True)
    kind = models.CharField(max_length=16)
    name = models.CharField(max_length=128)
    status = models.CharField(max_length=16, default="running")  # running | ok | error | interrupted
    input = models.JSONField(default=dict, blank=True)
    output = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True, default="")
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    latency_ms = models.FloatField(default=0)
    otel_trace_id = models.CharField(max_length=40, blank=True, default="")

    class Meta:
        ordering = ["started_at"]
