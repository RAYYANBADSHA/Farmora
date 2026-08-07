from django.urls import path

from .views import DietCalculateView, DietPlanHistoryView, DietPlanDetailView

app_name = "nutrition"

urlpatterns = [
    path("calculate/", DietCalculateView.as_view(), name="calculate"),
    path("history/", DietPlanHistoryView.as_view(), name="history"),
    path("<uuid:pk>/", DietPlanDetailView.as_view(), name="detail"),
]
