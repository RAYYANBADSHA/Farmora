from django.db.models.signals import post_save
from django.dispatch import receiver

from listings.models import Listing
from .ml import get_predictor
from .models import PricePrediction


@receiver(post_save, sender=Listing)
def auto_predict_price(sender, instance: Listing, created, **kwargs):
    """
    Spec 6.1: "AI Price Prediction... automatically triggered when a new
    listing is created." Same signal pattern as
    nutrition/signals.py::auto_generate_diet_plan — this is exactly the
    hook docs/NEW_MODULES.md flagged as "where it'll plug in" for this
    module.

    Runs synchronously: with a trained RandomForest this is a few
    milliseconds (small tabular input, no external API call), so unlike
    a video/payment/vision-API integration there's no latency reason to
    defer this to a background task yet. Revisit if/when the real model
    grows heavier or moves behind an external inference service.
    """
    if not created:
        return

    predictor = get_predictor()
    features = {
        "animal_type": instance.animal_type,
        "age_months": instance.age_months,
        "weight_kg": float(instance.weight_kg),
        "purpose": instance.purpose,
        "location": instance.location,
        "month": instance.created_at.month if instance.created_at else 1,
    }

    result = predictor.predict_range(features)

    PricePrediction.objects.create(
        listing=instance,
        requested_by=instance.seller,
        predicted_price_min=result["predicted_price_min"],
        predicted_price_max=result["predicted_price_max"],
        point_estimate=result["point_estimate"],
        features=features,
        model_version=result["model_version"],
        is_stub_result=result["is_stub_result"],
    )

    # Denormalized "latest result" on Listing itself, for fast display on
    # cards/search results without joining PricePrediction — same
    # rationale as Listing.health_status. update_fields keeps this from
    # re-triggering post_save on unrelated fields and avoids clobbering
    # any concurrent edit to the listing.
    Listing.objects.filter(pk=instance.pk).update(
        predicted_price_min=result["predicted_price_min"],
        predicted_price_max=result["predicted_price_max"],
    )
