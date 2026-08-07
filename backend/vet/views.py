from django.utils import timezone
from rest_framework import generics, permissions, filters
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from django_filters.rest_framework import DjangoFilterBackend

from notifications.models import Notification
from notifications.services import notify
from users.models import User
from .models import Appointment, Prescription, VetSlot
from .pdf import render_prescription_pdf
from .serializers import (
    AppointmentBookSerializer,
    AppointmentSerializer,
    PrescriptionCreateSerializer,
    PrescriptionSerializer,
    VetPublicSerializer,
    VetSlotSerializer,
)
from .video import get_video_provider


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
        return User.objects.filter(
            role=User.Role.VET, pvmc_verified=True, is_active=True, is_suspended=False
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
        return VetSlot.objects.filter(
            vet_id=self.kwargs["vet_id"], is_booked=False, date__gte=timezone.localdate()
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

        slot = data["slot"]
        if slot.is_booked:
            raise ValidationError({"slot": "This slot has just been booked by someone else. Please pick another."})
        if slot.vet_id == request.user.id:
            raise PermissionDenied("You can't book your own availability.")

        listing = None
        if data.get("listing"):
            from listings.models import Listing
            listing = Listing.objects.filter(id=data["listing"]).first()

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
            message=f"New consultation request from {request.user.username} for {slot.date} {slot.start_time}.",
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
            room = get_video_provider().create_room(appointment)
            appointment.video_room_id = room["room_id"]
            appointment.save(update_fields=["status", "video_room_id"])
            notify(
                user=appointment.patient, notification_type=Notification.Type.VET_BOOKING,
                message=f"Dr. {appointment.vet.username} confirmed your consultation for {appointment.slot.date}.",
            )

        elif action == "cancel":
            if not (is_vet or is_patient):
                raise PermissionDenied()
            if appointment.status not in (Appointment.Status.PENDING, Appointment.Status.CONFIRMED):
                raise ValidationError({"action": "This appointment can no longer be cancelled."})
            appointment.status = Appointment.Status.CANCELLED
            appointment.save(update_fields=["status"])
            appointment.slot.is_booked = False
            appointment.slot.save(update_fields=["is_booked"])
            other_party = appointment.vet if is_patient else appointment.patient
            notify(
                user=other_party, notification_type=Notification.Type.VET_BOOKING,
                message=f"The consultation on {appointment.slot.date} was cancelled by {request.user.username}.",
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
                message=f"Your consultation with Dr. {appointment.vet.username} is complete. Check for a prescription.",
            )

        else:
            raise ValidationError({"action": "Must be one of: confirm, cancel, complete."})

        return Response(AppointmentSerializer(appointment).data)


# ---------------------------------------------------------------------------
# Payment (mock — real gateway lands with the Payment Integration module)
# ---------------------------------------------------------------------------

class MockPaymentView(APIView):
    """
    POST /api/vet/appointments/<id>/pay/

    Stands in for JazzCash/EasyPaisa (spec 6.15: "Handle veterinary
    consultation fee payments through the same gateway integration") until
    that module is built. Marks the appointment paid immediately — no real
    money moves. Swap this view's internals for a real gateway call later;
    the Appointment.payment_status field and everything downstream of it
    (video access gating) doesn't need to change.
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        appointment = generics.get_object_or_404(Appointment, pk=pk, patient=request.user)
        if appointment.payment_status == Appointment.PaymentStatus.PAID:
            return Response(AppointmentSerializer(appointment).data)
        if appointment.status == Appointment.Status.CANCELLED:
            raise ValidationError({"detail": "Can't pay for a cancelled appointment."})
        appointment.payment_status = Appointment.PaymentStatus.PAID
        appointment.save(update_fields=["payment_status"])
        return Response(AppointmentSerializer(appointment).data)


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
        return Response(get_video_provider().get_join_token(appointment, request.user))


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
            message=f"Dr. {request.user.username} issued a prescription. Download it from your appointment.",
        )

        return Response(PrescriptionSerializer(prescription).data, status=201)
