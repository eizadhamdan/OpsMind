from django.urls import path

from modules.evaluation import views

urlpatterns = [
    path("suites/", views.SuitesView.as_view()),
    path("runs/", views.BenchmarkRunsView.as_view()),
    path("runs/<str:run_id>/", views.BenchmarkDetailView.as_view()),
]
