"""
Automatic disease screening for new listings — the actual buyer-facing
health badge (scope 6.8, steps 1 and 6: seller uploads image at listing
creation -> health badge attached to the listing).

WHY THIS FILE EXISTS SEPARATELY FROM disease_detection/views.py:
That app's DiseaseCheckView is a standalone, on-demand check (the Health
Center "check any photo" tool) — it never writes to a Listing and never
did, but an earlier version of this project allowed passing an arbitrary
`listing` id alongside an independently-uploaded `image` to that endpoint,
letting a seller screen a healthy animal's photo and attach the result to
a *different* listing's health badge. That's now closed (see
disease_detection/views.py and serializers.py) — the only path to a
listing's health_status is this module, screening the listing's OWN saved
photo, run automatically and server-side the moment the listing is
created. A seller never chooses which image gets screened or which
listing a result attaches to; both are fixed by the listing itself.

SPECIES SCOPE: the trained model was built and validated on cattle images
only (see disease_detection/model_data/torch_v1/training_report.json).
Only SCREENABLE_ANIMAL_TYPES gets a real screening; everything else gets
NOT_SCREENED, which is an honest "we don't have a validated model for
this species," not a guess dressed up as one.

WHY SYNCHRONOUS, NOT CELERY: the scope doc's own module division and this
codebase's TODO comment (see listings/serializers.py,
ListingCreateSerializer.create()) both call for this to eventually run as
an async task. There's no Celery/task queue wired into this project yet
(see docs/DISEASE_MODEL_TRAINING.md and the project's own docker-compose),
so this runs inline, wrapped in a broad try/except that can never fail
the listing creation itself — a screening failure degrades to
NOT_SCREENED, exactly like an out-of-scope species, rather than a 500 on
listing creation. The inference itself is CPU, single-image, sub-second
(see classifier.py) — acceptable inline for now, but the seam is exactly
`run_automatic_health_screening(listing)` if/when this moves to a task
queue; nothing about its signature needs to change to move it there.
"""

import logging

from disease_detection.species import SCREENABLE_ANIMAL_TYPES
from listings.models import Listing

logger = logging.getLogger(__name__)


def run_automatic_health_screening(listing: Listing) -> None:
    """
    Runs the quality gate + classifier against `listing`'s own primary
    photo and writes health_status/health_confidence_score directly.
    Also creates the DiseaseReport history row (same table the Health
    Center's standalone checks use) so a seller/vet/staff viewer sees one
    consistent history via ListingDiseaseReportsView.

    Call this once, right after a listing and its images are committed —
    see listings/serializers.py ListingCreateSerializer.create(). Safe to
    call multiple times (e.g. a future "re-run screening" admin action);
    each call creates a new DiseaseReport and overwrites the listing's
    denormalized latest-result fields, same pattern as the standalone
    check already used for DiseaseReport.
    """
    if listing.animal_type not in SCREENABLE_ANIMAL_TYPES:
        listing.health_status = Listing.HealthStatus.NOT_SCREENED
        listing.health_confidence_score = None
        listing.save(update_fields=["health_status", "health_confidence_score"])
        return

    primary_image = listing.images.filter(is_primary=True).first() or listing.images.first()
    if primary_image is None:
        # Shouldn't happen — ListingCreateSerializer requires at least one
        # image — but a missing photo is not a reason to crash listing
        # creation, and INCONCLUSIVE (rather than NOT_SCREENED, which
        # implies "wrong species") is the honest label: this IS a
        # screenable species, we just have nothing to screen.
        listing.health_status = Listing.HealthStatus.INCONCLUSIVE
        listing.health_confidence_score = None
        listing.save(update_fields=["health_status", "health_confidence_score"])
        return

    # Local imports — same reasoning as classifier.py's lazy torch import:
    # this module is imported from listings/serializers.py, which loads
    # at Django startup, and a torch/opencv import failure shouldn't take
    # the whole listings app down with it.
    from disease_detection.classifier import get_disease_classifier
    from disease_detection.models import DiseaseReport
    from disease_detection.quality import get_quality_provider

    image_path = primary_image.image.path

    try:
        quality = get_quality_provider().check(image_path)
    except Exception:
        # FAIL CLOSED — see disease_detection/views.py's
        # _run_quality_check and quality.py's GoogleVisionQualityProvider
        # for the full incident writeup (a human foot photo scored
        # 99.93% FMD because a quality-check failure used to mean
        # "passed: True", i.e. run the classifier anyway). A crashed
        # quality check here must produce the same NOT_SCREENED-adjacent
        # outcome as one that ran and rejected the photo, not a free pass
        # to screen an unverified image on a listing that buyers will see.
        logger.exception("Automatic health screening: quality provider raised for listing %s", listing.id)
        quality = {"checked": True, "passed": False, "issues": ["quality_check_unavailable"], "provider": "error"}

    prediction = None
    if not (quality["checked"] and not quality["passed"]):
        try:
            prediction = get_disease_classifier().predict(image_path)
        except Exception:
            logger.exception("Automatic health screening: classifier raised for listing %s", listing.id)

    if prediction is None:
        # The local cattle gate (disease_detection/species_gate.py) rejected
        # the listing's photo as "not cattle" (e.g. a seller ticked COW but
        # uploaded a goat photo): the model was never run, which is exactly
        # what NOT_SCREENED means — not a health verdict, and not "Needs Review".
        not_cattle = "not_cattle" in quality["issues"]
        report_kwargs = dict(
            result=DiseaseReport.Result.NOT_SCREENED if not_cattle else DiseaseReport.Result.INCONCLUSIVE,
            confidence=0, probabilities={},
            model_version=(
                "species-not-cattle" if not_cattle
                else "quality-gate-rejected" if quality["checked"] else "error-during-analysis"
            ),
            is_stub_result=False,
        )
    else:
        report_kwargs = dict(
            result=prediction["result"], confidence=prediction["confidence"],
            probabilities=prediction["probabilities"], model_version=prediction["model_version"],
            is_stub_result=prediction["is_stub"],
        )

    with open(image_path, "rb") as f:
        from django.core.files.base import ContentFile
        image_copy = ContentFile(f.read(), name=primary_image.image.name.rsplit("/", 1)[-1])

    report = DiseaseReport.objects.create(
        uploaded_by=listing.seller,
        listing=listing,
        image=image_copy,
        quality_checked=quality["checked"],
        quality_passed=quality["passed"],
        quality_issues=quality["issues"],
        **report_kwargs,
    )

    # DiseaseReport.Result and Listing.HealthStatus share the same string
    # values for HEALTHY/LSD/FMD/INCONCLUSIVE by design (see both
    # TextChoices definitions) — a direct assignment is intentional, not
    # a coincidence that'll silently break if one enum changes.
    listing.health_status = report.result
    listing.health_confidence_score = None if report.result == DiseaseReport.Result.NOT_SCREENED else report.confidence
    listing.save(update_fields=["health_status", "health_confidence_score"])
