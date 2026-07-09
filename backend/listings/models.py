import uuid
from django.conf import settings
from django.db import models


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

    class HealthStatus(models.TextChoices):
        PENDING = "PENDING", "Pending Analysis"
        HEALTHY = "HEALTHY", "Healthy"
        LSD_DETECTED = "LSD", "Lumpy Skin Disease Detected"
        FMD_DETECTED = "FMD", "Foot and Mouth Disease Detected"
        INCONCLUSIVE = "INCONCLUSIVE", "Inconclusive"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="listings")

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

    location = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)

    # --- AI module results (populated asynchronously by Phase 2 modules) ---
    health_status = models.CharField(max_length=20, choices=HealthStatus.choices, default=HealthStatus.PENDING)
    health_confidence_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    predicted_price_min = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    predicted_price_max = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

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


class ListingImage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="listings/images/")
    is_primary = models.BooleanField(default=False)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_primary", "uploaded_at"]
