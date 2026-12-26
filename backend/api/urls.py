from django.urls import include, path, re_path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from api.auth_views import LoginView, MeView
from api.files import FileView
from api.health import HealthView
from api.jobs import JobViewSet

router = DefaultRouter()
router.register("jobs", JobViewSet, basename="jobs")

urlpatterns = [
    path("auth/login/", LoginView.as_view()),
    path("auth/refresh/", TokenRefreshView.as_view()),
    path("auth/me/", MeView.as_view()),
    path("health/", HealthView.as_view()),
    re_path(r"^files/(?P<key>.+)$", FileView.as_view()),
    path("", include(router.urls)),
    path("models/", include("modules.gateway.urls")),
    path("ops/", include("modules.operations.urls")),
    path("knowledge/", include("modules.knowledge.urls")),
    path("memory/", include("modules.memory.urls")),
    path("judgments/", include("modules.judgments.urls")),
    path("policies/", include("modules.policies.urls")),
    path("workflows/", include("modules.workflows.urls")),
    path("agents/", include("modules.agents.urls")),
    path("traces/", include("modules.observability.urls")),
    path("evaluation/", include("modules.evaluation.urls")),
]
