from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from listings.models import Listing
from notifications.models import Notification
from notifications.services import notify
from fraud_detection.features import compute_bid_features, check_ip_velocity
from fraud_detection.ml import get_detector
from fraud_detection.models import FraudAlert
from .models import AutoBid, Bid
from .proxy import next_valid_bid, resolve_auction_state
from .serializers import AutoBidSerializer, BidSerializer, BidCreateSerializer, MyBidSerializer

# Anti-sniping, matching Bring a Trailer's well-established rule exactly:
# a bid placed within the last 2 minutes extends the deadline by 2 more
# minutes (from now, not from the old deadline), so nobody can win by
# bidding with no time left for anyone else to respond. Without this, a
# timed auction structurally rewards whoever has the fastest last-second
# script, not whoever values the animal most — a well-known problem this
# exact fix has solved on every major timed-auction platform.
ANTI_SNIPING_WINDOW = timedelta(minutes=2)
ANTI_SNIPING_EXTENSION = timedelta(minutes=2)

# A bidder needs at least this many bids on a listing before the anomaly
# model's opinion about them is treated as evidence. See _run_fraud_check.
MIN_BIDS_FOR_ML_ALERT = 2


def _apply_anti_sniping(listing):
    """Extends the deadline if this bid landed inside the anti-sniping
    window. Must be called with the listing row locked (see
    BidListCreateView.create), so the closing job can't close the auction
    between the bid being accepted and its extension being saved."""
    if listing.auction_deadline and listing.auction_deadline - timezone.now() < ANTI_SNIPING_WINDOW:
        listing.auction_deadline = timezone.now() + ANTI_SNIPING_EXTENSION
        listing.save(update_fields=["auction_deadline"])
        return True
    return False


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
                "bidder_name": bid.bidder.masked_name,
                "is_auto": bid.is_auto,
                # Whether the hidden reserve is now met — never its amount.
                "reserve_met": (
                    None if bid.listing.reserve_price is None else bid.amount >= bid.listing.reserve_price
                ),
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

    def get_queryset(self):
        return Bid.objects.filter(listing_id=self.kwargs["listing_id"]).select_related("bidder")

    def get_serializer_class(self):
        return BidCreateSerializer if self.request.method == "POST" else BidSerializer

    def create(self, request, *args, **kwargs):
        # Everything from reading the current highest bid to writing the
        # new one happens under a row lock on the listing. Without it, two
        # bids arriving in the same instant both validate against the same
        # "next valid bid", both pass, and both get saved — two bidders at
        # the same price, each told they lead. The lock makes bids on one
        # listing strictly one-at-a-time; bids on different listings don't
        # wait on each other.
        with transaction.atomic():
            listing = get_object_or_404(Listing.objects.select_for_update(), pk=self.kwargs["listing_id"])

            # Whoever was winning before this bid gets an outbid notification.
            previous_highest = listing.bids.order_by("-amount", "created_at").first()

            serializer = BidCreateSerializer(
                data=request.data, context={"request": request, "listing": listing, "view": self}
            )
            serializer.is_valid(raise_exception=True)
            bid = serializer.save()

            # Standing maximums get their chance to respond before anyone is
            # told they are winning. Without this, a bidder would briefly see
            # "you are the highest bidder", then be counter-bid a second later
            # by an automatic bid -- which reads as the platform bidding
            # against them rather than as another buyer's standing order.
            auto_bids = resolve_auction_state(listing)
            final_bid = auto_bids[-1] if auto_bids else bid

            extended = _apply_anti_sniping(listing)

        if previous_highest and previous_highest.bidder_id != final_bid.bidder_id:
            notify(
                user=previous_highest.bidder,
                notification_type=Notification.Type.OUTBID,
                message=f"You've been outbid on '{listing.title}'. New highest bid: Rs. {final_bid.amount:,.0f}.",
                related_listing_id=listing.id,
            )
        if final_bid.bidder_id != bid.bidder_id:
            notify(
                user=bid.bidder,
                notification_type=Notification.Type.OUTBID,
                message=(
                    f"Another buyer's maximum bid on '{listing.title}' is higher than yours. "
                    f"Current highest: Rs. {final_bid.amount:,.0f}."
                ),
                related_listing_id=listing.id,
            )

        # Fraud scoring runs on the human bid only. An automatic bid is the
        # platform executing an instruction it already accepted, so scoring
        # it would flood the admin panel with alerts about our own engine.
        self._run_fraud_check(bid)

        broadcast_bid_update(listing.id, final_bid, listing.auction_deadline, extended)

        return Response(
            {
                "bid": BidSerializer(bid).data,
                "current_highest": BidSerializer(final_bid).data,
                "next_valid_bid": next_valid_bid(listing),
                "auction_deadline": listing.auction_deadline,
                "extended": extended,
            },
            status=201,
        )

    def _run_fraud_check(self, bid: Bid):
        """
        Scope 6.6: runs synchronously, right after the bid is committed —
        same latency reasoning as pricing's auto_predict_price signal
        (small tabular input, no external API call, a few milliseconds
        with a trained model). Two independent layers, matching the
        scope doc's "layered security approach": the ML anomaly score,
        and an IP-velocity rule that fires regardless of what the model
        thinks (an obvious multi-bid burst from one IP is worth flagging
        even if the computed features don't look statistically unusual
        yet — early in the platform's life, before there's enough
        history for the bidder-level features to be meaningful, this
        rule is often the only signal available).

        Never blocks or rejects the bid itself — fraud detection here is
        the same doc's "alert the admin panel", not an automatic ban.
        """
        features = compute_bid_features(bid)
        result = get_detector().score(features)

        ip_reason = check_ip_velocity(bid)
        reasons = list(result.get("reasons", []))
        if ip_reason:
            reasons.append(ip_reason)

        # Cold-start suppression. The model is trained on eBay shill-bidding
        # data where every bidder has history; a brand-new bidder's very
        # first bid on a listing has near-empty behavioural features and
        # scores as anomalous almost every time. Left unguarded, that means
        # an alert on essentially every opening bid -- and an admin queue
        # that is 90% noise is an admin queue nobody reads, which is worse
        # than no fraud detection at all.
        #
        # A rule-based reason (IP velocity) still alerts immediately: rules
        # fire on observed facts, not on a statistical distance from a
        # population this bidder is not yet part of.
        bidder_bid_count = Bid.objects.filter(
            listing=bid.listing, bidder=bid.bidder
        ).count()
        ml_alert_is_credible = bidder_bid_count >= MIN_BIDS_FOR_ML_ALERT

        if (result["is_flagged"] and ml_alert_is_credible) or ip_reason:
            FraudAlert.objects.create(
                bid=bid,
                anomaly_score=result["anomaly_score"],
                reasons=reasons,
                features=features,
                model_version=result["model_version"],
                is_stub_result=result["is_stub_result"],
            )


