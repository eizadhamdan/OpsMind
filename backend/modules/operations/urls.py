from django.urls import include, path
from rest_framework.routers import DefaultRouter

from modules.operations import views

router = DefaultRouter()
router.register("services", views.ServiceViewSet, basename="services")
router.register("incidents", views.IncidentViewSet, basename="incidents")
router.register("tickets", views.TicketViewSet, basename="tickets")
router.register("releases", views.ReleaseViewSet, basename="releases")
router.register("batches", views.BatchViewSet, basename="batches")
router.register("customers", views.CustomerViewSet, basename="customers")

urlpatterns = [
    path("generate/", views.GenerateDataView.as_view()),
    path("public-sources/fetch/", views.FetchPublicView.as_view()),
    path("stats/", views.StatsView.as_view()),
    path("", include(router.urls)),
]
