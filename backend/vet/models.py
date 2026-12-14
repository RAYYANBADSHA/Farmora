import uuid
from django.conf import settings
from django.db import models

from listings.models import Listing
from users.storage import private_media_storage


class VetSlot(models.Model):
    """
    A single bookable time slot a vet has published. Deliberately simple
    (date + start/end time, not a recurring-availability rule engine) —
    per the scope doc's constraint that Vet-on-Demand's usefulness depends
    on vets actually publishing availability; a simple slot list is what a
    vet will actually keep up to date.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    vet = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="vet_slots",
        limit_choices_to={"role": "VET"},
    )
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    is_booked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "start_time"]
        constraints = [
            models.UniqueConstraint(fields=["vet", "date", "start_time"], name="one_slot_per_vet_per_start_time")
        ]
        indexes = [models.Index(fields=["vet", "date", "is_booked"])]

    def __str__(self):
        return f"{self.vet.username}: {self.date} {self.start_time}-{self.end_time}"


class Appointment(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending vet confirmation"
        CONFIRMED = "CONFIRMED", "Confirmed"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"
        NO_SHOW = "NO_SHOW", "No show"

    class PaymentStatus(models.TextChoices):
        UNPAID = "UNPAID", "Unpaid"
        PAID = "PAID", "Paid"
        REFUND_PENDING = "REFUND_PENDING", "Refund pending"
        REFUNDED = "REFUNDED", "Refunded"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="vet_appointments")
    vet = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="consultations",
        limit_choices_to={"role": "VET"},
    )
    slot = models.OneToOneField(VetSlot, on_delete=models.PROTECT, related_name="appointment")

    # Optional context so a vet reviewing the request has the same picture
    # the scope doc describes (6.10: "Review AI disease detection reports",
    # "Share disease detection reports"). listing/diet_plan link back to
    # existing records; symptom_image + reason cover the case where someone
    # is booking cold, with no listing or prior AI report at all.
    listing = models.ForeignKey(Listing, on_delete=models.SET_NULL, null=True, blank=True, related_name="vet_appointments")
    animal_type = models.CharField(max_length=10, choices=Listing.AnimalType.choices, blank=True)
    reason = models.TextField(max_length=2000)
    # Private storage: a photo of someone's sick animal is part of a
    # medical record, so it is only served through the participant-checked
    # AppointmentSymptomImageView, never from a public /media/ URL.
    symptom_image = models.ImageField(
        upload_to="vet/symptoms/", storage=private_media_storage, null=True, blank=True
    )

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    consultation_fee = models.DecimalField(max_digits=10, decimal_places=2)
    payment_status = models.CharField(max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID)

    # Set when either party cancels (including a vet declining a PENDING
    # request, which uses the same "cancel" action) — so the other party
    # sees *why*, not just that it happened. Optional: a quick cancel
    # shouldn't be blocked on writing an essay.
    cancel_reason = models.CharField(max_length=500, blank=True)

    # Video: provider-agnostic. See video.py — swap the provider behind
    # get_video_provider() for a real Agora/Daily integration later without
    # touching this model or the booking flow.
    video_room_id = models.CharField(max_length=255, blank=True)
    # Set once the pre-consultation reminder has gone out (see
    # send_appointment_reminders), so it's sent exactly once.
    reminder_sent_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["patient", "status"]),
            models.Index(fields=["vet", "status"]),
        ]

    def __str__(self):
        return f"{self.patient.username} with Dr. {self.vet.username} ({self.status})"

    @property
    def scheduled_at(self):
        return f"{self.slot.date} {self.slot.start_time}"

    @property
    def starts_at(self):
        """The slot's start as an aware datetime (slots are entered in
        Pakistan time, settings.TIME_ZONE)."""
        from datetime import datetime

        from django.utils import timezone
        return timezone.make_aware(datetime.combine(self.slot.date, self.slot.start_time))

    @property
    def ends_at(self):
        """The slot's end as an aware datetime; a slot that crosses
        midnight ends on the following day."""
        from datetime import datetime, timedelta

        from django.utils import timezone
        end = timezone.make_aware(datetime.combine(self.slot.date, self.slot.end_time))
        if end <= self.starts_at:
            end += timedelta(days=1)
        return end


class Prescription(models.Model):
    """
    Issued by the vet after a COMPLETED consultation. Rendered to a
    downloadable PDF via ReportLab (see pdf.py) per the scope doc's tooling
    choice ("Auto-generates downloadable PDF prescriptions").
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    appointment = models.OneToOneField(Appointment, on_delete=models.CASCADE, related_name="prescription")
    vet = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="issued_prescriptions")

    diagnosis = models.TextField(max_length=2000)
    treatment = models.TextField(max_length=2000)
    recommendations = models.TextField(max_length=2000, blank=True)
    # Private storage — served only to the appointment's patient and vet
    # through PrescriptionPdfView (see symptom_image above for why).
    pdf_file = models.FileField(
        upload_to="prescriptions/", storage=private_media_storage, null=True, blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Prescription for {self.appointment.patient.username} by Dr. {self.vet.username}"


class SavedVet(models.Model):
    """
    A bookmark — "save this vet for later" — from the VetDirectory/
    VetProfile research pattern (Practo users specifically wanted to save
    a vet profile without booking immediately). Deliberately its own
    table rather than a field on User: a save has its own timestamp and
    can be queried/paginated independently as the list grows.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_vets")
    vet = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_by",
        limit_choices_to={"role": "VET"},
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "vet"], name="one_save_per_user_per_vet")
        ]

    def __str__(self):
        return f"{self.user.username} saved Dr. {self.vet.username}"
