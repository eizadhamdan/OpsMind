from django.urls import include, path
from rest_framework.routers import DefaultRouter

from modules.memory import views

router = DefaultRouter()
router.register("items", views.MemoryViewSet, basename="memory-items")

urlpatterns = [
    path("recall/", views.RecallView.as_view()),
    path("events/", views.EventsView.as_view()),
    path("maintenance/", views.MaintenanceView.as_view()),
    path("stats/", views.StatsView.as_view()),
    path("", include(router.urls)),
]
