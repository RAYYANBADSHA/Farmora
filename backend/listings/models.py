import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from .locations import CITY_CHOICES
from .validators import validate_video_file

# How long a fixed-price listing stays live before it needs renewing.
LISTING_LIFETIME = timedelta(days=30)
# Renewal opens this long before expiry, so a seller can keep a listing up
# without a gap.
RENEWAL_WINDOW = timedelta(days=3)


class Listing(models.Model):
    class AnimalType(models.TextChoices):
        COW = "COW", "Cow"
        GOAT = "GOAT", "Goat"
        SHEEP = "SHEEP", "Sheep"
        CAMEL = "CAMEL", "Camel"
        BUFFALO = "BUFFALO", "Buffalo"
        OTHER = "OTHER", "Other"

    class Purpose(models.TextChoices):
        DAIRY = "DAIRY", "Dairy"
        MEAT = "MEAT", "Meat"
        BREEDING = "BREEDING", "Breeding"
        QURBANI = "QURBANI", "Qurbani"

    class ListingMode(models.TextChoices):
        FIXED = "FIXED", "Fixed Price (Buy Now)"
        AUCTION = "AUCTION", "Timed Auction"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PENDING_REVIEW = "PENDING_REVIEW", "Pending Admin Review"
        ACTIVE = "ACTIVE", "Active"
        SOLD = "SOLD", "Sold"
        CLOSED = "CLOSED", "Closed"
        REJECTED = "REJECTED", "Rejected"
        # A fixed-price listing nobody acted on within LISTING_LIFETIME.
        # The seller can renew it in one click; expiry keeps the browse
        # feed from filling up with animals that were sold offline weeks
        # ago and never taken down (OLX expires ads for the same reason).
        EXPIRED = "EXPIRED", "Expired"

    class HealthStatus(models.TextChoices):
        PENDING = "PENDING", "Pending Analysis"
        HEALTHY = "HEALTHY", "Healthy"
        LSD_DETECTED = "LSD", "Lumpy Skin Disease Detected"
        FMD_DETECTED = "FMD", "Foot and Mouth Disease Detected"
        INCONCLUSIVE = "INCONCLUSIVE", "Inconclusive"
        NOT_SCREENED = "NOT_SCREENED", "Not Screened"
        # NOT_SCREENED: the trained classifier was built and validated on
        # cattle images only (see disease_detection/model_data/ — the
        # Kaggle/Mendeley source datasets are cattle-specific). Running it
        # on a goat, sheep, camel, or buffalo photo would produce a
        # confident-looking number the model has no real basis for. Species
        # outside SCREENABLE_ANIMAL_TYPES get this status instead of a
        # guessed badge — see listings/health_screening.py.

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="listings")
    winner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="won_auctions"
    )

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    animal_type = models.CharField(max_length=10, choices=AnimalType.choices)
    breed = models.CharField(max_length=100, blank=True)
    age_months = models.PositiveIntegerField(help_text="Age in months")
    weight_kg = models.DecimalField(max_digits=6, decimal_places=2)
    purpose = models.CharField(max_length=10, choices=Purpose.choices)

    listing_mode = models.CharField(max_length=10, choices=ListingMode.choices, default=ListingMode.FIXED)
    starting_price = models.DecimalField(max_digits=12, decimal_places=2)
    auction_deadline = models.DateTimeField(null=True, blank=True)
    # Lowest price the seller will accept at auction. Never shown to anyone
    # but the seller (a public reserve is just a second starting price);
    # buyers only see whether it has been met. Below it, the auction closes
    # without a sale. Blank = no reserve.
    reserve_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    # Structured city (exact filtering) + free-text location (area/village
    # detail). Blank only on listings created before cities existed.
    city = models.CharField(max_length=40, choices=CITY_CHOICES, blank=True, db_index=True)
    location = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)

    # Fixed-price listings only (auctions end at their deadline). Set when
    # the listing goes live and on renewal; see expire_listings.
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    # The expires_at value the seller was last warned about. Equal to
    # expires_at = already warned; a renewal moves expires_at, re-arming it.
    expiry_warning_sent_for = models.DateTimeField(null=True, blank=True)

    # Detail-page views by people other than the seller, de-duplicated per
    # viewer per hour (see ListingDetailView.retrieve).
    view_count = models.PositiveIntegerField(default=0)

    # For auctions, the highest bid; for fixed-price listings marked as
    # sold, the price the seller recorded (optional).
    sold_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    sold_at = models.DateTimeField(null=True, blank=True)

    # Shown to the seller so a rejection is something they can fix, not a
    # dead end.
    rejection_reason = models.CharField(max_length=500, blank=True)

    # --- AI module results (populated asynchronously by Phase 2 modules) ---
    health_status = models.CharField(max_length=20, choices=HealthStatus.choices, default=HealthStatus.PENDING)
    health_confidence_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    predicted_price_min = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    predicted_price_max = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    # Denormalised cache of the seller's current paid promotion window (see
    # payments.FeaturedPlacement). Kept on Listing rather than resolved by a
    # join because the homepage rail orders EVERY active listing by it on the
    # hottest query in the app; a subquery there is the difference between an
    # index scan and a sort over the whole table.
    featured_until = models.DateTimeField(null=True, blank=True, db_index=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["animal_type", "status"]),
            models.Index(fields=["listing_mode", "status"]),
            models.Index(fields=["location"]),
        ]

    def __str__(self):
        return f"{self.title} ({self.get_animal_type_display()}) - {self.seller.username}"

    @property
    def is_featured(self):
        from django.utils import timezone
        return bool(self.featured_until and self.featured_until > timezone.now())

    @property
    def is_expired(self):
        if self.listing_mode != self.ListingMode.AUCTION or not self.auction_deadline:
            return False
        from django.utils import timezone
        return timezone.now() >= self.auction_deadline

    @property
    def has_bids(self):
        return self.bids.exists()

    @property
    def can_be_modified(self):
        """
        Per spec (6.1): sellers may modify or close a listing "at any time
        before a bid is placed". Once a bid exists, or the listing is
        already sold/closed, it's locked — editing or closing it out from
        under an active auction would be a real trust/fraud problem, not
        just a UX inconvenience.
        """
        if self.status in (self.Status.SOLD, self.Status.CLOSED, self.Status.REJECTED, self.Status.EXPIRED):
            return False
        return not self.has_bids

    def mark_live(self):
        """Sets ACTIVE and, for fixed-price listings, a fresh expiry. The
        one place a listing goes live (creation by a trusted seller, admin
        approval, renewal), so expiry can't be forgotten on one path.
        Caller saves."""
        self.status = self.Status.ACTIVE
        if self.listing_mode == self.ListingMode.FIXED:
            self.expires_at = timezone.now() + LISTING_LIFETIME

    @property
    def can_renew(self):
        if self.listing_mode != self.ListingMode.FIXED:
            return False
        if self.status == self.Status.EXPIRED:
            return True
        return (
            self.status == self.Status.ACTIVE
            and self.expires_at is not None
            and self.expires_at - timezone.now() <= RENEWAL_WINDOW
        )


