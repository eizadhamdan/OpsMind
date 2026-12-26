from django.db import models


class JudgmentRecord(models.Model):
    tenant = models.CharField(max_length=64, default="default", db_index=True)
    run_id = models.CharField(max_length=64, null=True, blank=True, db_index=True)
    step_id = models.CharField(max_length=64, null=True, blank=True)
    subject = models.CharField(max_length=128, blank=True, default="", db_index=True)  # INC-1042, TKT-5001, action id...
    question_set = models.CharField(max_length=48)
    question = models.CharField(max_length=96)
    qtype = models.CharField(max_length=8)  # noul | choice | score
    instructions = models.TextField(blank=True, default="")
    backend = models.CharField(max_length=24)  # decision | llm | open_weight | classifier | ensemble
    model = models.CharField(max_length=96, blank=True, default="")
    value = models.JSONField(null=True)
    probabilities = models.JSONField(default=dict)
    confidence = models.FloatField(default=0)
    abstained = models.BooleanField(default=False)
    latency_ms = models.FloatField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
