from rest_framework import serializers

from listings.models import Listing
from vet.models import Appointment
from .models import Review


class ReviewSerializer(serializers.ModelSerializer):
    reviewer_name = serializers.CharField(source="reviewer.public_name", read_only=True)
    reviewee_role_display = serializers.CharField(source="get_reviewee_role_display", read_only=True)
    listing_title = serializers.CharField(source="listing.title", read_only=True, default=None)
    reviewee_name = serializers.CharField(source="reviewee.public_name", read_only=True)

    class Meta:
        model = Review
        fields = [
            "id", "listing", "listing_title", "appointment", "reviewer", "reviewer_name", "reviewee", "reviewee_name",
            "reviewee_role", "reviewee_role_display", "rating", "comment", "reply", "replied_at", "created_at",
        ]
        read_only_fields = fields


def counterpart_for_listing(listing, user):
    """(reviewee, role) for `user` reviewing this sale, or None if they
    weren't one of its two parties."""
    if listing.winner_id == user.id:
        return listing.seller, Review.RevieweeRole.SELLER
    if listing.seller_id == user.id and listing.winner_id:
        return listing.winner, Review.RevieweeRole.BUYER
    return None


class ReviewCreateSerializer(serializers.Serializer):
    listing = serializers.PrimaryKeyRelatedField(queryset=Listing.objects.all(), required=False, allow_null=True)
    appointment = serializers.PrimaryKeyRelatedField(queryset=Appointment.objects.all(), required=False, allow_null=True)
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(max_length=1000, required=False, allow_blank=True)

    def validate(self, attrs):
        user = self.context["request"].user
        listing, appointment = attrs.get("listing"), attrs.get("appointment")
        if bool(listing) == bool(appointment):
            raise serializers.ValidationError("Review either a sale or a consultation.")

        if listing:
            # Reviews unlock only once a sale is recorded with a known buyer
            # — an auction won, or a fixed-price listing marked sold to
            # someone who messaged about it.
            if listing.status != Listing.Status.SOLD:
                raise serializers.ValidationError("You can only review a listing after its transaction is complete.")
            match = counterpart_for_listing(listing, user)
            if match is None:
                raise serializers.ValidationError("Only the buyer and seller of this sale can review it.")
            attrs["reviewee"], attrs["reviewee_role"] = match
            if Review.objects.filter(listing=listing, reviewer=user).exists():
                raise serializers.ValidationError("You've already reviewed this transaction.")
        else:
            if appointment.patient_id != user.id:
                raise serializers.ValidationError("Only the patient can review this consultation.")
            if appointment.status != Appointment.Status.COMPLETED:
                raise serializers.ValidationError("You can review a consultation once it's completed.")
            attrs["reviewee"], attrs["reviewee_role"] = appointment.vet, Review.RevieweeRole.VET
            if Review.objects.filter(appointment=appointment, reviewer=user).exists():
                raise serializers.ValidationError("You've already reviewed this consultation.")
        return attrs

    def create(self, validated_data):
        return Review.objects.create(reviewer=self.context["request"].user, **validated_data)


class ReviewReplySerializer(serializers.Serializer):
    reply = serializers.CharField(max_length=1000)
