from django.db.models.signals import post_save
from django.dispatch import receiver

from .emails import compose, deliver, should_email
from .models import Notification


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
    Notification.Type.LISTING_APPROVED: "Your Farmora listing is live",
    Notification.Type.LISTING_REJECTED: "Action needed: your Farmora listing was not approved",
    Notification.Type.LISTING_EXPIRING: "Your Farmora listing is about to expire",
    Notification.Type.LISTING_SOLD_TO_YOU: "Leave a review for your Farmora purchase",
}


@receiver(post_save, sender=Notification)
def send_notification_email(sender, instance, created, **kwargs):
    if not created or not should_email(instance):
        return
    subject = SUBJECTS.get(instance.notification_type, "Farmora notification")
    deliver(subject, compose(instance, subject), instance.user.email)
