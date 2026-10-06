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
        PAYMENT_RECEIVED = "PAYMENT_RECEIVED", "Payment received"
        LISTING_FEATURED = "LISTING_FEATURED", "Listing featured"
        VERIFICATION_APPROVED = "VERIFICATION_APPROVED", "Verification approved"
        VERIFICATION_REJECTED = "VERIFICATION_REJECTED", "Verification rejected"
        ACCOUNT_SUSPENDED = "ACCOUNT_SUSPENDED", "Account suspended"
        ACCOUNT_BANNED = "ACCOUNT_BANNED", "Account banned"
        ACCOUNT_REINSTATED = "ACCOUNT_REINSTATED", "Account reinstated"
        LISTING_APPROVED = "LISTING_APPROVED", "Listing approved"
        LISTING_REJECTED = "LISTING_REJECTED", "Listing rejected"
        LISTING_EXPIRING = "LISTING_EXPIRING", "Listing expiring"
        LISTING_SOLD_TO_YOU = "LISTING_SOLD_TO_YOU", "Listing marked sold to you"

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


class NotificationPreference(models.Model):
    """
    Which notification emails a user wants. In-app notifications are always
    created; these only control the email copy. Account and security emails
    (verification, suspension, payments, refunds) can't be turned off — a
    user must hear about those.
    """

    class Category(models.TextChoices):
        BIDDING = "bidding", "Auctions and bids"
        MESSAGES = "messages", "New messages"
        LISTINGS = "listings", "Your listings"
        VET = "vet", "Vet consultations"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_preference")
    email_bidding = models.BooleanField(default=True)
    email_messages = models.BooleanField(default=True)
    email_listings = models.BooleanField(default=True)
    email_vet = models.BooleanField(default=True)

    # Chat emails are batched: at most one per MESSAGE_EMAIL_INTERVAL, so a
    # back-and-forth conversation doesn't become twenty emails.
    last_message_email_at = models.DateTimeField(null=True, blank=True)

    def wants(self, category):
        return getattr(self, f"email_{category}", True)


# Which preference governs each notification type's email. Types missing
# here are account/security/payment emails and always sent.
EMAIL_CATEGORY = {
    Notification.Type.OUTBID: NotificationPreference.Category.BIDDING,
    Notification.Type.AUCTION_WON: NotificationPreference.Category.BIDDING,
    Notification.Type.AUCTION_ENDED_NO_WINNER: NotificationPreference.Category.BIDDING,
    Notification.Type.AUCTION_SOLD: NotificationPreference.Category.BIDDING,
    Notification.Type.NEW_MESSAGE: NotificationPreference.Category.MESSAGES,
    Notification.Type.LISTING_FEATURED: NotificationPreference.Category.LISTINGS,
    Notification.Type.LISTING_APPROVED: NotificationPreference.Category.LISTINGS,
    Notification.Type.LISTING_REJECTED: NotificationPreference.Category.LISTINGS,
    Notification.Type.LISTING_EXPIRING: NotificationPreference.Category.LISTINGS,
    Notification.Type.LISTING_SOLD_TO_YOU: NotificationPreference.Category.LISTINGS,
    Notification.Type.VET_BOOKING: NotificationPreference.Category.VET,
}
