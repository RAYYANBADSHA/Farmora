from django.urls import path

from .views import ListingListCreateView, ListingDetailView

app_name = "listings"

urlpatterns = [
    path("", ListingListCreateView.as_view(), name="list-create"),
    path("<uuid:pk>/", ListingDetailView.as_view(), name="detail"),
]
