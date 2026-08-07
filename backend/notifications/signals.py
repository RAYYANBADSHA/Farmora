import logging

from django.core.mail import send_mail
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Notification

logger = logging.getLogger(__name__)

# Subjects per notification type — kept human-readable rather than exposing
# the raw enum value in a user's inbox.
SUBJECTS = {
    Notification.Type.OUTBID: "You've been outbid on Farmora",
    Notification.Type.AUCTION_WON: "You won an auction on Farmora",
    Notification.Type.AUCTION_ENDED_NO_WINNER: "Your Farmora auction has ended",
    Notification.Type.AUCTION_SOLD: "Your Farmora listing has sold",
    Notification.Type.NEW_MESSAGE: "New message on Farmora",
    Notification.Type.VET_BOOKING: "Vet consultation update — Farmora",
    Notification.Type.FRAUD_ALERT: "Farmora security alert",
    Notification.Type.VERIFICATION_APPROVED: "Your verification was approved — Farmora",
    Notification.Type.VERIFICATION_REJECTED: "Action needed: verification rejected — Farmora",
    Notification.Type.ACCOUNT_SUSPENDED: "Your Farmora account has been suspended",
    Notification.Type.ACCOUNT_BANNED: "Your Farmora account has been banned",
    Notification.Type.ACCOUNT_REINSTATED: "Your Farmora account has been reinstated",
}


@receiver(post_save, sender=Notification)
def send_notification_email(sender, instance, created, **kwargs):
    if not created:
        return

    user = instance.user
    if not user.email:
        return

    subject = SUBJECTS.get(instance.notification_type, "Farmora notification")

    try:
        send_mail(
            subject=subject,
            message=instance.message,
            from_email=None,  # falls back to DEFAULT_FROM_EMAIL
            recipient_list=[user.email],
            fail_silently=False,
        )
    except Exception:
        # Email delivery failing must never break the request that created
        # the notification (e.g. placing a bid shouldn't 500 because SMTP
        # is briefly unreachable). The in-app notification already saved
        # successfully; this is a best-effort side channel.
        logger.exception("Failed to send notification email to %s", user.email)
