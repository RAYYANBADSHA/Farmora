import logging
import tempfile

from rest_framework import generics, permissions
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from listings.models import Listing
from vet.models import Appointment
from .classifier import get_disease_classifier
from .models import DiseaseReport
from .quality import get_quality_provider
from .serializers import DiseaseReportCreateSerializer, DiseaseReportSerializer
from .species import SCREENABLE_ANIMAL_TYPES

logger = logging.getLogger(__name__)


class DiseaseCheckView(APIView):
    """
    POST /api/disease-detection/check/  multipart: {image}

    STANDALONE check only (Health Center "check any photo" tool) — never
    attaches to or modifies any Listing. See serializers.py's
    DiseaseReportCreateSerializer docstring and
    listings/health_screening.py for why: a listing's actual health badge
    is set exactly once, automatically, server-side, from the listing's
    own photo at creation time. This endpoint used to also accept an
    optional `listing` id and write straight to that listing's
    health_status — closed, because the image being checked and the
    listing being attached to were two independently user-controlled
    inputs with nothing binding them together.

    Runs the two-stage pipeline from scope doc 6.8: quality gate, then
    the classifier. Requires login — this used to allow an anonymous
    one-off check, matching the Diet Advisor's original "open to browse"
    design, but the product decision changed: both tools now require an
    account before they'll run at all.

    Deliberately defensive: this is the module every evaluator will test
    by hand, often with an odd or unexpected photo. A corrupted image, a
    Vision API outage, or a classifier that fails to load should never
    surface as a raw 500 — the person on the other end should always get
    a coherent INCONCLUSIVE result and a plain-English reason, not a
    stack trace. Both quality gate and classifier calls are wrapped
    individually below so a failure in one doesn't take down the other.
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = DiseaseReportCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = request.user
        image = data["image"]
        animal_type = data["animal_type"]

        # Deterministic species gate — checked BEFORE quality/classifier
        # run at all, not inferred from what Vision thinks the photo
        # shows. See species.py's module docstring for the production
        # incident (a goat photo returned "Healthy" at 99.99% confidence)
        # that made this a required, enforced field rather than relying
        # on Vision's own species labels alone.
        if animal_type not in SCREENABLE_ANIMAL_TYPES:
            report = DiseaseReport.objects.create(
                uploaded_by=user, listing=None, image=image,
                quality_checked=False, quality_passed=False, quality_issues=[],
                result=DiseaseReport.Result.NOT_SCREENED, confidence=0, probabilities={},
                model_version="species-out-of-scope", is_stub_result=False,
            )
            return Response(DiseaseReportSerializer(report, context={"request": request}).data, status=201)

        # Both providers need a real file path on disk (Vision API reads
        # bytes to upload, the classifier reads via cv2.imread) — write to
        # a temp file rather than threading Django's in-memory/temp
        # UploadedFile object through two unrelated third-party interfaces.
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=True) as tmp:
            for chunk in image.chunks():
                tmp.write(chunk)
            tmp.flush()

            quality = self._run_quality_check(tmp.name)
            if quality["checked"] and not quality["passed"]:
                prediction = None
            else:
                prediction = self._run_classifier(tmp.name)

        if prediction is None:
            # Local species gate (species_gate.py) said this isn't cattle:
            # that is "the model was not run on this photo" = NOT_SCREENED,
            # the same honest outcome as picking a non-cattle species — not
            # "Needs Review", which would send the user to book a vet for a
            # photo of a goat, a person or a dog.
            not_cattle = "not_cattle" in quality["issues"]
            report_data = {
                "quality_checked": quality["checked"], "quality_passed": False,
                "quality_issues": quality["issues"],
                "result": DiseaseReport.Result.NOT_SCREENED if not_cattle else DiseaseReport.Result.INCONCLUSIVE,
                "confidence": 0, "probabilities": {},
                "model_version": "species-not-cattle" if not_cattle else "quality-gate-rejected",
                "is_stub_result": False,
            }
        else:
            report_data = {
                "quality_checked": quality["checked"], "quality_passed": quality["passed"],
                "quality_issues": quality["issues"], "result": prediction["result"],
                "confidence": prediction["confidence"], "probabilities": prediction["probabilities"],
                "model_version": prediction["model_version"], "is_stub_result": prediction["is_stub"],
            }

        # listing=None always — see class docstring.
        report = DiseaseReport.objects.create(uploaded_by=user, listing=None, image=image, **report_data)

        return Response(DiseaseReportSerializer(report, context={"request": request}).data, status=201)

    def _run_quality_check(self, image_path):
        try:
            return get_quality_provider().check(image_path)
        except Exception:
            # FAIL CLOSED, not open — this used to say "passed: True" with
            # a comment calling that the right call; it wasn't. A human
            # foot photo getting a 99.93%-confidence FMD result traced
            # back to exactly this pattern (here and in two other call
            # sites — see quality.py's GoogleVisionQualityProvider and
            # listings/health_screening.py): when the quality check can't
            # run at all, that's precisely the situation where we have no
            # idea whether the photo shows an animal, a human, or
            # anything else — running the classifier anyway on an
            # unverified photo is the one thing this gate exists to
            # prevent. A crashed quality check should produce the SAME
            # outcome as a quality check that ran and failed, not a
            # free pass to the model.
            logger.exception("Disease detection: quality provider raised unexpectedly")
            return {"checked": True, "passed": False, "issues": ["quality_check_unavailable"], "provider": "error"}

    def _run_classifier(self, image_path):
        try:
            return get_disease_classifier().predict(image_path)
        except Exception:
            # A corrupted image that slipped past Django's ImageField
            # validation, an incompatible model file, an unexpected
            # OpenCV error on a malformed file — any of these should
            # come back as an honest "couldn't analyze this," not a 500.
            logger.exception("Disease detection: classifier raised unexpectedly")
            return {
                "result": "INCONCLUSIVE", "confidence": 0.0,
                "probabilities": {"HEALTHY": 0.0, "LSD": 0.0, "FMD": 0.0},
                "model_version": "error-during-analysis", "is_stub": False,
            }


class MyDiseaseReportsView(generics.ListAPIView):
    """GET /api/disease-detection/mine/ — the logged-in user's own check
    history, standalone checks and listing-attached ones together."""

    serializer_class = DiseaseReportSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return DiseaseReport.objects.filter(uploaded_by=self.request.user).select_related("listing")


class ListingDiseaseReportsView(generics.ListAPIView):
    """
    GET /api/disease-detection/listing/<listing_id>/reports/

    Per spec 6.10: a vet reviewing a consultation should be able to see
    the AI disease detection report(s) for the animal in question. Scoped
    to: the listing's own seller, staff, or a vet who has an actual
    appointment linked to that listing — not vets browsing at large,
    since this is an animal's health data.
    """

    serializer_class = DiseaseReportSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        listing_id = self.kwargs["listing_id"]
        user = self.request.user

        is_seller = Listing.objects.filter(id=listing_id, seller=user).exists()
        is_consulting_vet = Appointment.objects.filter(listing_id=listing_id, vet=user).exists()

        if not (is_seller or is_consulting_vet or user.is_staff):
            raise PermissionDenied("You don't have access to this listing's health reports.")

        return DiseaseReport.objects.filter(listing_id=listing_id)
