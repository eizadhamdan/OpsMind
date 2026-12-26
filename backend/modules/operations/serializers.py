from rest_framework import serializers

from modules.operations.models import (SLA, Component, Customer, DataBatch, Incident, LogLine, Release, ReleaseChange,
                                       Service, Ticket)


class ComponentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Component
        fields = ["key", "name", "implementation", "description"]


class SLASerializer(serializers.ModelSerializer):
    customer = serializers.CharField(source="customer.name", default=None)

    class Meta:
        model = SLA
        fields = ["availability_target", "response_minutes", "resolution_hours", "customer"]


class ServiceSerializer(serializers.ModelSerializer):
    components = ComponentSerializer(many=True, read_only=True)
    depends_on = serializers.SlugRelatedField(many=True, slug_field="key", read_only=True)
    owner_team = serializers.CharField(source="owner_team.name", default=None)
    slas = SLASerializer(many=True, read_only=True)
    open_incidents = serializers.SerializerMethodField()

    class Meta:
        model = Service
        fields = ["key", "name", "description", "tier", "is_production", "is_security_critical", "owner_team",
                  "depends_on", "components", "slas", "open_incidents"]

    def get_open_incidents(self, obj):
        return obj.incidents.exclude(status="resolved").count()


class ReleaseChangeSerializer(serializers.ModelSerializer):
    component = serializers.CharField(source="component.key", default=None)

    class Meta:
        model = ReleaseChange
        fields = ["component", "change_type", "description", "risk", "previous_implementation", "new_implementation"]


class ReleaseSerializer(serializers.ModelSerializer):
    service = serializers.CharField(source="service.key")
    changes = ReleaseChangeSerializer(many=True, read_only=True)

    class Meta:
        model = Release
        fields = ["id", "service", "version", "released_at", "notes", "changes"]


class IncidentListSerializer(serializers.ModelSerializer):
    service = serializers.CharField(source="service.key", default=None)
    component = serializers.CharField(source="component.key", default=None)
    customer = serializers.CharField(source="customer.name", default=None)
    release = serializers.CharField(source="release.version", default=None)

    class Meta:
        model = Incident
        fields = ["key", "title", "status", "severity", "opened_at", "resolved_at", "service", "component", "customer",
                  "release", "sla_breached", "source"]


class LogLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = LogLine
        fields = ["ts", "level", "message"]


class IncidentDetailSerializer(IncidentListSerializer):
    logs = LogLineSerializer(many=True, read_only=True)
    release_detail = ReleaseSerializer(source="release", read_only=True)

    class Meta(IncidentListSerializer.Meta):
        fields = IncidentListSerializer.Meta.fields + ["description", "root_cause", "resolution", "labels", "logs",
                                                       "release_detail"]


class TicketSerializer(serializers.ModelSerializer):
    customer = serializers.CharField(source="customer.name", default=None)

    class Meta:
        model = Ticket
        fields = ["key", "subject", "body", "customer", "opened_at", "status", "routed_to", "labels"]


class DataBatchSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataBatch
        fields = ["name", "kind", "seed", "params", "counts", "created_at"]


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ["key", "name", "plan", "is_strategic"]
