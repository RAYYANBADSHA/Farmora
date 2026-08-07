import uuid
from django.conf import settings
from django.db import models

from listings.models import Listing


class DietPlan(models.Model):
    """
    A generated feeding plan — spec 6.9 (AI Diet & Nutrition Recommendation
    System). Formula-based (NRC-style dry-matter-intake heuristics + a
    Pakistan-appropriate fodder/concentrate split), not an ML model — per
    the scope doc this module needs no training dataset.

    Every plan belongs to a user (only authenticated calculations are ever
    persisted — see views.DietCalculateView). `listing` is null for
    standalone Health Center use and set when auto-generated on listing
    creation (see signals.py).
    """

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

    class HealthStatus(models.TextChoices):
        HEALTHY = "HEALTHY", "Healthy"
        UNDERWEIGHT = "UNDERWEIGHT", "Underweight"
        RECOVERING = "RECOVERING", "Recovering from illness"
        UNKNOWN = "UNKNOWN", "Not sure"

    class Source(models.TextChoices):
        STANDALONE = "STANDALONE", "Health Center (standalone)"
        LISTING = "LISTING", "Auto-generated at listing creation"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="diet_plans")
    listing = models.ForeignKey(
        Listing, on_delete=models.CASCADE, null=True, blank=True, related_name="diet_plans"
    )
    source = models.CharField(max_length=12, choices=Source.choices, default=Source.STANDALONE)

    # --- inputs ---
    animal_type = models.CharField(max_length=10, choices=AnimalType.choices)
    breed = models.CharField(max_length=100, blank=True)
    age_months = models.PositiveIntegerField()
    weight_kg = models.DecimalField(max_digits=6, decimal_places=2)
    purpose = models.CharField(max_length=10, choices=Purpose.choices)
    health_status = models.CharField(max_length=12, choices=HealthStatus.choices, default=HealthStatus.HEALTHY)

    # --- outputs (see engine.calculate_diet_plan) ---
    dry_matter_intake_kg = models.DecimalField(max_digits=6, decimal_places=2)
    green_fodder_kg = models.DecimalField(max_digits=6, decimal_places=2)
    dry_fodder_kg = models.DecimalField(max_digits=6, decimal_places=2)
    concentrate_kg = models.DecimalField(max_digits=6, decimal_places=2)
    water_liters = models.DecimalField(max_digits=6, decimal_places=2)
    expected_weight_gain_kg_per_month = models.DecimalField(max_digits=5, decimal_places=2)
    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "-created_at"])]

    def __str__(self):
        return f"Diet plan for {self.user.username} ({self.get_animal_type_display()}, {self.weight_kg}kg)"
