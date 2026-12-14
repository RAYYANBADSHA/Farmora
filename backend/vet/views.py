from datetime import datetime, timedelta

from django.db import transaction
from django.http import FileResponse, Http404
from django.utils import timezone
from rest_framework import generics, permissions, filters
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from django_filters.rest_framework import DjangoFilterBackend

from notifications.models import Notification
from notifications.services import notify
from users.models import User
from .models import Appointment, Prescription, SavedVet, VetSlot
from .pdf import render_prescription_pdf
from .serializers import (
    AppointmentBookSerializer,
    AppointmentSerializer,
    PrescriptionCreateSerializer,
    PrescriptionSerializer,
    SavedVetCreateSerializer,
    SavedVetSerializer,
    VetPublicSerializer,
    VetSlotSerializer,
)
from .video import ROOM_GRACE_AFTER_END, VideoProviderError, get_video_provider
from payments.services import request_consultation_refund

# Patients get their fee back if they cancel at least this long before the
# consultation starts (vets cancelling always refunds).
REFUND_NOTICE = timedelta(hours=2)


class IsVerifiedVet(permissions.BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.role == User.Role.VET and u.pvmc_verified)


# ---------------------------------------------------------------------------
# Public: browse vets and their availability — no login required (spec:
# "anyone can view and browse; login only required to book").
# ---------------------------------------------------------------------------

class VetListView(generics.ListAPIView):
    """GET /api/vet/vets/ — public directory of verified, active vets."""

    serializer_class = VetPublicSerializer
    permission_classes = [permissions.AllowAny]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["specialization", "location", "username", "first_name", "last_name"]
    ordering_fields = ["consultation_fee", "rating_average"]

    def get_queryset(self):
        # Default to best-rated first rather than undefined DB order — also
        # resolves Django's UnorderedObjectListWarning under pagination.
        return User.objects.filter(
            role=User.Role.VET, pvmc_verified=True, is_active=True, is_suspended=False
        ).order_by("-rating_average", "-rating_count")

    def list(self, request, *args, **kwargs):
        self._attach_saved_ids(request)
        return super().list(request, *args, **kwargs)

    def _attach_saved_ids(self, request):
        # One query for the whole page of results instead of one per vet
        # card — see VetPublicSerializer.get_is_saved.
        if request.user.is_authenticated:
            request._saved_vet_ids = set(
                SavedVet.objects.filter(user=request.user).values_list("vet_id", flat=True)
            )


class VetDetailView(generics.RetrieveAPIView):
    serializer_class = VetPublicSerializer
    permission_classes = [permissions.AllowAny]
    queryset = User.objects.filter(role=User.Role.VET, pvmc_verified=True, is_active=True, is_suspended=False)


class VetSlotsPublicView(generics.ListAPIView):
    """GET /api/vet/vets/<vet_id>/slots/ — that vet's open, future slots."""

    serializer_class = VetSlotSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        # Today's slots only while they haven't ended yet.
        from django.db.models import Q
        now = timezone.localtime()
        return VetSlot.objects.filter(vet_id=self.kwargs["vet_id"], is_booked=False).filter(
            Q(date__gt=now.date()) | Q(date=now.date(), end_time__gt=now.time())
        )


# ---------------------------------------------------------------------------
# Vet-only: manage own availability
# ---------------------------------------------------------------------------

class MyVetSlotsView(generics.ListCreateAPIView):
    """GET/POST /api/vet/my-slots/ — a verified vet manages their own
    published slots (including already-booked ones, for their own view)."""

    serializer_class = VetSlotSerializer
    permission_classes = [IsVerifiedVet]

    def get_queryset(self):
        return VetSlot.objects.filter(vet=self.request.user)

    def perform_create(self, serializer):
        serializer.save(vet=self.request.user)


class VetSlotDeleteView(generics.DestroyAPIView):
    serializer_class = VetSlotSerializer
    permission_classes = [IsVerifiedVet]

    def get_queryset(self):
        # Only your own, and only if nobody's booked it yet — pulling an
        # already-booked slot out from under a confirmed patient isn't a
        # "delete", it's a cancellation that needs the appointment-cancel
        # flow (which notifies the patient) instead.
        return VetSlot.objects.filter(vet=self.request.user, is_booked=False)