class ListingWatch(models.Model):
    """
    'Save/Watch' — the eBay/Bring-a-Trailer pattern: a low-friction signal
    a buyer can leave on a listing without bidding or messaging. Two jobs:
    (1) lets a buyer build a personal shortlist across sessions, (2) the
    aggregate count is a proven urgency/trust signal on the listing itself
    ("14 people watching") that a raw price or countdown alone doesn't give.

    Deliberately its own tiny table rather than a field on Listing —
    watching is a per-user relationship, not a listing attribute, and this
    keeps the hot listing-read query free of a join most requests don't need.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="watches")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="watched_listings")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["listing", "user"], name="unique_listing_watch"),
        ]
        indexes = [models.Index(fields=["listing"])]

    def __str__(self):
        return f"{self.user.username} watching {self.listing.title}"


class ListingVideo(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.OneToOneField(Listing, on_delete=models.CASCADE, related_name="video")
    file = models.FileField(upload_to="listings/videos/", validators=[validate_video_file])
    uploaded_at = models.DateTimeField(auto_now_add=True)


class ListingImage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="listings/images/")
    # Small copy for browse grids (see listings/images.py) — a grid of 20
    # cards loading full phone photos is the slowest thing on a 3G page.
    thumbnail = models.ImageField(upload_to="listings/thumbs/", null=True, blank=True)
    is_primary = models.BooleanField(default=False)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_primary", "uploaded_at"]
