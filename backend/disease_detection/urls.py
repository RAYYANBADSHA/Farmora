from django.urls import path

from .views import DiseaseCheckView, ListingDiseaseReportsView, MyDiseaseReportsView

app_name = "disease_detection"

urlpatterns = [
    path("check/", DiseaseCheckView.as_view(), name="check"),
    path("mine/", MyDiseaseReportsView.as_view(), name="mine"),
    path("listing/<uuid:listing_id>/reports/", ListingDiseaseReportsView.as_view(), name="listing-reports"),
]
