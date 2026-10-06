import uuid
from django.conf import settings
from django.db import models

from listings.models import Listing


class Bid(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="bids")
    bidder = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bids")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    # Scope 6.6 explicitly calls for IP-based fraud signals ("rapid
    # consecutive bids from the same IP address" as one layer of a
    # "layered security approach"). Nullable + blank because bids placed
    # before this field existed have no IP on record — fraud_detection's
    # feature computation treats a missing IP as "no signal", not "clean".
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    # True when the platform placed this bid on a bidder's behalf from a
    # standing maximum (see proxy.py). Surfaced in the public bid history —
    # eBay shows the same distinction — because a bid history where half the
    # rows were never consciously placed, and the UI does not say so, reads
    # as the platform faking activity.
    is_auto = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-amount", "created_at"]
        indexes = [models.Index(fields=["listing", "-amount"])]

    def __str__(self):
        return f"Rs. {self.amount} by {self.bidder.username} on {self.listing.title}"


class AutoBid(models.Model):
    """
    A bidder's standing maximum on one listing.

    One row per (listing, bidder): raising your maximum updates the row
    rather than stacking a second one, and lowering it is refused at the
    serializer — a maximum you have already been bid up to cannot be
    retracted without letting bidders pull support out from under a live
    auction.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="autobids")
    bidder = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="autobids")
    max_amount = models.DecimalField(max_digits=12, decimal_places=2)

    # Set False once the ceiling has been passed by someone else. Kept as a
    # row rather than deleted so "you were outbid at your maximum of X" is
    # answerable months later.
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["listing", "bidder"], name="one_autobid_per_bidder_per_listing"),
        ]
        indexes = [models.Index(fields=["listing", "is_active", "-max_amount"])]

    def __str__(self):
        return f"{self.bidder.username} max Rs. {self.max_amount} on {self.listing.title}"


class NonPaymentReport(models.Model):
    """The seller of a won auction reporting that the winner never paid or
    collected. Each report is a strike on the winner (see
    users.User.unpaid_auction_strikes) and lets the seller offer the
    animal to the next-highest bidder instead (second-chance offer)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="non_payment_reports")
    winner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="non_payment_reports")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["listing", "winner"], name="one_non_payment_report_per_winner"),
        ]
