from django.urls import path

from modules.policies import views

urlpatterns = [
    path("config/", views.PolicyConfigView.as_view()),
    path("simulate/", views.PolicySimulateView.as_view()),
]
