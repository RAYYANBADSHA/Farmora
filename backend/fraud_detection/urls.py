from django.urls import path

from .views import FraudAlertListView, FraudAlertReviewView, FraudAlertStatsView

app_name = "fraud_detection"

urlpatterns = [
    path("alerts/", FraudAlertListView.as_view(), name="alert-list"),
    path("alerts/<uuid:pk>/review/", FraudAlertReviewView.as_view(), name="alert-review"),
    path("stats/", FraudAlertStatsView.as_view(), name="stats"),
]
