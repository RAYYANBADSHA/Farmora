import uuid
from django.conf import settings
from django.db import models

from listings.models import Listing


def disease_image_upload_path(instance, filename):
    return f"disease_detection/{instance.id}/{filename}"


class DiseaseReport(models.Model):
    """
    One image analysis run — the two-stage pipeline the scope doc
    specifies (6.8): a Vision API quality gate, then a classifier.

    Deliberately not a field directly on Listing: a listing can be
    re-checked (a seller re-uploads a clearer photo after an
    INCONCLUSIVE result), and a standalone check (someone testing a
    photo from the Health Center without creating a listing at all)
    has no listing to attach to in the first place. Listing.health_status
    / health_confidence_score stay as a denormalized "latest result"
    for fast display on listing cards — this table is the full history.
    """

    class Result(models.TextChoices):
        HEALTHY = "HEALTHY", "Healthy"
        LSD = "LSD", "Lumpy Skin Disease Detected"
        FMD = "FMD", "Foot and Mouth Disease Detected"
        INCONCLUSIVE = "INCONCLUSIVE", "Inconclusive"
        NOT_SCREENED = "NOT_SCREENED", "Not Screened"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="disease_reports")
    listing = models.ForeignKey(
        Listing, on_delete=models.CASCADE, null=True, blank=True, related_name="disease_reports"
    )
    image = models.ImageField(upload_to=disease_image_upload_path)

    # Stage 1: Vision API quality gate (see quality.py)
    quality_checked = models.BooleanField(default=False)
    quality_passed = models.BooleanField(default=True)
    quality_issues = models.JSONField(default=list, blank=True)

    # Stage 2: classifier (see classifier.py)
    result = models.CharField(max_length=20, choices=Result.choices, default=Result.INCONCLUSIVE)
    confidence = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    probabilities = models.JSONField(default=dict, blank=True)
    model_version = models.CharField(max_length=100, blank=True)
    is_stub_result = models.BooleanField(
        default=True,
        help_text="True until a real trained model is wired in — see classifier.py.",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["uploaded_by", "-created_at"])]

    def __str__(self):
        return f"{self.get_result_display()} ({self.confidence}%) for {self.uploaded_by.username}"
