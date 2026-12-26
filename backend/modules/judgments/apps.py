from django.apps import AppConfig


class JudgmentsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "modules.judgments"
    label = "judgments"
    verbose_name = "Judgment engine (Gemini Decision models + baselines)"
