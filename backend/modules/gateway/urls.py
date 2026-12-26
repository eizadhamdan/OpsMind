from django.urls import path

from modules.gateway import views

urlpatterns = [
    path("catalog/", views.CatalogView.as_view()),
    path("preferences/", views.PreferencesView.as_view()),
    path("refresh/", views.RefreshAvailabilityView.as_view()),
    path("usage/", views.UsageView.as_view()),
    path("calls/", views.CallsView.as_view()),
    path("prompts/", views.PromptsView.as_view()),
]
