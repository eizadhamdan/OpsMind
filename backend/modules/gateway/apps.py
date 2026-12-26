from django.apps import AppConfig


class GatewayConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "modules.gateway"
    label = "gateway"
    verbose_name = "Model gateway"
