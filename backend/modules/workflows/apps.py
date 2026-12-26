from django.apps import AppConfig


class WorkflowsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "modules.workflows"
    label = "workflows"
    verbose_name = "Execution, approvals and audit"
