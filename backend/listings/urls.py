from django.urls import path

from .views import (
    ListingListCreateView,
    ListingDetailView,
    MyListingsView,
    AdminListingStatsView,
    ModerateListingView,
    CloseListingView,
)

app_name = "listings"

urlpatterns = [
    path("", ListingListCreateView.as_view(), name="list-create"),
    path("mine/", MyListingsView.as_view(), name="mine"),
    path("admin/stats/", AdminListingStatsView.as_view(), name="admin-stats"),
    path("<uuid:pk>/", ListingDetailView.as_view(), name="detail"),
    path("<uuid:pk>/moderate/", ModerateListingView.as_view(), name="moderate"),
    path("<uuid:pk>/close/", CloseListingView.as_view(), name="close"),
]