# ---------------------------------------------------------------------------
# Booking
# ---------------------------------------------------------------------------

class AppointmentBookView(APIView):
    """POST /api/vet/appointments/book/ — any authenticated user books an
    open slot. Fee is copied from the vet's current consultation_fee at
    booking time so a later fee change doesn't retroactively affect
    pending/confirmed appointments."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = AppointmentBookSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        if data["slot"].vet_id == request.user.id:
            raise PermissionDenied("You can't book your own availability.")

        listing = None
        if data.get("listing"):
            from listings.models import Listing
            listing = Listing.objects.filter(id=data["listing"]).first()

        # Lock the slot row so two people booking it at the same moment
        # can't both succeed: the second waits, then sees it's taken.
        with transaction.atomic():
            slot = VetSlot.objects.select_for_update().select_related("vet").get(pk=data["slot"].pk)
            if slot.is_booked:
                raise ValidationError({"slot": "This slot has just been booked by someone else. Please pick another."})
            slot_end = timezone.make_aware(datetime.combine(slot.date, slot.end_time))
            if slot_end <= timezone.now():
                raise ValidationError({"slot": "This slot has already ended. Please pick another time."})

            appointment = Appointment.objects.create(
                patient=request.user,
                vet=slot.vet,
                slot=slot,
                listing=listing,
                animal_type=data.get("animal_type", ""),
                reason=data["reason"],
                symptom_image=data.get("symptom_image"),
                consultation_fee=slot.vet.consultation_fee or 0,
            )
            slot.is_booked = True
            slot.save(update_fields=["is_booked"])

        notify(
            user=slot.vet,
            notification_type=Notification.Type.VET_BOOKING,
            message=f"New consultation request from {request.user.public_name} for {slot.date} {slot.start_time}.",
        )

        return Response(AppointmentSerializer(appointment).data, status=201)


# ---------------------------------------------------------------------------
# Appointment lists & lifecycle
# ---------------------------------------------------------------------------

class MyAppointmentsView(generics.ListAPIView):
    """GET /api/vet/appointments/mine/ — appointments where the current
    user is the patient."""

    serializer_class = AppointmentSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["status"]

    def get_queryset(self):
        return Appointment.objects.filter(patient=self.request.user).select_related("slot", "vet", "patient")


class VetConsultationsView(generics.ListAPIView):
    """GET /api/vet/appointments/queue/ — a vet's own consultation queue."""

    serializer_class = AppointmentSerializer
    permission_classes = [IsVerifiedVet]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["status"]

    def get_queryset(self):
        return Appointment.objects.filter(vet=self.request.user).select_related("slot", "vet", "patient")


class AppointmentDetailView(generics.RetrieveAPIView):
    serializer_class = AppointmentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        u = self.request.user
        from django.db.models import Q
        return Appointment.objects.filter(Q(patient=u) | Q(vet=u)).select_related("slot", "vet", "patient")


