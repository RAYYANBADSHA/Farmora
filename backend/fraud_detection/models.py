import uuid
from django.conf import settings
from django.db import models

from bidding.models import Bid


class FraudAlert(models.Model):
    """
    Scope 6.6: "Automatically alert the admin panel when suspicious
    bidding activity is detected." One row per flagged bid, not per
    auction — a single suspicious bid inside an otherwise-normal auction
    is exactly the kind of thing an admin needs to see at bid granularity,
    not buried in an auction-level summary.

    Same audit-log shape as PricePrediction/DiseaseReport: a feature
    snapshot (what the detector actually saw), the model version, and
    whether this came from the real IsolationForest or the disclosed
    rule-based fallback — plus an admin review workflow, since a fraud
    flag (unlike a price estimate) is meant to trigger a human decision,
    not just be displayed.
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending Review"
        CONFIRMED = "CONFIRMED", "Confirmed Fraud"
        DISMISSED = "DISMISSED", "Dismissed (False Positive)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    bid = models.OneToOneField(Bid, on_delete=models.CASCADE, related_name="fraud_alert")

    anomaly_score = models.FloatField(
        help_text="Raw IsolationForest decision_function output. More negative = more anomalous."
    )
    reasons = models.JSONField(
        default=list, blank=True,
        help_text="Human-readable flagged signals, e.g. ['5 bids from this IP in 60s', 'successive self-outbidding'].",
    )
    features = models.JSONField(default=dict, blank=True)
    model_version = models.CharField(max_length=100, blank=True)
    is_stub_result = models.BooleanField(default=True)

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_fraud_alerts"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "-created_at"])]

    def __str__(self):
        return f"FraudAlert({self.bid_id}, score={self.anomaly_score:.3f}, {self.status})"
