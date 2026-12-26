from django.urls import path

from modules.agents import views

urlpatterns = [
    path("workflows/", views.WorkflowsView.as_view()),
    path("workflows/<str:workflow>/graph/", views.WorkflowGraphView.as_view()),
    path("runs/", views.RunsView.as_view()),
    path("runs/<str:run_id>/", views.RunDetailView.as_view()),
    path("runs/<str:run_id>/recover/", views.RunRecoverView.as_view()),
    path("runs/<str:run_id>/events/", views.run_events),
]