class AppointmentActionView(APIView):
    """
    POST /api/vet/appointments/<id>/action/  {"action": "confirm|cancel|complete"}

    - confirm: vet only, PENDING -> CONFIRMED (also provisions the video room)
    - cancel: vet or patient, PENDING/CONFIRMED -> CANCELLED (frees the slot)
    - complete: vet only, CONFIRMED -> COMPLETED
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        from django.db.models import Q
        appointment = generics.get_object_or_404(
            Appointment.objects.select_related("slot", "vet", "patient"),
            Q(patient=request.user) | Q(vet=request.user), pk=pk,
        )
        action = request.data.get("action")
        is_vet = appointment.vet_id == request.user.id
        is_patient = appointment.patient_id == request.user.id

        if action == "confirm":
            if not is_vet:
                raise PermissionDenied("Only the vet can confirm an appointment.")
            if appointment.status != Appointment.Status.PENDING:
                raise ValidationError({"action": "Only a pending appointment can be confirmed."})
            appointment.status = Appointment.Status.CONFIRMED
            # A video-service hiccup must not block confirming — the room is
            # (re)created on first join instead (see VideoRoomView).
            try:
                appointment.video_room_id = get_video_provider().create_room(appointment)["room_id"]
            except VideoProviderError:
                appointment.video_room_id = ""
            appointment.save(update_fields=["status", "video_room_id"])
            notify(
                user=appointment.patient, notification_type=Notification.Type.VET_BOOKING,
                message=f"Dr. {appointment.vet.public_name} confirmed your consultation for {appointment.slot.date}.",
            )

        elif action == "cancel":
            if not (is_vet or is_patient):
                raise PermissionDenied()
            if appointment.status not in (Appointment.Status.PENDING, Appointment.Status.CONFIRMED):
                raise ValidationError({"action": "This appointment can no longer be cancelled."})
            was_pending = appointment.status == Appointment.Status.PENDING
            reason = (request.data.get("reason") or "").strip()[:500]
            with transaction.atomic():
                appointment.status = Appointment.Status.CANCELLED
                appointment.cancel_reason = reason
                appointment.save(update_fields=["status", "cancel_reason"])
                appointment.slot.is_booked = False
                appointment.slot.save(update_fields=["is_booked"])

                # Refund policy: always when the vet cancels; when the
                # patient cancels, only with at least REFUND_NOTICE to spare
                # — a last-minute no-show still cost the vet that slot.
                refund_note = ""
                if appointment.payment_status == Appointment.PaymentStatus.PAID:
                    in_time = appointment.starts_at - timezone.now() >= REFUND_NOTICE
                    if is_vet or in_time:
                        request_consultation_refund(appointment, f"Cancelled by {'vet' if is_vet else 'patient'}")
                        refund_note = " The consultation fee will be refunded."
                    else:
                        refund_note = " Cancelled less than 2 hours before the start, so the fee isn't refunded."

            other_party = appointment.vet if is_patient else appointment.patient
            verb = "declined" if (is_vet and was_pending) else "cancelled"
            base_message = f"The consultation on {appointment.slot.date} was {verb} by {request.user.public_name}."
            notify(
                user=other_party, notification_type=Notification.Type.VET_BOOKING,
                message=(f"{base_message} Reason: {reason}" if reason else base_message)[:255],
            )
            if refund_note and is_patient:
                notify(
                    user=appointment.patient, notification_type=Notification.Type.VET_BOOKING,
                    message=f"Your consultation on {appointment.slot.date} is cancelled.{refund_note}"[:255],
                )

        elif action == "complete":
            if not is_vet:
                raise PermissionDenied("Only the vet can mark a consultation complete.")
            if appointment.status != Appointment.Status.CONFIRMED:
                raise ValidationError({"action": "Only a confirmed appointment can be completed."})
            appointment.status = Appointment.Status.COMPLETED
            appointment.save(update_fields=["status"])
            notify(
                user=appointment.patient, notification_type=Notification.Type.VET_BOOKING,
                message=f"Your consultation with Dr. {appointment.vet.public_name} is complete. Check for a prescription.",
            )

        else:
            raise ValidationError({"action": "Must be one of: confirm, cancel, complete."})

        return Response(AppointmentSerializer(appointment).data)


# Payment: consultation fees are paid through the payments app
# (POST /api/payments/consultation/checkout/). Appointment.payment_status
# only flips to PAID from the gateway's signed callback, in
# payments.services.settle_payment — there is deliberately no endpoint
# here that marks an appointment paid.


# ---------------------------------------------------------------------------
# Private medical files — served only to the appointment's two participants
# ---------------------------------------------------------------------------

def _participant_appointment(request, pk):
    """404 (not 403) for anyone who isn't the patient or the vet, so the
    endpoint doesn't confirm whether an appointment id exists."""
    from django.db.models import Q
    return generics.get_object_or_404(
        Appointment, Q(patient=request.user) | Q(vet=request.user), pk=pk,
    )


class PrescriptionPdfView(APIView):
    """GET /api/vet/appointments/<id>/prescription/pdf/"""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        appointment = _participant_appointment(request, pk)
        prescription = getattr(appointment, "prescription", None)
        if prescription is None or not prescription.pdf_file:
            raise Http404
        return FileResponse(
            prescription.pdf_file.open("rb"),
            filename=prescription.pdf_file.name.split("/")[-1],
            content_type="application/pdf",
        )


