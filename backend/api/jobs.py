from rest_framework import serializers, viewsets

from core.models import Job


class JobSerializer(serializers.ModelSerializer):
    class Meta:
        model = Job
        fields = "__all__"


class JobViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = JobSerializer

    def get_queryset(self):
        qs = Job.objects.filter(tenant=self.request.tenant)
        kind = self.request.query_params.get("kind")
        return qs.filter(kind=kind) if kind else qs
