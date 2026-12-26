from django.urls import path

from modules.observability import views

urlpatterns = [
    path("steps/<str:step_id>/", views.StepView.as_view()),
    path("<str:run_id>/", views.TraceView.as_view()),
]
