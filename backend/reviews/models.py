import uuid
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from listings.models import Listing


class Review(models.Model):
    """
    A post-transaction review, tied to a specific listing so it's provably
    linked to a real completed transaction, not just a general opinion of
    a seller. See views.py for exactly what "completed" means given
    Payments (spec 6.15) isn't built yet — currently, a won auction.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="reviews")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews_written")
    reviewee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews_received")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["listing", "reviewer"], name="one_review_per_listing_per_reviewer")
        ]
        indexes = [models.Index(fields=["reviewee"])]

    def __str__(self):
        return f"{self.rating}★ from {self.reviewer.username} for {self.reviewee.username} ({self.listing.title})"
