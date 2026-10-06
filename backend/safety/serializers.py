from rest_framework import serializers

from listings.models import Listing
from users.models import User
from .models import Block, ContactMessage, Report


class ReportCreateSerializer(serializers.ModelSerializer):
    listing = serializers.PrimaryKeyRelatedField(queryset=Listing.objects.all(), required=False, allow_null=True)
    reported_user = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True), required=False, allow_null=True
    )

    class Meta:
        model = Report
        fields = ["listing", "reported_user", "reason", "details"]

    def validate(self, attrs):
        reporter = self.context["request"].user
        listing, user = attrs.get("listing"), attrs.get("reported_user")
        if bool(listing) == bool(user):
            raise serializers.ValidationError("Report either a listing or a user.")
        if (listing and listing.seller_id == reporter.id) or (user and user.id == reporter.id):
            raise serializers.ValidationError("You can't report yourself.")

        # One open report per reporter per target — repeat clicks shouldn't
        # stack up in the admin queue.
        target = {"listing": listing} if listing else {"reported_user": user}
        if Report.objects.filter(reporter=reporter, status=Report.Status.OPEN, **target).exists():
            raise serializers.ValidationError("You've already reported this. Our team will review it.")
        return attrs


class ReportAdminSerializer(serializers.ModelSerializer):
    reason_display = serializers.CharField(source="get_reason_display", read_only=True)
    reporter_name = serializers.CharField(source="reporter.public_name", read_only=True)
    reporter_username = serializers.CharField(source="reporter.username", read_only=True)
    listing_title = serializers.CharField(source="listing.title", read_only=True, default=None)
    listing_seller = serializers.UUIDField(source="listing.seller_id", read_only=True, default=None)
    reported_user_name = serializers.CharField(source="reported_user.public_name", read_only=True, default=None)
    # How many open reports the same target has — three people reporting
    # one seller is a very different signal from one.
    open_reports_on_target = serializers.SerializerMethodField()

    class Meta:
        model = Report
        fields = [
            "id", "reporter", "reporter_name", "reporter_username", "listing", "listing_title", "listing_seller",
            "reported_user", "reported_user_name", "reason", "reason_display", "details", "status",
            "resolution_note", "resolved_at", "created_at", "open_reports_on_target",
        ]
        read_only_fields = fields

    def get_open_reports_on_target(self, obj):
        target = {"listing_id": obj.listing_id} if obj.listing_id else {"reported_user_id": obj.reported_user_id}
        return Report.objects.filter(status=Report.Status.OPEN, **target).count()


class ReportResolveSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[Report.Status.ACTIONED, Report.Status.DISMISSED])
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)


class BlockSerializer(serializers.ModelSerializer):
    blocked_name = serializers.CharField(source="blocked.public_name", read_only=True)

    class Meta:
        model = Block
        fields = ["id", "blocked", "blocked_name", "created_at"]
        read_only_fields = ["id", "blocked_name", "created_at"]

    def validate_blocked(self, blocked):
        if blocked == self.context["request"].user:
            raise serializers.ValidationError("You can't block yourself.")
        return blocked


class ContactMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactMessage
        fields = ["name", "email", "topic", "message"]