class AutoBidView(generics.GenericAPIView):
    """
    Set or raise a standing maximum on an auction.

    GET returns only the requesting user's own maximum (or 404). There is
    deliberately no endpoint that lists everyone's maximums, at any
    permission level -- including admin. A maximum is the one piece of
    information that, if leaked, lets a counterparty extract the bidder's
    entire surplus, and an endpoint that exists is an endpoint that can be
    misconfigured.
    """

    serializer_class = AutoBidSerializer
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "bid"

    def get(self, request, listing_id):
        autobid = AutoBid.objects.filter(listing_id=listing_id, bidder=request.user).first()
        if autobid is None:
            return Response({"detail": "No maximum set."}, status=404)
        return Response(AutoBidSerializer(autobid).data)

    def put(self, request, listing_id):
        # Same listing row lock as BidListCreateView.create — a maximum and
        # a manual bid landing together must be resolved one after the other.
        with transaction.atomic():
            listing = get_object_or_404(Listing.objects.select_for_update(), pk=listing_id)
            serializer = AutoBidSerializer(
                data=request.data, context={"request": request, "listing": listing, "view": self}
            )
            serializer.is_valid(raise_exception=True)
            max_amount = serializer.validated_data["max_amount"]

            previous_highest = listing.bids.order_by("-amount", "created_at").first()

            autobid, _ = AutoBid.objects.update_or_create(
                listing=listing,
                bidder=request.user,
                defaults={"max_amount": max_amount, "is_active": True},
            )

            created = resolve_auction_state(listing)
            for placed in created:
                self._run_fraud_check_safe(placed)

            current = listing.bids.order_by("-amount", "created_at").first()
            extended = _apply_anti_sniping(listing) if created else False

        if previous_highest and current and previous_highest.bidder_id != current.bidder_id:
            notify(
                user=previous_highest.bidder,
                notification_type=Notification.Type.OUTBID,
                message=f"You've been outbid on '{listing.title}'. New highest bid: Rs. {current.amount:,.0f}.",
                related_listing_id=listing.id,
            )

        if current:
            broadcast_bid_update(listing.id, current, listing.auction_deadline, extended)

        return Response(
            {
                "autobid": AutoBidSerializer(autobid).data,
                "current_highest": BidSerializer(current).data if current else None,
                "you_are_winning": bool(current and current.bidder_id == request.user.id),
                "next_valid_bid": next_valid_bid(listing),
                "auction_deadline": listing.auction_deadline,
                "extended": extended,
            }
        )

    def _run_fraud_check_safe(self, bid):
        """Automatic bids are not scored (see BidListCreateView.create) --
        this hook exists so the behaviour is explicit rather than an
        omission someone 'fixes' later."""
        return None
