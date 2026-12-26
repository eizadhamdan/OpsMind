from django.apps import AppConfig


class PoliciesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "modules.policies"
    label = "policies"
    verbose_name = "Deterministic policy engine"
