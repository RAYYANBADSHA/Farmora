from rest_framework import serializers

from listings.models import Listing
from .models import Review


class ReviewSerializer(serializers.ModelSerializer):
    reviewer_username = serializers.CharField(source="reviewer.username", read_only=True)

    class Meta:
        model = Review
        fields = ["id", "listing", "reviewer", "reviewer_username", "reviewee", "rating", "comment", "created_at"]
        read_only_fields = ["id", "reviewer", "reviewee", "created_at"]


class ReviewCreateSerializer(serializers.ModelSerializer):
    listing = serializers.PrimaryKeyRelatedField(queryset=Listing.objects.all())

    class Meta:
        model = Review
        fields = ["listing", "rating", "comment"]

    def validate(self, attrs):
        request = self.context["request"]
        listing = attrs["listing"]

        # "Review submission is only unlocked after a transaction is marked
        # complete" (spec 6.12). Payments (6.15) isn't built yet, so the
        # real completed-transaction signal this system currently has is:
        # the auction closed, sold, and THIS user is the actual winner.
        if listing.status != Listing.Status.SOLD:
            raise serializers.ValidationError("You can only review a listing after its transaction is complete.")
        if listing.winner_id != request.user.id:
            raise serializers.ValidationError("Only the winning buyer can review this transaction.")
        if Review.objects.filter(listing=listing, reviewer=request.user).exists():
            raise serializers.ValidationError("You've already reviewed this transaction.")

        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        listing = validated_data["listing"]
        return Review.objects.create(
            listing=listing,
            reviewer=request.user,
            reviewee=listing.seller,
            rating=validated_data["rating"],
            comment=validated_data.get("comment", ""),
        )
