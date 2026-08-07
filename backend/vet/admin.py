from django.contrib import admin

from .models import Appointment, Prescription, VetSlot


@admin.register(VetSlot)
class VetSlotAdmin(admin.ModelAdmin):
    list_display = ("vet", "date", "start_time", "end_time", "is_booked")
    list_filter = ("is_booked", "date")
    search_fields = ("vet__username",)


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("patient", "vet", "status", "payment_status", "consultation_fee", "created_at")
    list_filter = ("status", "payment_status")
    search_fields = ("patient__username", "vet__username")


@admin.register(Prescription)
class PrescriptionAdmin(admin.ModelAdmin):
    list_display = ("appointment", "vet", "created_at")
    search_fields = ("vet__username", "appointment__patient__username")
