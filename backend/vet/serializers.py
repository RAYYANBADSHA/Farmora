from rest_framework import serializers

from listings.models import Listing
from users.models import User
from .models import Appointment, Prescription, SavedVet, VetSlot


class VetPublicSerializer(serializers.ModelSerializer):
    """Public-facing vet card/profile — no PVMC document, no contact
    details beyond what's needed to decide whether to book."""

    full_name = serializers.SerializerMethodField()
    trust_level = serializers.CharField(read_only=True)
    is_saved = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id", "full_name", "specialization", "consultation_fee",
            "location", "profile_picture", "rating_average", "rating_count", "trust_level",
            "is_saved",
        ]

    def get_full_name(self, obj):
        return obj.public_name

    def get_is_saved(self, obj):
        # Anonymous browsing is supported (spec: no login required to
        # browse) — an anonymous request just never has anything saved.
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return False
        # _saved_vet_ids is set by the view as a single prefetched set, so
        # this doesn't run one query per vet card in a list of 20 vets.
        saved_ids = getattr(request, "_saved_vet_ids", None)
        if saved_ids is not None:
            return obj.id in saved_ids
        return SavedVet.objects.filter(user=request.user, vet=obj).exists()


class VetSlotSerializer(serializers.ModelSerializer):
    class Meta:
        model = VetSlot
        fields = ["id", "vet", "date", "start_time", "end_time", "is_booked"]
        read_only_fields = ["id", "vet", "is_booked"]

    def validate(self, attrs):
        from datetime import datetime

        from django.utils import timezone

        date, start, end = attrs["date"], attrs["start_time"], attrs["end_time"]
        if end <= start:
            raise serializers.ValidationError(
                "End time must be after start time. For a slot after midnight, add it on the next day."
            )
        if timezone.make_aware(datetime.combine(date, start)) <= timezone.now():
            raise serializers.ValidationError("That time has already passed. Pick a future date and time.")
        request = self.context.get("request")
        if request is not None:
            clash = VetSlot.objects.filter(
                vet=request.user, date=date, start_time__lt=end, end_time__gt=start,
            ).first()
            if clash:
                raise serializers.ValidationError(
                    f"This overlaps your {clash.start_time:%H:%M}–{clash.end_time:%H:%M} slot on {clash.date}."
                )
        return attrs


class PrescriptionSerializer(serializers.ModelSerializer):
    # The PDF lives on private storage with no public URL — this only says
    # whether one exists. The file itself is fetched from PrescriptionPdfView.
    has_pdf = serializers.SerializerMethodField()

    class Meta:
        model = Prescription
        fields = ["id", "diagnosis", "treatment", "recommendations", "has_pdf", "created_at"]
        read_only_fields = fields

    def get_has_pdf(self, obj):
        return bool(obj.pdf_file)


class AppointmentSerializer(serializers.ModelSerializer):
    patient_name = serializers.SerializerMethodField()
    vet_name = serializers.SerializerMethodField()
    slot_detail = VetSlotSerializer(source="slot", read_only=True)
    prescription = PrescriptionSerializer(read_only=True)
    animal_type_display = serializers.CharField(source="get_animal_type_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    # Private file, same treatment as PrescriptionSerializer.has_pdf — fetched
    # from AppointmentSymptomImageView, never exposed as a URL.
    has_symptom_image = serializers.SerializerMethodField()

    class Meta:
        model = Appointment
        fields = [
            "id", "patient", "patient_name", "vet", "vet_name", "slot_detail",
            "listing", "animal_type", "animal_type_display", "reason", "has_symptom_image",
            "status", "status_display", "cancel_reason", "consultation_fee", "payment_status",
            "video_room_id", "prescription", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "patient", "vet", "slot_detail", "status", "cancel_reason", "consultation_fee",
            "payment_status", "video_room_id", "prescription", "created_at", "updated_at",
        ]

    def get_has_symptom_image(self, obj):
        return bool(obj.symptom_image)

    def get_patient_name(self, obj):
        return obj.patient.public_name

    def get_vet_name(self, obj):
        return obj.vet.public_name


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


class SavedVetSerializer(serializers.ModelSerializer):
    """Read shape for GET /api/vet/saved/ — nests the full public vet
    card so the frontend doesn't need a second round-trip per saved vet."""

    vet = VetPublicSerializer(read_only=True)

    class Meta:
        model = SavedVet
        fields = ["id", "vet", "created_at"]
        read_only_fields = fields


class SavedVetCreateSerializer(serializers.Serializer):
    vet = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(role=User.Role.VET))
