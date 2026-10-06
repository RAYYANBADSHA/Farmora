"""
When an auction winner doesn't pay — the non-paying-winner process.

eBay's answer to the same problem, adapted: the seller reports the no-show
(a strike on the winner; repeat offenders lose bidding, see
MAX_UNPAID_STRIKES), the sale is cancelled, and the seller may offer the
animal to the next-highest bidder at that bidder's own highest bid — a
"second-chance offer". The runner-up can decline at no cost to them,
since they never won anything.
"""

from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from listings.models import Listing
from listings.serializers import ListingDetailSerializer
from notifications.models import Notification
from notifications.services import notify
from users.models import User
from .models import NonPaymentReport

# How long after an auction closes the seller can still report a no-show.
REPORT_WINDOW = timedelta(days=14)


def runner_up_bid(listing):
    """Highest bid from someone who hasn't already been reported as a
    no-show on this listing (and isn't the current winner)."""
    excluded = set(NonPaymentReport.objects.filter(listing=listing).values_list("winner_id", flat=True))
    if listing.winner_id:
        excluded.add(listing.winner_id)
    return (
        listing.bids.exclude(bidder_id__in=excluded)
        .filter(bidder__is_active=True)
        .select_related("bidder")
        .order_by("-amount", "created_at")
        .first()
    )


def _seller_auction(request, pk):
    listing = get_object_or_404(Listing.objects.select_for_update(), pk=pk, listing_mode=Listing.ListingMode.AUCTION)
    if listing.seller_id != request.user.id:
        from django.http import Http404
        raise Http404
    return listing


def _detail(listing, request):
    data = ListingDetailSerializer(listing, context={"request": request}).data
    runner = runner_up_bid(listing) if listing.status == Listing.Status.CLOSED else None
    data["runner_up"] = (
        {"name": runner.bidder.masked_name, "amount": str(runner.amount)} if runner else None
    )
    return data


class WinnerNoShowView(APIView):
    """POST /api/listings/<id>/winner-no-show/ — seller reports the winner
    never paid or collected."""
    permission_classes = [permissions.IsAuthenticated]

    @transaction.atomic
    def post(self, request, pk):
        listing = _seller_auction(request, pk)
        if listing.status != Listing.Status.SOLD or not listing.winner_id:
            return Response({"detail": "Only a won auction can be reported."}, status=400)
        if listing.sold_at and timezone.now() - listing.sold_at > REPORT_WINDOW:
            return Response({"detail": "This can only be reported within 14 days of the auction ending."}, status=400)

        winner = listing.winner
        NonPaymentReport.objects.create(listing=listing, winner=winner)
        User.objects.filter(pk=winner.pk).update(unpaid_auction_strikes=F("unpaid_auction_strikes") + 1)

        listing.status = Listing.Status.CLOSED
        listing.winner = None
        listing.sold_price = None
        listing.save(update_fields=["status", "winner", "sold_price"])

        notify(
            user=winner,
            notification_type=Notification.Type.AUCTION_ENDED_NO_WINNER,
            message=(
                f"The seller reported that you didn't complete the purchase of '{listing.title}'. "
                f"Repeated unpaid wins pause your bidding."
            )[:255],
            related_listing_id=listing.id,
        )
        return Response(_detail(listing, request))


class SecondChanceOfferView(APIView):
    """POST /api/listings/<id>/second-chance/ — after a no-show, offer the
    animal to the runner-up at their highest bid."""
    permission_classes = [permissions.IsAuthenticated]

    @transaction.atomic
    def post(self, request, pk):
        listing = _seller_auction(request, pk)
        if listing.status != Listing.Status.CLOSED or not NonPaymentReport.objects.filter(listing=listing).exists():
            return Response({"detail": "A second-chance offer is only possible after reporting a no-show winner."}, status=400)
        runner = runner_up_bid(listing)
        if runner is None:
            return Response({"detail": "There's no other bidder to offer this animal to."}, status=400)

        listing.status = Listing.Status.SOLD
        listing.winner = runner.bidder
        listing.sold_price = runner.amount
        listing.sold_at = timezone.now()
        listing.save(update_fields=["status", "winner", "sold_price", "sold_at"])

        notify(
            user=runner.bidder,
            notification_type=Notification.Type.AUCTION_WON,
            message=(
                f"Second chance: the seller is offering you '{listing.title}' at your highest bid of "
                f"Rs. {runner.amount:,.0f}. Contact them to complete, or decline on the listing page."
            )[:255],
            related_listing_id=listing.id,
        )
        return Response(_detail(listing, request))


class DeclineSecondChanceView(APIView):
    """POST /api/listings/<id>/decline-offer/ — the runner-up turns down a
    second-chance offer. No strike: they never won the auction."""
    permission_classes = [permissions.IsAuthenticated]

    @transaction.atomic
    def post(self, request, pk):
        listing = get_object_or_404(Listing.objects.select_for_update(), pk=pk, winner=request.user)
        if not NonPaymentReport.objects.filter(listing=listing).exists():
            return Response({"detail": "Only a second-chance offer can be declined."}, status=400)

        listing.status = Listing.Status.CLOSED
        listing.winner = None
        listing.sold_price = None
        listing.save(update_fields=["status", "winner", "sold_price"])
        notify(
            user=listing.seller,
            notification_type=Notification.Type.AUCTION_ENDED_NO_WINNER,
            message=f"{request.user.masked_name} declined your second-chance offer for '{listing.title}'."[:255],
            related_listing_id=listing.id,
        )
        return Response(status=204)
