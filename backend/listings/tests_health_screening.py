"""
Tests for automatic listing health screening — see health_screening.py
for the full rationale. Kept in a separate file from tests.py, same
pattern as this project's other module-specific test files, rather than
growing the main listings test module.
"""

import io
from unittest.mock import patch

import numpy as np
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from disease_detection.classifier import reset_classifier_cache
from users.models import User

from .health_screening import SCREENABLE_ANIMAL_TYPES, run_automatic_health_screening
from .models import Listing, ListingImage


def make_image(name="t.jpg", color=(120, 90, 60)):
    # Textured, not solid-color — see disease_detection/tests.py's
    # make_test_image() docstring: a flat color image has zero Laplacian
    # variance and is correctly rejected by the real local blur gate
    # (quality.py's BlurDetector), which now always runs. These images go
    # through that real gate via run_automatic_health_screening().
    rng = np.random.RandomState(7)
    arr = np.full((300, 300, 3), color, dtype=np.uint8)
    noise = rng.randint(-25, 25, size=(300, 300, 3))
    arr = np.clip(arr.astype(int) + noise, 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="JPEG")
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type="image/jpeg")


def make_listing(seller, animal_type=Listing.AnimalType.COW, with_image=True):
    listing = Listing.objects.create(
        seller=seller, title="Test animal", animal_type=animal_type, age_months=24,
        weight_kg=300, purpose=Listing.Purpose.DAIRY, starting_price=100000,
        location="Lahore", status=Listing.Status.ACTIVE,
    )
    if with_image:
        ListingImage.objects.create(listing=listing, image=make_image(), is_primary=True)
    return listing


class SpeciesScopeGuardTests(TestCase):
    """The trained model is cattle-only — see model_data/torch_v1/
    training_report.json's dataset provenance. Every other species must
    get NOT_SCREENED, never a guessed badge."""

    def setUp(self):
        self.seller = User.objects.create_user(username="seller1", password="pass12345", role=User.Role.TRADER)

    def test_cow_is_screenable(self):
        self.assertIn(Listing.AnimalType.COW, SCREENABLE_ANIMAL_TYPES)

    def test_non_cattle_species_get_not_screened_without_running_classifier(self):
        for species in [Listing.AnimalType.GOAT, Listing.AnimalType.SHEEP,
                        Listing.AnimalType.CAMEL, Listing.AnimalType.BUFFALO, Listing.AnimalType.OTHER]:
            listing = make_listing(self.seller, animal_type=species)
            with patch("disease_detection.classifier.get_disease_classifier") as mock_get:
                run_automatic_health_screening(listing)
                mock_get.assert_not_called()
            listing.refresh_from_db()
            self.assertEqual(listing.health_status, Listing.HealthStatus.NOT_SCREENED, msg=f"failed for {species}")
            self.assertIsNone(listing.health_confidence_score)


