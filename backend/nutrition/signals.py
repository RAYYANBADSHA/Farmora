from django.db.models.signals import post_save
from django.dispatch import receiver

from listings.models import Listing
from .engine import calculate_diet_plan
from .models import DietPlan


@receiver(post_save, sender=Listing)
def auto_generate_diet_plan(sender, instance: Listing, created, **kwargs):
    """
    Spec 6.1: "AI Diet Recommendation ... automatically triggered when a
    new listing is created." Runs synchronously (the calculation is cheap,
    pure-Python arithmetic — no external API call, unlike disease
    detection/price prediction) and attaches the plan to both the listing
    and the seller's own diet-plan history.
    """
    if not created:
        return

    # A listing's purpose maps directly onto DietPlan.Purpose (same choice
    # values), and Listing.HealthStatus doesn't map onto DietPlan's simpler
    # HEALTHY/UNDERWEIGHT/RECOVERING/UNKNOWN scale yet since disease
    # detection hasn't run at creation time — default to UNKNOWN, the diet
    # gets tightened later if a health flag comes back positive.
    result = calculate_diet_plan(
        animal_type=instance.animal_type,
        weight_kg=instance.weight_kg,
        purpose=instance.purpose,
        health_status=DietPlan.HealthStatus.UNKNOWN,
        age_months=instance.age_months,
    )

    DietPlan.objects.create(
        user=instance.seller,
        listing=instance,
        source=DietPlan.Source.LISTING,
        animal_type=instance.animal_type,
        breed=instance.breed,
        age_months=instance.age_months,
        weight_kg=instance.weight_kg,
        purpose=instance.purpose,
        health_status=DietPlan.HealthStatus.UNKNOWN,
        **result,
    )
