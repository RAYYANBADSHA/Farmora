from rest_framework import serializers

from listings.models import Listing
from .models import DiseaseReport

MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024  # 10MB


class DiseaseReportSerializer(serializers.ModelSerializer):
    result_display = serializers.CharField(source="get_result_display", read_only=True)

    class Meta:
        model = DiseaseReport
        fields = [
            "id", "listing", "image", "quality_checked", "quality_passed", "quality_issues",
            "result", "result_display", "confidence", "probabilities", "model_version",
            "is_stub_result", "created_at",
        ]
        read_only_fields = fields


class DiseaseReportCreateSerializer(serializers.Serializer):
    """
    Input serializer for the STANDALONE check only (Health Center "check
    any photo" tool) — no `listing` field. This used to accept an
    optional listing id and write the result straight to that listing's
    health_status, which meant a seller could screen a healthy animal's
    photo and attach the passing result to an entirely different
    listing — the image and the listing-to-attach-to were two
    independent, user-controlled inputs with nothing tying them together.

    A listing's actual health badge is now set exactly one way: automatic
    server-side screening of the listing's own saved photo, at creation
    time (see listings/health_screening.py). This endpoint can no longer
    touch it. If you're looking for that history, see
    ListingDiseaseReportsView — it now only ever shows reports created by
    that automatic path, not anything from here.
    """

    image = serializers.ImageField()
    animal_type = serializers.ChoiceField(
        choices=Listing.AnimalType.choices, required=False, default=Listing.AnimalType.COW
    )

    def validate(self, attrs):
        # Explicit, not silent: a plain Serializer would otherwise just
        # ignore an unrecognized `listing` field, which would look to an
        # old API client like the attachment still worked. Fail loudly so
        # anything still sending it (an un-updated frontend build, a
        # stored Postman request from testing) finds out immediately
        # rather than shipping a photo check that silently stopped doing
        # what the caller expected.
        if "listing" in self.initial_data:
            raise serializers.ValidationError(
                {"listing": "No longer accepted here — a listing's health badge is now set automatically "
                             "from its own photo when the listing is created."}
            )
        return attrs

    def validate_image(self, value):
        # ImageField already rejects anything Pillow can't open as an
        # image — this catches the next failure mode down: someone
        # uploading something enormous, which would otherwise sail
        # through validation and only cause trouble downstream (slow
        # temp-file writes, slow classification) instead of failing
        # fast with a clear message.
        if value.size > MAX_IMAGE_SIZE_BYTES:
            raise serializers.ValidationError(
                f"Image is too large ({value.size // 1024 // 1024}MB) — please upload a photo under 10MB."
            )
        return value
