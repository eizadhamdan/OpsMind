from django.apps import AppConfig


class OperationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "modules.operations"
    label = "operations"
    verbose_name = "Operational data (services, releases, incidents, telemetry)"
