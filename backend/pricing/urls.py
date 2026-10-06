from django.urls import path

from .views import ListingPricePredictionView

app_name = "pricing"

urlpatterns = [
    path("listings/<uuid:listing_id>/", ListingPricePredictionView.as_view(), name="listing-prediction"),
]
