"""
Trust & safety: users reporting listings or other users, and blocking.

Every serious marketplace (OLX "Report this ad", Facebook Marketplace,
eBay) gives buyers a way to flag scams, fake or stolen animals and abusive
messages — admin review alone can't catch what only the person on the
other end of a conversation sees. Reports land in an admin queue; blocks
take effect immediately and need no review.
"""

import uuid

from django.conf import settings
from django.db import models


class Report(models.Model):
    class Reason(models.TextChoices):
        SCAM = "SCAM", "Scam or fraud"
        FAKE_LISTING = "FAKE_LISTING", "Fake listing or wrong photos"
        STOLEN_ANIMAL = "STOLEN_ANIMAL", "Possibly stolen animal"
        SICK_ANIMAL = "SICK_ANIMAL", "Animal seems sick (not disclosed)"
        PROHIBITED = "PROHIBITED", "Prohibited or illegal"
        ABUSE = "ABUSE", "Abusive or harassing behaviour"
        SPAM = "SPAM", "Spam"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        ACTIONED = "ACTIONED", "Action taken"
        DISMISSED = "DISMISSED", "Dismissed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reports_made")

    # Exactly one target: a listing (its seller is implied) or a user.
    listing = models.ForeignKey(
        "listings.Listing", on_delete=models.CASCADE, null=True, blank=True, related_name="reports"
    )
    reported_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="reports_received"
    )

    reason = models.CharField(max_length=20, choices=Reason.choices)
    details = models.TextField(max_length=1000, blank=True)

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    resolution_note = models.CharField(max_length=500, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "-created_at"])]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(listing__isnull=False, reported_user__isnull=True)
                    | models.Q(listing__isnull=True, reported_user__isnull=False)
                ),
                name="report_has_exactly_one_target",
            ),
        ]

    def __str__(self):
        target = self.listing or self.reported_user
        return f"{self.get_reason_display()} — {target} ({self.status})"


class Block(models.Model):
    """`blocker` no longer hears from `blocked`: no new conversations and no
    messages, in either direction (a one-way block that still let the
    blocker message the other person would just be a trap)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    blocker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="blocks_made")
    blocked = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="blocked_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["blocker", "blocked"], name="unique_block")]


def is_blocked_between(user_a, user_b):
    """True if either user has blocked the other."""
    return Block.objects.filter(
        models.Q(blocker=user_a, blocked=user_b) | models.Q(blocker=user_b, blocked=user_a)
    ).exists()


class ContactMessage(models.Model):
    """A message sent through the public Contact page. Stored (so nothing
    is lost if email fails) and emailed to staff."""

    class Topic(models.TextChoices):
        GENERAL = "GENERAL", "General question"
        ACCOUNT = "ACCOUNT", "My account"
        LISTING = "LISTING", "A listing or seller"
        PAYMENT = "PAYMENT", "Payment or refund"
        VET = "VET", "Vet consultation"
        PARTNERSHIP = "PARTNERSHIP", "Partnership or business"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    name = models.CharField(max_length=100)
    email = models.EmailField()
    topic = models.CharField(max_length=20, choices=Topic.choices, default=Topic.GENERAL)
    message = models.TextField(max_length=3000)
    is_handled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_topic_display()} from {self.email}"
