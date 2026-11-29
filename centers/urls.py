from django.urls import path
from .views import CenterListView, CenterDetailView, SuggestView

urlpatterns = [
    path("suggest/", SuggestView.as_view()),
    path("centers/", CenterListView.as_view()),
    path("centers/<int:pk>/", CenterDetailView.as_view()),
]