from rest_framework import serializers

from .models import FraudAlert


class FraudAlertSerializer(serializers.ModelSerializer):
    bidder_username = serializers.CharField(source="bid.bidder.username", read_only=True)
    bidder_id = serializers.UUIDField(source="bid.bidder.id", read_only=True)
    listing_id = serializers.UUIDField(source="bid.listing.id", read_only=True)
    listing_title = serializers.CharField(source="bid.listing.title", read_only=True)
    bid_amount = serializers.DecimalField(source="bid.amount", max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = FraudAlert
        fields = [
            "id", "bid", "bidder_username", "bidder_id", "listing_id", "listing_title", "bid_amount",
            "anomaly_score", "reasons", "features", "model_version", "is_stub_result",
            "status", "reviewed_by", "reviewed_at", "created_at",
        ]
        read_only_fields = [
            "id", "bid", "anomaly_score", "reasons", "features", "model_version",
            "is_stub_result", "reviewed_by", "reviewed_at", "created_at",
        ]


class FraudAlertReviewSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[FraudAlert.Status.CONFIRMED, FraudAlert.Status.DISMISSED])
