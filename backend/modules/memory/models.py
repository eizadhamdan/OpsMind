import uuid

from django.db import models


class MemoryItem(models.Model):
    class Type(models.TextChoices):
        SEMANTIC = "semantic"
        EPISODIC = "episodic"
        PROCEDURAL = "procedural"
        TEMPORAL = "temporal"

    class Status(models.TextChoices):
        ACTIVE = "active"
        SUPERSEDED = "superseded"   # replaced by a newer version (contradiction / temporal change)
        CONSOLIDATED = "consolidated"  # folded into a semantic summary (kept for provenance)
        EXPIRED = "expired"
        DELETED = "deleted"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.CharField(max_length=64, default="default", db_index=True)
    mem_type = models.CharField(max_length=16, choices=Type.choices)
    content = models.TextField()
    subject = models.CharField(max_length=200, blank=True, default="", db_index=True)
    predicate = models.CharField(max_length=120, blank=True, default="", db_index=True)
    obj = models.CharField(max_length=300, blank=True, default="")
    valid_from = models.DateTimeField(null=True, blank=True)
    valid_to = models.DateTimeField(null=True, blank=True)  # null = still true
    version = models.IntegerField(default=1)
    supersedes = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="superseded_by")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    importance = models.FloatField(default=0.5)
    confidence = models.FloatField(default=0.8)
    access_count = models.IntegerField(default=0)
    last_accessed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    provenance = models.JSONField(default=list, blank=True)  # [{run_id, incident, evidence, at}]
    content_hash = models.CharField(max_length=64, db_index=True)
    tags = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]


class MemoryEvent(models.Model):
    """Lifecycle audit: created / merged / superseded / consolidated / expired / deleted."""

    tenant = models.CharField(max_length=64, default="default", db_index=True)
    memory = models.ForeignKey(MemoryItem, null=True, on_delete=models.SET_NULL, related_name="events")
    event = models.CharField(max_length=24)
    details = models.JSONField(default=dict)
    run_id = models.CharField(max_length=64, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
