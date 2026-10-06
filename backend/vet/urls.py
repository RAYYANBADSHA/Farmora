from django.urls import path

from .views import (
    AppointmentActionView,
    AppointmentBookView,
    AppointmentDetailView,
    AppointmentSymptomImageView,
    MyAppointmentsView,
    MyVetSlotsView,
    PrescriptionCreateView,
    PrescriptionPdfView,
    SavedVetDeleteView,
    SavedVetListView,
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

    # Saved vets
    path("saved/", SavedVetListView.as_view(), name="saved-vets"),
    path("saved/<uuid:vet_id>/", SavedVetDeleteView.as_view(), name="saved-vet-delete"),

    # Vet self-service
    path("my-slots/", MyVetSlotsView.as_view(), name="my-slots"),
    path("my-slots/<uuid:pk>/", VetSlotDeleteView.as_view(), name="my-slot-delete"),

    # Booking & lifecycle
    path("appointments/book/", AppointmentBookView.as_view(), name="appointment-book"),
    path("appointments/mine/", MyAppointmentsView.as_view(), name="appointments-mine"),
    path("appointments/queue/", VetConsultationsView.as_view(), name="appointments-queue"),
    path("appointments/<uuid:pk>/", AppointmentDetailView.as_view(), name="appointment-detail"),
    path("appointments/<uuid:pk>/action/", AppointmentActionView.as_view(), name="appointment-action"),
    path("appointments/<uuid:pk>/room/", VideoRoomView.as_view(), name="appointment-room"),
    path("appointments/<uuid:pk>/prescription/", PrescriptionCreateView.as_view(), name="appointment-prescription"),
    path("appointments/<uuid:pk>/prescription/pdf/", PrescriptionPdfView.as_view(), name="appointment-prescription-pdf"),
    path("appointments/<uuid:pk>/symptom-image/", AppointmentSymptomImageView.as_view(), name="appointment-symptom-image"),
]
