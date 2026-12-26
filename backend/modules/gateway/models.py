import uuid

from django.conf import settings as dj_settings
from django.db import models


class ModelCall(models.Model):
    """One physical call to a model provider (audit + cost + latency analytics)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.CharField(max_length=64, default="default", db_index=True)
    run_id = models.CharField(max_length=64, null=True, blank=True, db_index=True)
    step_id = models.CharField(max_length=64, null=True, blank=True, db_index=True)
    kind = models.CharField(max_length=16)  # generate | embed | decide
    role = models.CharField(max_length=32, blank=True, default="")
    purpose = models.CharField(max_length=128, blank=True, default="")
    model_requested = models.CharField(max_length=96)
    model_used = models.CharField(max_length=96, blank=True, default="")
    model_version = models.CharField(max_length=128, blank=True, default="")
    prompt_name = models.CharField(max_length=96, blank=True, default="")
    prompt_version = models.CharField(max_length=32, blank=True, default="")
    input_tokens = models.IntegerField(default=0)
    output_tokens = models.IntegerField(default=0)
    thinking_tokens = models.IntegerField(default=0)
    latency_ms = models.FloatField(default=0)
    cost_usd = models.FloatField(default=0)  # "would-cost" at paid-tier prices
    cache_hit = models.BooleanField(default=False)
    attempts = models.IntegerField(default=1)
    status = models.CharField(max_length=16, default="ok")  # ok | error | fallback
    error = models.TextField(blank=True, default="")
    request_preview = models.TextField(blank=True, default="")
    response_preview = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class PromptVersion(models.Model):
    name = models.CharField(max_length=96)
    version = models.CharField(max_length=32)
    sha256 = models.CharField(max_length=64)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("name", "version")


class ModelPreference(models.Model):
    user = models.ForeignKey(dj_settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="model_prefs")
    role = models.CharField(max_length=32)
    model_id = models.CharField(max_length=96)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("user", "role")
