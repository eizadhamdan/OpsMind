"""Canonical operational data. PostgreSQL is the source of truth; Qdrant and Neo4j are derived."""
from django.db import models

from core.models import TenantModel


class DataBatch(TenantModel):
    name = models.CharField(max_length=128)
    kind = models.CharField(max_length=32, default="synthetic")  # synthetic | public | upload
    seed = models.IntegerField(default=0)
    params = models.JSONField(default=dict)
    counts = models.JSONField(default=dict)

    class Meta:
        unique_together = ("tenant", "name")
        ordering = ["-created_at"]


class Team(TenantModel):
    key = models.CharField(max_length=64)
    name = models.CharField(max_length=128)
    oncall = models.CharField(max_length=128, blank=True, default="")

    class Meta:
        unique_together = ("tenant", "key")


class Service(TenantModel):
    key = models.CharField(max_length=64)
    name = models.CharField(max_length=128)
    description = models.TextField(blank=True, default="")
    tier = models.IntegerField(default=2)  # 1 = most critical
    is_production = models.BooleanField(default=True)
    is_security_critical = models.BooleanField(default=False)
    owner_team = models.ForeignKey(Team, null=True, on_delete=models.SET_NULL, related_name="services")
    depends_on = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="dependents")

    class Meta:
        unique_together = ("tenant", "key")

    def __str__(self):
        return self.key


class Component(TenantModel):
    key = models.CharField(max_length=128)  # "<service>/<component>"
    name = models.CharField(max_length=128)
    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name="components")
    description = models.TextField(blank=True, default="")
    implementation = models.CharField(max_length=128, blank=True, default="")

    class Meta:
        unique_together = ("tenant", "key")


class Customer(TenantModel):
    key = models.CharField(max_length=64)
    name = models.CharField(max_length=128)
    plan = models.CharField(max_length=32, default="pro")
    is_strategic = models.BooleanField(default=False)

    class Meta:
        unique_together = ("tenant", "key")


class SLA(TenantModel):
    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name="slas")
    customer = models.ForeignKey(Customer, null=True, blank=True, on_delete=models.CASCADE)
    availability_target = models.FloatField(default=99.9)
    response_minutes = models.IntegerField(default=60)
    resolution_hours = models.IntegerField(default=24)


class Release(TenantModel):
    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name="releases")
    version = models.CharField(max_length=32)
    released_at = models.DateTimeField()
    notes = models.TextField(blank=True, default="")
    batch = models.ForeignKey(DataBatch, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        unique_together = ("tenant", "service", "version")
        ordering = ["-released_at"]


class ReleaseChange(TenantModel):
    release = models.ForeignKey(Release, on_delete=models.CASCADE, related_name="changes")
    component = models.ForeignKey(Component, null=True, on_delete=models.SET_NULL)
    change_type = models.CharField(max_length=32)  # feature | fix | config | dependency | replacement
    description = models.TextField()
    risk = models.CharField(max_length=16, default="low")
    previous_implementation = models.CharField(max_length=128, blank=True, default="")
    new_implementation = models.CharField(max_length=128, blank=True, default="")


class Incident(TenantModel):
    key = models.CharField(max_length=32)
    title = models.CharField(max_length=256)
    description = models.TextField()
    status = models.CharField(max_length=24, default="resolved")  # open | investigating | mitigated | resolved
    severity = models.IntegerField(default=3)  # 1 (highest) .. 4
    opened_at = models.DateTimeField()
    resolved_at = models.DateTimeField(null=True, blank=True)
    service = models.ForeignKey(Service, null=True, blank=True, on_delete=models.SET_NULL, related_name="incidents")
    component = models.ForeignKey(Component, null=True, blank=True, on_delete=models.SET_NULL)
    release = models.ForeignKey(Release, null=True, blank=True, on_delete=models.SET_NULL)
    customer = models.ForeignKey(Customer, null=True, blank=True, on_delete=models.SET_NULL)
    root_cause = models.TextField(blank=True, default="")
    resolution = models.TextField(blank=True, default="")
    sla_breached = models.BooleanField(default=False)
    assigned_team = models.CharField(max_length=64, blank=True, default="")
    labels = models.JSONField(default=dict, blank=True)  # ground truth for benchmarks
    source = models.CharField(max_length=24, default="synthetic")
    batch = models.ForeignKey(DataBatch, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        unique_together = ("tenant", "key")
        ordering = ["-opened_at"]


class Ticket(TenantModel):
    key = models.CharField(max_length=32)
    subject = models.CharField(max_length=256)
    body = models.TextField()
    customer = models.ForeignKey(Customer, null=True, blank=True, on_delete=models.SET_NULL)
    opened_at = models.DateTimeField()
    status = models.CharField(max_length=24, default="new")
    routed_to = models.CharField(max_length=64, blank=True, default="")
    labels = models.JSONField(default=dict, blank=True)
    batch = models.ForeignKey(DataBatch, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        unique_together = ("tenant", "key")
        ordering = ["-opened_at"]


class TelemetryPoint(models.Model):
    tenant = models.CharField(max_length=64, default="default", db_index=True)
    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name="telemetry")
    metric = models.CharField(max_length=48)
    ts = models.DateTimeField(db_index=True)
    value = models.FloatField()

    class Meta:
        indexes = [models.Index(fields=["tenant", "service", "metric", "ts"])]


class LogLine(models.Model):
    tenant = models.CharField(max_length=64, default="default", db_index=True)
    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name="logs")
    ts = models.DateTimeField(db_index=True)
    level = models.CharField(max_length=8)
    message = models.TextField()
    incident = models.ForeignKey(Incident, null=True, blank=True, on_delete=models.SET_NULL, related_name="logs")
