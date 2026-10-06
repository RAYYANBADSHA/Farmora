from rest_framework import serializers

from listings.models import Listing
from vet.models import Appointment

from .models import FeaturedPlacement, Payment, VetPayout


class FeaturedTierSerializer(serializers.Serializer):
    """The price card the seller picks from. Read-only, served from the
    tier table so the frontend never hardcodes a price."""

    tier = serializers.CharField()
    label = serializers.CharField()
    price = serializers.DecimalField(max_digits=10, decimal_places=2)
    days = serializers.IntegerField()


class FeaturedPaymentCreateSerializer(serializers.Serializer):
    listing = serializers.PrimaryKeyRelatedField(queryset=Listing.objects.all())
    tier = serializers.ChoiceField(choices=FeaturedPlacement.Tier.choices)

    # Note there is no `amount` field. The client says what it wants to buy,
    # never what it intends to pay.

    def validate_listing(self, listing):
        user = self.context["request"].user
        if listing.seller_id != user.id:
            raise serializers.ValidationError("You can only promote your own listing.")
        if listing.status not in (Listing.Status.ACTIVE, Listing.Status.PENDING_REVIEW):
            raise serializers.ValidationError(
                "Only an active or pending listing can be promoted."
            )
        return listing


class ConsultationPaymentCreateSerializer(serializers.Serializer):
    appointment = serializers.PrimaryKeyRelatedField(queryset=Appointment.objects.all())

    def validate_appointment(self, appointment):
        user = self.context["request"].user
        if appointment.patient_id != user.id:
            raise serializers.ValidationError("You can only pay for your own appointment.")
        if appointment.payment_status == Appointment.PaymentStatus.PAID:
            raise serializers.ValidationError("This consultation is already paid.")
        if appointment.status == Appointment.Status.CANCELLED:
            raise serializers.ValidationError("This appointment was cancelled.")
        return appointment


class PaymentSerializer(serializers.ModelSerializer):
    purpose_display = serializers.CharField(source="get_purpose_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    listing_title = serializers.CharField(source="listing.title", read_only=True, default=None)

    class Meta:
        model = Payment
        fields = [
            "id", "reference", "purpose", "purpose_display", "amount", "currency",
            "status", "status_display", "provider", "listing", "listing_title",
            "appointment", "failure_reason", "created_at", "paid_at",
        ]
        read_only_fields = fields


class VetEarningsSerializer(serializers.Serializer):
    """Vet-facing earnings summary — gross billed, platform commission, net
    owed. Shown on the vet dashboard, which previously had an 'earnings'
    heading with nothing behind it."""

    consultations_paid = serializers.IntegerField()
    gross = serializers.DecimalField(max_digits=12, decimal_places=2)
    platform_fees = serializers.DecimalField(max_digits=12, decimal_places=2)
    net_earned = serializers.DecimalField(max_digits=12, decimal_places=2)
    paid_out = serializers.DecimalField(max_digits=12, decimal_places=2)
    balance_owed = serializers.DecimalField(max_digits=12, decimal_places=2)


class AdminPaymentSerializer(PaymentSerializer):
    payer_name = serializers.CharField(source="payer.public_name", read_only=True)
    payer_email = serializers.CharField(source="payer.email", read_only=True)

    class Meta(PaymentSerializer.Meta):
        fields = PaymentSerializer.Meta.fields + [
            "payer", "payer_name", "payer_email", "platform_fee", "payee_amount", "refund_reason",
            "refund_reference", "refunded_at",
        ]
        read_only_fields = fields


class VetPayoutSerializer(serializers.ModelSerializer):
    vet_name = serializers.CharField(source="vet.public_name", read_only=True)

    class Meta:
        model = VetPayout
        fields = ["id", "vet", "vet_name", "amount", "reference", "note", "created_at"]
        read_only_fields = ["id", "vet_name", "created_at"]

    def validate_amount(self, amount):
        if amount <= 0:
            raise serializers.ValidationError("Amount must be positive.")
        return amount

    def validate(self, attrs):
        from .services import vet_balance

        _, _, owed = vet_balance(attrs["vet"])
        if attrs["amount"] > owed:
            raise serializers.ValidationError({"amount": f"That's more than the Rs. {owed:,.2f} this vet is owed."})
        return attrs
