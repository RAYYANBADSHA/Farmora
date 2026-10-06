from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from notifications.models import Notification
from notifications.services import notify
from vet.models import Appointment

# Remind both sides this far ahead of a confirmed consultation.
REMINDER_LEAD = timedelta(hours=2)


class Command(BaseCommand):
    help = (
        "Reminds the patient and vet of each confirmed consultation starting "
        "within the next 2 hours, once. Run periodically (the auction-scheduler "
        "service runs it every 30s)."
    )

    def handle(self, *args, **options):
        now = timezone.now()
        candidates = (
            Appointment.objects.filter(
                status=Appointment.Status.CONFIRMED,
                reminder_sent_at__isnull=True,
                slot__date__gte=(now - timedelta(days=1)).date(),
                slot__date__lte=(now + REMINDER_LEAD + timedelta(days=1)).date(),
            )
            .select_related("slot", "vet", "patient")
        )

        sent = 0
        for appointment in candidates:
            starts_at = appointment.starts_at
            if not now <= starts_at <= now + REMINDER_LEAD:
                continue
            when = timezone.localtime(starts_at).strftime("%I:%M %p")
            paid = appointment.payment_status == Appointment.PaymentStatus.PAID
            notify(
                user=appointment.patient,
                notification_type=Notification.Type.VET_BOOKING,
                message=(
                    f"Reminder: your consultation with Dr. {appointment.vet.public_name} starts at {when}."
                    + ("" if paid else " Pay the fee beforehand to be able to join.")
                )[:255],
            )
            notify(
                user=appointment.vet,
                notification_type=Notification.Type.VET_BOOKING,
                message=f"Reminder: consultation with {appointment.patient.public_name} at {when}."[:255],
            )
            Appointment.objects.filter(pk=appointment.pk).update(reminder_sent_at=now)
            sent += 1

        self.stdout.write(self.style.SUCCESS(f"Sent {sent} consultation reminder(s)."))
