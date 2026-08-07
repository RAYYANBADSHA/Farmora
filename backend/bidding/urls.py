from django.urls import path

from .views import BidListCreateView, MyBidsView

app_name = "bidding"

urlpatterns = [
    path("mine/bids/", MyBidsView.as_view(), name="my-bids"),
    path("<uuid:listing_id>/bids/", BidListCreateView.as_view(), name="bid-list-create"),
]
