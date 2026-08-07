from rest_framework import serializers

from listings.models import Listing
from users.models import User
from .models import Appointment, Prescription, VetSlot


class VetPublicSerializer(serializers.ModelSerializer):
    """Public-facing vet card/profile — no PVMC document, no contact
    details beyond what's needed to decide whether to book."""

    full_name = serializers.SerializerMethodField()
    trust_level = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id", "username", "full_name", "specialization", "consultation_fee",
            "location", "profile_picture", "rating_average", "rating_count", "trust_level",
        ]

    def get_full_name(self, obj):
        return obj.get_full_name() or obj.username


class VetSlotSerializer(serializers.ModelSerializer):
    class Meta:
        model = VetSlot
        fields = ["id", "vet", "date", "start_time", "end_time", "is_booked"]
        read_only_fields = ["id", "vet", "is_booked"]


class PrescriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Prescription
        fields = ["id", "diagnosis", "treatment", "recommendations", "pdf_file", "created_at"]
        read_only_fields = fields


class AppointmentSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()
    vet_name = serializers.SerializerMethodField()
    slot_detail = VetSlotSerializer(source="slot", read_only=True)
    prescription = PrescriptionSerializer(read_only=True)
    animal_type_display = serializers.CharField(source="get_animal_type_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Appointment
        fields = [
            "id", "patient", "patient_name", "vet", "vet_name", "slot_detail",
            "listing", "animal_type", "animal_type_display", "reason", "symptom_image",
            "status", "status_display", "consultation_fee", "payment_status",
            "video_room_id", "prescription", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "patient", "vet", "slot_detail", "status", "consultation_fee",
            "payment_status", "video_room_id", "prescription", "created_at", "updated_at",
        ]

    def get_patient_name(self, obj):
        return obj.patient.get_full_name() or obj.patient.username

    def get_vet_name(self, obj):
        return obj.vet.get_full_name() or obj.vet.username


class AppointmentBookSerializer(serializers.Serializer):
    """Input serializer for booking — deliberately separate from
    AppointmentSerializer so the writable surface (slot id, reason, etc.)
    doesn't drift when the read-side model grows more fields later."""

    slot = serializers.PrimaryKeyRelatedField(queryset=VetSlot.objects.filter(is_booked=False))
    reason = serializers.CharField(max_length=2000)
    animal_type = serializers.ChoiceField(choices=[("", "")] + list(Listing.AnimalType.choices), required=False, allow_blank=True)
    listing = serializers.UUIDField(required=False, allow_null=True)
    symptom_image = serializers.ImageField(required=False, allow_null=True)


class PrescriptionCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Prescription
        fields = ["diagnosis", "treatment", "recommendations"]
