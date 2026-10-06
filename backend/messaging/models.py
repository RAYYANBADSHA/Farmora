import uuid
from django.conf import settings
from django.db import models

from listings.models import Listing
from users.storage import private_media_storage


class Conversation(models.Model):
    """
    One thread per (listing, buyer) pair — mirrors how real marketplace
    messaging works (message a seller about a specific listing) rather than
    a generic open-ended DM system, matching the spec's "in-app messaging
    system for queries about listings".
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="conversations")
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversations_as_buyer"
    )
    # Denormalized from listing.seller at creation time — if the listing's
    # seller field ever changed (it can't today, but defensively), the
    # conversation stays tied to who was actually being messaged.
    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversations_as_seller"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(fields=["listing", "buyer"], name="one_conversation_per_listing_buyer")
        ]

    def __str__(self):
        return f"{self.buyer.username} <-> {self.seller.username} re: {self.listing.title}"

    def other_participant(self, user):
        return self.seller if user.id == self.buyer_id else self.buyer


class Message(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_messages")
    body = models.TextField(max_length=2000, blank=True)
    # A photo of the animal (or a vet report, a receipt...). Private: only
    # the two participants can fetch it, through MessageImageView.
    image = models.ImageField(upload_to="messages/", storage=private_media_storage, null=True, blank=True)
    # Set when the body matches a known scam pattern (messaging/safety.py);
    # the recipient is shown a safety tip under the message.
    safety_flag = models.CharField(max_length=20, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["conversation", "created_at"])]
