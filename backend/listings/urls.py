from django.urls import path

from .views import (
    ListingListCreateView,
    ListingDetailView,
    MyListingsView,
    AdminListingStatsView,
    ModerateListingView,
    CloseListingView,
    ToggleWatchView,
    RevealSellerPhoneView,
    RenewListingView,
    BuyerCandidatesView,
    MarkSoldView,
    SimilarListingsView,
    CityListView,
    PublicStatsView,
)

app_name = "listings"

urlpatterns = [
    path("", ListingListCreateView.as_view(), name="list-create"),
    path("mine/", MyListingsView.as_view(), name="mine"),
    path("cities/", CityListView.as_view(), name="cities"),
    path("stats/", PublicStatsView.as_view(), name="public-stats"),
    path("admin/stats/", AdminListingStatsView.as_view(), name="admin-stats"),
    path("<uuid:pk>/", ListingDetailView.as_view(), name="detail"),
    path("<uuid:pk>/moderate/", ModerateListingView.as_view(), name="moderate"),
    path("<uuid:pk>/close/", CloseListingView.as_view(), name="close"),
    path("<uuid:pk>/watch/", ToggleWatchView.as_view(), name="watch"),
    path("<uuid:pk>/reveal-phone/", RevealSellerPhoneView.as_view(), name="reveal-phone"),
    path("<uuid:pk>/renew/", RenewListingView.as_view(), name="renew"),
    path("<uuid:pk>/buyer-candidates/", BuyerCandidatesView.as_view(), name="buyer-candidates"),
    path("<uuid:pk>/mark-sold/", MarkSoldView.as_view(), name="mark-sold"),
    path("<uuid:pk>/similar/", SimilarListingsView.as_view(), name="similar"),
]
