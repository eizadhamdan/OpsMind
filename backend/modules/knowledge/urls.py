from django.urls import include, path
from rest_framework.routers import DefaultRouter

from modules.knowledge import views

router = DefaultRouter()
router.register("documents", views.DocumentViewSet, basename="documents")

urlpatterns = [
    path("upload/", views.UploadView.as_view()),
    path("search/", views.SearchView.as_view()),
    path("retrievers/", views.RetrieverInfoView.as_view()),
    path("graph/", views.GraphNeighborsView.as_view()),
    path("graph/sync/", views.GraphSyncView.as_view()),
    path("similar-incidents/", views.SimilarIncidentsView.as_view()),
    path("", include(router.urls)),
]
