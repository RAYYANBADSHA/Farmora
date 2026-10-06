import uuid
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from listings.models import Listing


class Review(models.Model):
    """
    A review tied to a real, completed transaction — never a free-floating
    opinion. Two kinds of transaction qualify:

    - a SOLD listing with a recorded buyer (auction winner, or the buyer a
      seller named when marking a fixed-price listing sold). Both sides can
      review the other, as on eBay: the buyer reviews the seller, the
      seller reviews the buyer.
    - a COMPLETED vet consultation: the patient reviews the vet.
    """

    class RevieweeRole(models.TextChoices):
        SELLER = "SELLER", "As a seller"
        BUYER = "BUYER", "As a buyer"
        VET = "VET", "As a vet"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="reviews", null=True, blank=True)
    appointment = models.ForeignKey(
        "vet.Appointment", on_delete=models.CASCADE, related_name="reviews", null=True, blank=True
    )
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews_written")
    reviewee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews_received")
    reviewee_role = models.CharField(max_length=10, choices=RevieweeRole.choices, default=RevieweeRole.SELLER)
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(max_length=1000, blank=True)

    # One public reply from the person reviewed — a seller's side of the
    # story is part of what makes a low rating fair to read.
    reply = models.TextField(max_length=1000, blank=True)
    replied_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["listing", "reviewer"], name="one_review_per_listing_per_reviewer"),
            models.UniqueConstraint(fields=["appointment", "reviewer"], name="one_review_per_appointment_per_reviewer"),
            models.CheckConstraint(
                condition=(
                    models.Q(listing__isnull=False, appointment__isnull=True)
                    | models.Q(listing__isnull=True, appointment__isnull=False)
                ),
                name="review_has_exactly_one_transaction",
            ),
        ]
        indexes = [models.Index(fields=["reviewee"])]

    def __str__(self):
        subject = self.listing.title if self.listing_id else "consultation"
        return f"{self.rating}★ from {self.reviewer.username} for {self.reviewee.username} ({subject})"
