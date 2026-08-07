from django.urls import path

from .views import (
    AppointmentActionView,
    AppointmentBookView,
    AppointmentDetailView,
    MockPaymentView,
    MyAppointmentsView,
    MyVetSlotsView,
    PrescriptionCreateView,
    VetConsultationsView,
    VetDetailView,
    VetListView,
    VetSlotDeleteView,
    VetSlotsPublicView,
    VideoRoomView,
)

app_name = "vet"

urlpatterns = [
    # Public directory
    path("vets/", VetListView.as_view(), name="vet-list"),
    path("vets/<uuid:pk>/", VetDetailView.as_view(), name="vet-detail"),
    path("vets/<uuid:vet_id>/slots/", VetSlotsPublicView.as_view(), name="vet-slots-public"),

    # Vet self-service
    path("my-slots/", MyVetSlotsView.as_view(), name="my-slots"),
    path("my-slots/<uuid:pk>/", VetSlotDeleteView.as_view(), name="my-slot-delete"),

    # Booking & lifecycle
    path("appointments/book/", AppointmentBookView.as_view(), name="appointment-book"),
    path("appointments/mine/", MyAppointmentsView.as_view(), name="appointments-mine"),
    path("appointments/queue/", VetConsultationsView.as_view(), name="appointments-queue"),
    path("appointments/<uuid:pk>/", AppointmentDetailView.as_view(), name="appointment-detail"),
    path("appointments/<uuid:pk>/action/", AppointmentActionView.as_view(), name="appointment-action"),
    path("appointments/<uuid:pk>/pay/", MockPaymentView.as_view(), name="appointment-pay"),
    path("appointments/<uuid:pk>/room/", VideoRoomView.as_view(), name="appointment-room"),
    path("appointments/<uuid:pk>/prescription/", PrescriptionCreateView.as_view(), name="appointment-prescription"),
]
