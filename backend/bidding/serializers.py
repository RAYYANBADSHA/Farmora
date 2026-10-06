from django.conf import settings
from django.utils import timezone
from rest_framework import serializers

from listings.models import Listing
from .models import AutoBid, Bid
from .proxy import increment_for, next_valid_bid

# See users.User.unpaid_auction_strikes.
MAX_UNPAID_STRIKES = 2


class BidSerializer(serializers.ModelSerializer):
    # Masked (eBay convention) — see User.masked_name.
    bidder_name = serializers.CharField(source="bidder.masked_name", read_only=True)

    class Meta:
        model = Bid
        fields = ["id", "listing", "bidder", "bidder_name", "amount", "is_auto", "created_at"]
        read_only_fields = ["id", "bidder", "created_at"]


class MyBidSerializer(serializers.ModelSerializer):
    """Backs the Buyer Dashboard's bid history — includes just enough about
    the listing to render a row without a second round-trip per bid."""
    listing_id = serializers.UUIDField(source="listing.id", read_only=True)
    listing_title = serializers.CharField(source="listing.title", read_only=True)
    listing_status = serializers.CharField(source="listing.status", read_only=True)
    auction_deadline = serializers.DateTimeField(source="listing.auction_deadline", read_only=True)
    is_winning = serializers.SerializerMethodField()

    class Meta:
        model = Bid
        fields = [
            "id", "amount", "created_at",
            "listing_id", "listing_title", "listing_status", "auction_deadline",
            "is_winning",
        ]

    def get_is_winning(self, obj):
        highest = self.context.get("highest_bids", {}).get(obj.listing_id)
        return highest is not None and highest == obj.id


class BidCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Bid
        fields = ["amount"]

    def validate_amount(self, amount):
        listing: Listing = self.context["listing"]
        user = self.context["request"].user

        if listing.listing_mode != Listing.ListingMode.AUCTION:
            raise serializers.ValidationError("This listing is not an auction.")

        if listing.status != Listing.Status.ACTIVE:
            raise serializers.ValidationError("This auction is not currently active.")

        if listing.auction_deadline and timezone.now() >= listing.auction_deadline:
            raise serializers.ValidationError("This auction has already ended.")

        if listing.seller_id == user.id:
            raise serializers.ValidationError("You cannot bid on your own listing.")
        if user.unpaid_auction_strikes >= MAX_UNPAID_STRIKES:
            raise serializers.ValidationError(
                "Bidding is paused on your account after unpaid auction wins. Contact support to restore it."
            )

        # Bids must clear the published increment for the current price, not
        # merely exceed it by one rupee. A one-rupee raise is technically a
        # higher bid and practically a denial-of-service on the other
        # bidder's attention -- which is exactly why every auction house
        # publishes an increment table. See proxy.increment_for().
        floor = next_valid_bid(listing)
        if amount < floor:
            raise serializers.ValidationError(
                f"Next valid bid is Rs. {floor:,.0f} "
                f"(increment Rs. {increment_for(floor):,.0f})."
            )

        return amount

    def create(self, validated_data):
        listing = self.context["listing"]
        user = self.context["request"].user
        ip_address = _get_client_ip(self.context["request"])
        return Bid.objects.create(listing=listing, bidder=user, ip_address=ip_address, **validated_data)


def _get_client_ip(request):
    # X-Forwarded-For is client-controlled: anyone can send
    # "X-Forwarded-For: 1.2.3.4", so its FIRST entry is whatever the bidder
    # wants it to be — useless for the IP-velocity fraud rule. Only the
    # entries appended by our own proxies can be trusted, so with N proxies
    # in front of the app (NUM_TRUSTED_PROXIES), the real client is the Nth
    # entry from the right. With none configured, X-Forwarded-For is
    # ignored and REMOTE_ADDR (the actual TCP peer) is used.
    trusted = settings.NUM_TRUSTED_PROXIES
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if trusted > 0 and forwarded:
        hops = [hop.strip() for hop in forwarded.split(",") if hop.strip()]
        if len(hops) >= trusted:
            return hops[-trusted]
    return request.META.get("REMOTE_ADDR")


class AutoBidSerializer(serializers.ModelSerializer):
    """A bidder's standing maximum. Only ever returned to its own owner -- a
    visible maximum is a public ceiling, and a seller who could see it could
    shill-bid straight up to one increment below it."""

    class Meta:
        model = AutoBid
        fields = ["id", "listing", "max_amount", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "listing", "is_active", "created_at", "updated_at"]

    def validate_max_amount(self, max_amount):
        listing: Listing = self.context["listing"]
        user = self.context["request"].user

        if listing.listing_mode != Listing.ListingMode.AUCTION:
            raise serializers.ValidationError("This listing is not an auction.")
        if listing.status != Listing.Status.ACTIVE:
            raise serializers.ValidationError("This auction is not currently active.")
        if listing.auction_deadline and timezone.now() >= listing.auction_deadline:
            raise serializers.ValidationError("This auction has already ended.")
        if listing.seller_id == user.id:
            raise serializers.ValidationError("You cannot bid on your own listing.")
        if user.unpaid_auction_strikes >= MAX_UNPAID_STRIKES:
            raise serializers.ValidationError(
                "Bidding is paused on your account after unpaid auction wins. Contact support to restore it."
            )

        floor = next_valid_bid(listing)
        if max_amount < floor:
            raise serializers.ValidationError(
                f"Your maximum must be at least Rs. {floor:,.0f}."
            )

        existing = AutoBid.objects.filter(listing=listing, bidder=user).first()
        if existing and max_amount <= existing.max_amount:
            # Lowering a maximum mid-auction would let a bidder withdraw
            # support they have already publicly committed. Raising is fine.
            raise serializers.ValidationError(
                f"You can only raise your maximum. Current maximum: Rs. {existing.max_amount:,.0f}."
            )

        return max_amount
