from django.urls import path

from modules.judgments import views

urlpatterns = [
    path("question-sets/", views.QuestionSetsView.as_view()),
    path("evaluate/", views.EvaluateView.as_view()),
    path("records/", views.RecordsView.as_view()),
    path("train-classifiers/", views.TrainClassifiersView.as_view()),
]
