import uuid
from django.conf import settings
from django.db import models

from listings.models import Listing


class BuyerPreference(models.Model):
    """
    Scope 6.5: "Address cold start problem through user onboarding
    preference collection — content based filtering activates
    immediately, collaborative filtering activates as platform data
    grows." This is that onboarding capture.

    Its own model rather than fields on User (users/models.py already has
    unrelated pending migration drift flagged elsewhere in this project —
    adding fields there risks tangling this feature's migration with that
    unrelated, pre-existing issue). One row per user, created/updated from
    a simple preferences form — not required to use the platform, only to
    get content-based recommendations tailored beyond generic popularity.
    """

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="buyer_preference")

    budget_min = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    budget_max = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    family_size = models.PositiveSmallIntegerField(null=True, blank=True)
    purpose = models.CharField(max_length=10, choices=Listing.Purpose.choices, blank=True)
    preferred_animal_type = models.CharField(max_length=10, choices=Listing.AnimalType.choices, blank=True)
    preferred_location = models.CharField(max_length=255, blank=True)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Preferences for {self.user.username}"


class ListingView(models.Model):
    """
    Browsing-history signal — scope 6.5 names "browsing history" as one
    of the personalization inputs, and it's also the raw material the
    collaborative-filtering layer needs once there's enough of it (see
    recommender.py). One row per (user, listing) view, upserted rather
    than accumulated indefinitely — recommendation scoring only needs
    "did they look at this and when", not a full clickstream log.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="listing_views")
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="views")
    viewed_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "listing"], name="unique_user_listing_view")]
        indexes = [
            models.Index(fields=["user", "-viewed_at"]),
            models.Index(fields=["listing"]),
        ]

    def __str__(self):
        return f"{self.user.username} viewed {self.listing.title}"