# These tests exercise the pipeline PLUMBING with synthetic noise photos, which the
# cattle-only species gate would (correctly) reject — the gate has its own tests in
# disease_detection/tests_species_gate.py.
@override_settings(DISEASE_CATTLE_GATE_ENABLED=False)
class AutomaticScreeningTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user(username="seller2", password="pass12345", role=User.Role.TRADER)
        reset_classifier_cache()

    def tearDown(self):
        reset_classifier_cache()

    def test_screening_runs_and_writes_health_status_for_cow_listing(self):
        listing = make_listing(self.seller)
        with override_settings(DISEASE_MODEL_TORCH_PATH="/nonexistent", DISEASE_MODEL_PATH="", GOOGLE_CLOUD_VISION_API_KEY=""):
            run_automatic_health_screening(listing)
        listing.refresh_from_db()
        # Stub classifier in this environment (no model configured) —
        # the point of this test is that screening actually *ran* and
        # produced a real (non-PENDING) status, not what result it got.
        self.assertNotEqual(listing.health_status, Listing.HealthStatus.PENDING)

    def test_screening_creates_a_disease_report_tied_to_the_listing(self):
        from disease_detection.models import DiseaseReport

        listing = make_listing(self.seller)
        with override_settings(DISEASE_MODEL_TORCH_PATH="/nonexistent", DISEASE_MODEL_PATH="", GOOGLE_CLOUD_VISION_API_KEY=""):
            run_automatic_health_screening(listing)
        reports = DiseaseReport.objects.filter(listing=listing)
        self.assertEqual(reports.count(), 1)
        self.assertEqual(reports.first().uploaded_by_id, self.seller.id)

    def test_screening_uses_the_listings_own_primary_photo_not_an_uploaded_one(self):
        """
        The whole point of moving screening server-side: there is no
        code path here that accepts an independently-chosen image. This
        test asserts the classifier is actually invoked with the path of
        the listing's own saved ListingImage file, not anything else.
        """
        listing = make_listing(self.seller)
        primary_path = listing.images.get(is_primary=True).image.path

        captured_paths = []

        class RecordingClassifier:
            def predict(self, image_path):
                captured_paths.append(image_path)
                return {"result": "HEALTHY", "confidence": 91.0,
                        "probabilities": {"HEALTHY": 91.0, "LSD": 5.0, "FMD": 4.0},
                        "model_version": "test", "is_stub": False}

        # Explicitly local-only quality checking — this test is about
        # which image path reaches the classifier, not about Vision's
        # behavior. Leaving Vision enabled here means this test's outcome
        # would depend on whether a real network call to Vision succeeds
        # or fails in whatever environment runs it, which is exactly the
        # kind of incidental, environment-dependent flakiness a test
        # shouldn't have (and is itself a mild instance of the lesson
        # from the fail-closed fixes above: be explicit, don't rely on an
        # implicit fallback behaving a particular way).
        with patch("disease_detection.classifier.get_disease_classifier", return_value=RecordingClassifier()), \
             override_settings(GOOGLE_CLOUD_VISION_API_KEY=""):
            run_automatic_health_screening(listing)

        self.assertEqual(len(captured_paths), 1)
        self.assertEqual(captured_paths[0], primary_path)

        listing.refresh_from_db()
        self.assertEqual(listing.health_status, "HEALTHY")
        self.assertEqual(float(listing.health_confidence_score), 91.0)

    def test_no_image_gives_inconclusive_not_a_crash(self):
        listing = make_listing(self.seller, with_image=False)
        run_automatic_health_screening(listing)
        listing.refresh_from_db()
        self.assertEqual(listing.health_status, Listing.HealthStatus.INCONCLUSIVE)

    def test_classifier_exception_degrades_to_inconclusive_not_a_crash(self):
        listing = make_listing(self.seller)

        class ExplodingClassifier:
            def predict(self, image_path):
                raise RuntimeError("simulated model crash")

        with patch("disease_detection.classifier.get_disease_classifier", return_value=ExplodingClassifier()):
            run_automatic_health_screening(listing)  # must not raise

        listing.refresh_from_db()
        self.assertEqual(listing.health_status, Listing.HealthStatus.INCONCLUSIVE)

    def test_quality_gate_rejection_skips_classifier_and_is_inconclusive(self):
        listing = make_listing(self.seller)

        class RejectingQuality:
            def check(self, image_path):
                return {"checked": True, "passed": False, "issues": ["image_too_blurry"], "provider": "test"}

        with patch("disease_detection.quality.get_quality_provider", return_value=RejectingQuality()), \
             patch("disease_detection.classifier.get_disease_classifier") as mock_classifier:
            run_automatic_health_screening(listing)
            mock_classifier.assert_not_called()

        listing.refresh_from_db()
        self.assertEqual(listing.health_status, Listing.HealthStatus.INCONCLUSIVE)

    def test_quality_provider_exception_fails_closed_not_open(self):
        """
        Same incident class as disease_detection's
        test_vision_failure_end_to_end_never_reaches_the_classifier — this
        is the automatic-listing-screening call site of the identical
        bug. An unexpected exception from the quality provider used to
        produce {"passed": True}, which meant the classifier still ran on
        a listing photo that was never actually verified as an animal at
        all. A crashed quality check must now block the classifier the
        same way a quality check that ran and rejected the photo does —
        an unverified listing photo should never reach the model.
        """
        listing = make_listing(self.seller)

        class ExplodingQuality:
            def check(self, image_path):
                raise RuntimeError("simulated Vision outage")

        with patch("disease_detection.quality.get_quality_provider", return_value=ExplodingQuality()), \
             patch("disease_detection.classifier.get_disease_classifier") as mock_classifier:
            run_automatic_health_screening(listing)
            mock_classifier.assert_not_called()

        listing.refresh_from_db()
        self.assertEqual(listing.health_status, Listing.HealthStatus.INCONCLUSIVE)


@override_settings(DISEASE_CATTLE_GATE_ENABLED=False)
class ListingCreationTriggersScreeningTests(TestCase):
    """End-to-end through the real serializer, not calling
    run_automatic_health_screening directly — proves the wiring in
    ListingCreateSerializer.create() actually calls it."""

    def setUp(self):
        self.seller = User.objects.create_user(
            username="seller3", password="pass12345", role=User.Role.TRADER, cnic_verified=True
        )
        reset_classifier_cache()

    def tearDown(self):
        reset_classifier_cache()

    def test_creating_a_cow_listing_via_the_api_triggers_screening(self):
        from rest_framework.test import APIClient

        client = APIClient()
        client.force_authenticate(self.seller)
        with override_settings(DISEASE_MODEL_TORCH_PATH="/nonexistent", DISEASE_MODEL_PATH="", GOOGLE_CLOUD_VISION_API_KEY=""):
            response = client.post(
                "/api/listings/", {
                    "title": "Healthy dairy cow", "animal_type": "COW", "age_months": 24,
                    "weight_kg": "300.00", "purpose": "DAIRY", "listing_mode": "FIXED",
                    "starting_price": "100000.00", "city": "Lahore", "location": "Lahore",
                    "uploaded_images": [make_image()],
                }, format="multipart",
            )
        self.assertEqual(response.status_code, 201, response.data)
        listing = Listing.objects.get(id=response.data["id"])
        self.assertNotEqual(listing.health_status, Listing.HealthStatus.PENDING)

    def test_a_screening_exception_does_not_fail_listing_creation(self):
        """
        The most important robustness property of this whole feature:
        the AI pipeline having a bad moment must never cost a seller
        their listing. Patches the screening function itself to blow up
        and confirms the listing still gets created successfully.
        """
        from rest_framework.test import APIClient

        client = APIClient()
        client.force_authenticate(self.seller)
        # Patched where it's defined, not where serializers.py imports it
        # from — that import is local (inside create()), so it's looked
        # up fresh from listings.health_screening at call time either way.
        with patch("listings.health_screening.run_automatic_health_screening", side_effect=RuntimeError("boom")):
            response = client.post(
                "/api/listings/", {
                    "title": "Healthy dairy cow", "animal_type": "COW", "age_months": 24,
                    "weight_kg": "300.00", "purpose": "DAIRY", "listing_mode": "FIXED",
                    "starting_price": "100000.00", "city": "Lahore", "location": "Lahore",
                    "uploaded_images": [make_image()],
                }, format="multipart",
            )
        self.assertEqual(response.status_code, 201, response.data)
