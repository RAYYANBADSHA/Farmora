from django.urls import path

from .views import RecommendationListView, BuyerPreferenceView, TrackListingViewView

app_name = "recommendations"

urlpatterns = [
    path("", RecommendationListView.as_view(), name="list"),
    path("preferences/", BuyerPreferenceView.as_view(), name="preferences"),
    path("track-view/<uuid:listing_id>/", TrackListingViewView.as_view(), name="track-view"),
]
