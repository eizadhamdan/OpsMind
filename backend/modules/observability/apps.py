from django.apps import AppConfig


class ObservabilityConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "modules.observability"
    label = "observability"
    verbose_name = "Observability (traces, steps)"
