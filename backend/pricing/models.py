import uuid
from django.conf import settings
from django.db import models

from listings.models import Listing


class PricePrediction(models.Model):
    """
    One prediction run — mirrors disease_detection.DiseaseReport's shape
    for the same reason: Listing.predicted_price_min/max stays a fast,
    denormalized "latest result" for display on cards, while this table
    is the full audit history (every model version's opinion, not just
    the current one). A real business needs this the moment a seller
    disputes a price range or you're debugging why the model changed its
    mind after a retrain — "what did the model see and say, and when."

    Also, unlike disease detection, a prediction here is always tied to a
    listing (this module was scoped as an automatic step in the selling
    flow, not a standalone tool a visitor runs on arbitrary numbers), so
    `listing` is required rather than nullable.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="price_predictions")
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="price_predictions"
    )

    predicted_price_min = models.DecimalField(max_digits=12, decimal_places=2)
    predicted_price_max = models.DecimalField(max_digits=12, decimal_places=2)
    point_estimate = models.DecimalField(max_digits=12, decimal_places=2)

    # Snapshot of the features actually fed to the model at prediction
    # time — the listing itself can be edited afterward, so this is the
    # only reliable record of what produced this specific range.
    features = models.JSONField(default=dict, blank=True)
    model_version = models.CharField(max_length=100, blank=True)
    is_stub_result = models.BooleanField(
        default=True,
        help_text="True until a trained model file exists — see ml.py. Falls back to a documented heuristic.",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["listing", "-created_at"])]

    def __str__(self):
        return f"PKR {self.predicted_price_min}-{self.predicted_price_max} for {self.listing_id}"
