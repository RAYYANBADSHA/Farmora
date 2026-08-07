from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from listings.models import Listing
from notifications.models import Notification
from notifications.services import notify
from .models import Bid
from .serializers import BidSerializer, BidCreateSerializer, MyBidSerializer

# Anti-sniping, matching Bring a Trailer's well-established rule exactly:
# a bid placed within the last 2 minutes extends the deadline by 2 more
# minutes (from now, not from the old deadline), so nobody can win by
# bidding with no time left for anyone else to respond. Without this, a
# timed auction structurally rewards whoever has the fastest last-second
# script, not whoever values the animal most — a well-known problem this
# exact fix has solved on every major timed-auction platform.
ANTI_SNIPING_WINDOW = timedelta(minutes=2)
ANTI_SNIPING_EXTENSION = timedelta(minutes=2)


def broadcast_bid_update(listing_id, bid, auction_deadline, extended):
    """Push the new highest bid to everyone watching this auction's detail page."""
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    async_to_sync(channel_layer.group_send)(
        f"auction_{listing_id}",
        {
            "type": "bid.update",
            "data": {
                "event": "NEW_BID",
                "listing_id": str(listing_id),
                "amount": str(bid.amount),
                "bidder_username": bid.bidder.username,
                "created_at": bid.created_at.isoformat(),
                "auction_deadline": auction_deadline.isoformat(),
                "extended": extended,
            },
        },
    )


class MyBidsView(generics.ListAPIView):
    """A buyer's own bid history across every listing they've bid on,
    including whether each bid is currently the winning one. Backs the
    Buyer Dashboard."""
    serializer_class = MyBidSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            Bid.objects.filter(bidder=self.request.user)
            .select_related("listing")
            .order_by("-created_at")
        )

    def get_serializer_context(self):
        context = super().get_serializer_context()
        bids = list(self.get_queryset())
        listing_ids = {b.listing_id for b in bids}

        # One extra query (not one per bid) to find the current highest bid
        # per listing this user has participated in, so the serializer can
        # flag "is_winning" without N+1 queries.
        all_relevant_bids = (
            Bid.objects.filter(listing_id__in=listing_ids)
            .order_by("listing_id", "-amount", "created_at")
        )
        highest_bids = {}
        for bid in all_relevant_bids:
            if bid.listing_id not in highest_bids:
                highest_bids[bid.listing_id] = bid.id

        context["highest_bids"] = highest_bids
        return context


class BidListCreateView(generics.ListCreateAPIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "bid"

    def get_permissions(self):
        # Bid history is public ("full bid history ... for transparency"
        # per spec) — only placing a bid requires login. Previously this
        # required auth for GET too, which broke viewing ANY listing detail
        # page while logged out, since the frontend fetches listing + bid
        # history together.
        if self.request.method == "POST":
            return [permissions.IsAuthenticated()]
        return [permissions.AllowAny()]

    def get_listing(self):
        return get_object_or_404(Listing, pk=self.kwargs["listing_id"])

    def get_queryset(self):
        return Bid.objects.filter(listing_id=self.kwargs["listing_id"]).select_related("bidder")

    def get_serializer_class(self):
        return BidCreateSerializer if self.request.method == "POST" else BidSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.request.method == "POST":
            context["listing"] = self.get_listing()
        return context

    def create(self, request, *args, **kwargs):
        listing = self.get_listing()

        # Whoever was winning before this bid gets an outbid notification.
        previous_highest = listing.bids.order_by("-amount").first()

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        bid = serializer.save()

        if previous_highest and previous_highest.bidder_id != bid.bidder_id:
            notify(
                user=previous_highest.bidder,
                notification_type=Notification.Type.OUTBID,
                message=f"You've been outbid on '{listing.title}'. New highest bid: Rs. {bid.amount}.",
                related_listing_id=listing.id,
            )

        extended = False
        if listing.auction_deadline and listing.auction_deadline - timezone.now() < ANTI_SNIPING_WINDOW:
            listing.auction_deadline = timezone.now() + ANTI_SNIPING_EXTENSION
            listing.save(update_fields=["auction_deadline"])
            extended = True

        broadcast_bid_update(listing.id, bid, listing.auction_deadline, extended)

        return Response(BidSerializer(bid).data, status=201)