class AppointmentSymptomImageView(APIView):
    """GET /api/vet/appointments/<id>/symptom-image/"""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        appointment = _participant_appointment(request, pk)
        if not appointment.symptom_image:
            raise Http404
        return FileResponse(
            appointment.symptom_image.open("rb"),
            filename=appointment.symptom_image.name.split("/")[-1],
        )


# ---------------------------------------------------------------------------
# Video room access
# ---------------------------------------------------------------------------

class VideoRoomView(APIView):
    """GET /api/vet/appointments/<id>/room/ — join info, gated to the two
    participants and to CONFIRMED + PAID appointments only."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        from django.db.models import Q
        appointment = generics.get_object_or_404(
            Appointment, Q(patient=request.user) | Q(vet=request.user), pk=pk,
        )
        if appointment.status != Appointment.Status.CONFIRMED:
            raise ValidationError({"detail": "This consultation isn't confirmed yet."})
        if appointment.payment_status != Appointment.PaymentStatus.PAID:
            raise ValidationError({"detail": "Payment is required before joining the consultation."})
        if timezone.now() > appointment.ends_at + ROOM_GRACE_AFTER_END:
            raise ValidationError({"detail": "This consultation's time slot has ended, so its video room is closed."})
        provider = get_video_provider()
        try:
            if not provider.owns_room(appointment.video_room_id):
                appointment.video_room_id = provider.create_room(appointment)["room_id"]
                appointment.save(update_fields=["video_room_id"])
            return Response(provider.get_join_token(appointment, request.user))
        except VideoProviderError:
            return Response(
                {"detail": "The video service isn't responding right now. Please try again in a minute."},
                status=503,
            )


# ---------------------------------------------------------------------------
# Prescriptions
# ---------------------------------------------------------------------------

class PrescriptionCreateView(APIView):
    """POST /api/vet/appointments/<id>/prescription/ — vet issues a
    prescription for their own COMPLETED appointment; generates the PDF
    immediately."""

    permission_classes = [IsVerifiedVet]

    def post(self, request, pk):
        appointment = generics.get_object_or_404(Appointment, pk=pk, vet=request.user)
        if appointment.status != Appointment.Status.COMPLETED:
            raise ValidationError({"detail": "The consultation must be marked complete before issuing a prescription."})
        if hasattr(appointment, "prescription"):
            raise ValidationError({"detail": "A prescription already exists for this consultation."})

        serializer = PrescriptionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        prescription = Prescription.objects.create(appointment=appointment, vet=request.user, **serializer.validated_data)
        prescription.pdf_file = render_prescription_pdf(prescription)
        prescription.save(update_fields=["pdf_file"])

        notify(
            user=appointment.patient, notification_type=Notification.Type.VET_BOOKING,
            message=f"Dr. {request.user.public_name} issued a prescription. Download it from your appointment.",
        )

        return Response(PrescriptionSerializer(prescription).data, status=201)


# ---------------------------------------------------------------------------
# Saved vets — "save for later" bookmark, see SavedVet model docstring.
# ---------------------------------------------------------------------------

class SavedVetListView(generics.ListCreateAPIView):
    """GET /api/vet/saved/ — my saved vets.
    POST /api/vet/saved/ {"vet": <id>} — save one."""

    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return SavedVet.objects.filter(user=self.request.user).select_related("vet")

    def get_serializer_class(self):
        return SavedVetCreateSerializer if self.request.method == "POST" else SavedVetSerializer

    def create(self, request, *args, **kwargs):
        serializer = SavedVetCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        saved, _ = SavedVet.objects.get_or_create(user=request.user, vet=serializer.validated_data["vet"])
        return Response(SavedVetSerializer(saved).data, status=201)


class SavedVetDeleteView(APIView):
    """DELETE /api/vet/saved/<vet_id>/ — unsave, keyed by vet id (not the
    SavedVet row's own id) since the frontend only ever knows which vet
    it's toggling, not the join row underneath it."""

    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, vet_id):
        SavedVet.objects.filter(user=request.user, vet_id=vet_id).delete()
        return Response(status=204)
