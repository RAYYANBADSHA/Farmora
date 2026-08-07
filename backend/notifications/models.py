import uuid
from django.conf import settings
from django.db import models


class Notification(models.Model):
    class Type(models.TextChoices):
        OUTBID = "OUTBID", "You've been outbid"
        AUCTION_WON = "AUCTION_WON", "You won an auction"
        AUCTION_ENDED_NO_WINNER = "AUCTION_ENDED_NO_WINNER", "Your auction ended with no bids"
        AUCTION_SOLD = "AUCTION_SOLD", "Your listing sold"
        NEW_MESSAGE = "NEW_MESSAGE", "New message"
        VET_BOOKING = "VET_BOOKING", "Vet consultation update"
        FRAUD_ALERT = "FRAUD_ALERT", "Fraud alert"
        VERIFICATION_APPROVED = "VERIFICATION_APPROVED", "Verification approved"
        VERIFICATION_REJECTED = "VERIFICATION_REJECTED", "Verification rejected"
        ACCOUNT_SUSPENDED = "ACCOUNT_SUSPENDED", "Account suspended"
        ACCOUNT_BANNED = "ACCOUNT_BANNED", "Account banned"
        ACCOUNT_REINSTATED = "ACCOUNT_REINSTATED", "Account reinstated"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    notification_type = models.CharField(max_length=30, choices=Type.choices)
    message = models.CharField(max_length=255)

    # Generic-ish reference so the frontend can deep-link (listing detail, chat, etc.)
    related_listing_id = models.UUIDField(null=True, blank=True)

    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "is_read"])]

    def __str__(self):
        return f"[{self.notification_type}] {self.user.username}: {self.message}"
