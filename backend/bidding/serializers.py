from django.utils import timezone
from rest_framework import serializers

from listings.models import Listing
from .models import Bid


class BidSerializer(serializers.ModelSerializer):
    bidder_username = serializers.CharField(source="bidder.username", read_only=True)

    class Meta:
        model = Bid
        fields = ["id", "listing", "bidder", "bidder_username", "amount", "created_at"]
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

        current_highest = listing.bids.order_by("-amount").first()
        floor = current_highest.amount if current_highest else listing.starting_price

        if current_highest and amount <= floor:
            raise serializers.ValidationError(f"Your bid must be higher than the current highest bid of Rs. {floor}.")
        if not current_highest and amount < floor:
            raise serializers.ValidationError(f"Your bid must be at least the starting price of Rs. {floor}.")

        return amount

    def create(self, validated_data):
        listing = self.context["listing"]
        user = self.context["request"].user
        return Bid.objects.create(listing=listing, bidder=user, **validated_data)
