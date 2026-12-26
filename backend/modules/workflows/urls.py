from django.urls import path

from modules.workflows import views

urlpatterns = [
    path("approvals/", views.ApprovalsView.as_view()),
    path("approvals/decide/", views.DecideApprovalsView.as_view()),
    path("audit/", views.AuditView.as_view()),
    path("executions/", views.ExecutionsView.as_view()),
    path("issues/", views.IssuesView.as_view()),
]
