from django.urls import path

from .second_chance import DeclineSecondChanceView, SecondChanceOfferView, WinnerNoShowView
from .views import AutoBidView, BidListCreateView, MyBidsView

app_name = "bidding"

urlpatterns = [
    path("mine/bids/", MyBidsView.as_view(), name="my-bids"),
    path("<uuid:listing_id>/bids/", BidListCreateView.as_view(), name="bid-list-create"),
    path("<uuid:listing_id>/autobid/", AutoBidView.as_view(), name="autobid"),
    path("<uuid:pk>/winner-no-show/", WinnerNoShowView.as_view(), name="winner-no-show"),
    path("<uuid:pk>/second-chance/", SecondChanceOfferView.as_view(), name="second-chance"),
    path("<uuid:pk>/decline-offer/", DeclineSecondChanceView.as_view(), name="decline-offer"),
]
