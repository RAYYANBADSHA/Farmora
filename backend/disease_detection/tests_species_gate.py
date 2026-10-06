"""
Tests for the local cattle-only species gate (species_gate.py) and how it
is wired into the quality gate, the Health Center check and automatic
listing screening.

WHY A SECOND GATE ON TOP OF species.py AND GOOGLE VISION
species.py trusts the species the USER declares; Google Vision then checks
the photo — but Vision is the ONLY thing that looks at the pixels, so when
it is unconfigured, down, or simply wrong, a goat / person / dog uploaded
with "Cow" selected reached the classifier and got a confident verdict
(goat: Healthy 99.99%, human foot: FMD 99.93%). species_gate.py is an
independent, local, key-free check; these tests pin that behaviour.

Fixtures in test_assets/ are small real photos (two cows, two goats, a
camel, horses) so the real models are exercised, not mocks. Where a
decision path can't be reached reliably with a picture (the vetoes), the
decision logic is tested directly with fixed scores instead.
"""

import os
from unittest.mock import MagicMock, patch

import numpy as np
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from PIL import Image
from rest_framework.test import APITestCase

from listings.health_screening import run_automatic_health_screening
from listings.models import Listing, ListingImage
from users.models import User

from . import species_gate
from .models import DiseaseReport
from .quality import GoogleVisionQualityProvider, LocalOnlyQualityProvider
from .species_gate import get_species_gate, species_issues

ASSETS = os.path.join(os.path.dirname(__file__), "test_assets")


def asset(name):
    return os.path.join(ASSETS, name)


def upload(name):
    with open(asset(name), "rb") as f:
        return SimpleUploadedFile(name, f.read(), content_type="image/jpeg")


def vision_says_cattle(*args, **kwargs):
    """A Vision API that wrongly approves EVERY photo as cattle."""
    response = MagicMock()
    response.raise_for_status.return_value = None
    response.json.return_value = {"responses": [{
        "labelAnnotations": [{"description": "Cattle"}, {"description": "Dairy cow"}, {"description": "Bovine"}],
        "safeSearchAnnotation": {},
    }]}
    return response


class RecordingClassifier:
    """Stands in for the disease model so the tests can tell whether the
    classifier was reached at all."""

    def __init__(self):
        self.calls = 0

    def predict(self, image_path):
        self.calls += 1
        return {"result": "HEALTHY", "confidence": 91.0,
                "probabilities": {"HEALTHY": 91.0, "LSD": 5.0, "FMD": 4.0},
                "model_version": "test", "is_stub": False}


class RealGateTests(SimpleTestCase):
    """Runs the real ImageNet head + YOLOX detector on real photos."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if get_species_gate() is None:
            raise cls.skipTest(cls, "species gate models are not loadable in this environment")

    def test_cow_found_by_imagenet_head(self):
        result = get_species_gate().check(asset("cow_imagenet.jpg"))
        self.assertTrue(result["is_cattle"])
        self.assertEqual(result["reason"], "imagenet_cattle")

    def test_cow_found_by_detector_when_imagenet_is_unsure(self):
        # A Holstein that ImageNet's head scores very low (it calls it a
        # hound) — the COCO detector is what rescues it.
        result = get_species_gate().check(asset("cow_detector.jpg"))
        self.assertTrue(result["is_cattle"])
        self.assertEqual(result["reason"], "detector_cow")

    def test_goats_are_rejected(self):
        for name in ("goat_plain.jpg", "goat_standing.jpg"):
            with self.subTest(name):
                self.assertFalse(get_species_gate().check(asset(name))["is_cattle"])

    def test_camel_is_rejected(self):
        self.assertFalse(get_species_gate().check(asset("camel.jpg"))["is_cattle"])

    def test_horses_are_rejected_even_though_imagenet_says_ox(self):
        # Regression: a herd of horses in a field scored ImageNet ox=0.4-0.5 and
        # would be accepted on ImageNet alone; the detector (horse, 0.93) overrules it.
        result = get_species_gate().check(asset("horses.jpg"))
        self.assertFalse(result["is_cattle"])
        self.assertEqual(result["reason"], "detector_other_animal")
        self.assertGreater(result["imagenet_cattle"], 0.15)  # i.e. ImageNet alone WOULD have accepted

    def test_hippo_and_ostrich_are_rejected(self):
        # Found by a harder look-alike test: the COCO detector calls a hippo a
        # "cow" at 0.90 and an ostrich a "cow" at 0.69.
        for name in ("hippo.jpg", "ostrich.jpg"):
            with self.subTest(name):
                self.assertFalse(get_species_gate().check(asset(name))["is_cattle"])

    def test_random_noise_is_rejected(self):
        rng = np.random.RandomState(3)
        path = os.path.join(ASSETS, "_noise_tmp.png")
        try:
            Image.fromarray(rng.randint(0, 255, (300, 300, 3), dtype=np.uint8)).save(path)
            self.assertFalse(get_species_gate().check(path)["is_cattle"])
        finally:
            if os.path.exists(path):
                os.remove(path)


class DecisionLogicTests(SimpleTestCase):
    """The thresholds/vetoes, with the two model outputs pinned."""

    def decide(self, imagenet_cattle, imagenet_other, yolox_cow, yolox_other=0.0, top_other=0.0):
        gate = species_gate.SpeciesGate.__new__(species_gate.SpeciesGate)  # skip model loading
        gate._imagenet_scores = lambda rgb: (imagenet_cattle, imagenet_other, top_other)
        gate._yolox_scores = lambda rgb: (yolox_cow, yolox_other)
        with patch.object(species_gate, "_load_rgb", return_value=None):
            return gate.check("ignored.jpg")

    def test_very_confident_imagenet_cattle_accepts_without_running_detector(self):
        result = self.decide(0.85, 0.0, yolox_cow=0.0, yolox_other=0.99)
        self.assertTrue(result["is_cattle"])
        self.assertIsNone(result["yolox_cow"])  # detector never ran

    def test_detector_cow_accepts_when_imagenet_is_unsure(self):
        self.assertTrue(self.decide(0.02, 0.10, yolox_cow=0.80)["is_cattle"])

    def test_neither_model_sees_cattle_rejects(self):
        self.assertFalse(self.decide(0.02, 0.10, yolox_cow=0.10)["is_cattle"])

    def test_veto_when_detector_says_cow_but_imagenet_is_sure_it_is_another_hoofed_animal(self):
        result = self.decide(0.003, 0.55, yolox_cow=0.67)
        self.assertFalse(result["is_cattle"])
        self.assertEqual(result["reason"], "other_animal_veto")

    def test_no_veto_when_imagenet_has_some_cattle_signal(self):
        self.assertTrue(self.decide(0.08, 0.55, yolox_cow=0.67)["is_cattle"])

    def test_detector_overrules_unsure_imagenet_when_it_sees_no_cow_but_another_animal(self):
        result = self.decide(0.48, 0.0, yolox_cow=0.0, yolox_other=0.94)
        self.assertFalse(result["is_cattle"])
        self.assertEqual(result["reason"], "detector_other_animal")

    def test_detector_does_not_overrule_when_it_is_only_moderately_sure_of_another_animal(self):
        # A cow's face close-up that the detector calls "dog 0.85" — below the
        # 0.90 line, so ImageNet's cattle signal stands.
        self.assertTrue(self.decide(0.20, 0.0, yolox_cow=0.0, yolox_other=0.85)["is_cattle"])

    def test_detector_does_not_overrule_when_it_also_sees_a_cow(self):
        self.assertTrue(self.decide(0.40, 0.0, yolox_cow=0.87, yolox_other=0.95)["is_cattle"])

    # --- Veto C: the detector ALONE says cow (ImageNet sees no cattle) ---
    def test_conflict_veto_when_detector_sees_another_animal_as_strongly_as_the_cow(self):
        result = self.decide(0.009, 0.0, yolox_cow=0.888, yolox_other=0.88)  # the hippo's numbers
        self.assertFalse(result["is_cattle"])
        self.assertEqual(result["reason"], "detector_conflict")

    def test_no_conflict_veto_when_the_cow_clearly_beats_the_other_animal(self):
        self.assertTrue(self.decide(0.01, 0.0, yolox_cow=0.97, yolox_other=0.80)["is_cattle"])  # gap 0.17 >= 0.15 margin

    def test_imagenet_confidently_naming_another_animal_vetoes_a_detector_only_cow(self):
        result = self.decide(0.001, 0.0, yolox_cow=0.69, yolox_other=0.24, top_other=0.59)  # the ostrich's numbers
        self.assertFalse(result["is_cattle"])
        self.assertEqual(result["reason"], "imagenet_other_animal")

    def test_a_cow_that_imagenet_mislabels_as_a_hound_at_52_percent_is_still_accepted(self):
        # Real Holstein from the sample set: ImageNet "Walker hound" 0.52, detector cow 0.70.
        self.assertTrue(self.decide(0.011, 0.0, yolox_cow=0.70, yolox_other=0.0, top_other=0.52)["is_cattle"])

    def test_veto_c_does_not_apply_when_imagenet_has_a_cattle_signal(self):
        # ImageNet leaning cattle (>= 0.15) protects the photo from veto C.
        self.assertTrue(self.decide(0.20, 0.0, yolox_cow=0.70, yolox_other=0.85, top_other=0.70)["is_cattle"])


@override_settings(DISEASE_CATTLE_GATE_ENABLED=True, GOOGLE_CLOUD_VISION_API_KEY="")
class QualityIntegrationTests(SimpleTestCase):
    def test_goat_photo_fails_quality_gate_with_not_cattle(self):
        result = LocalOnlyQualityProvider().check(asset("goat_plain.jpg"))
        self.assertFalse(result["passed"])
        self.assertIn("not_cattle", result["issues"])

    def test_cow_photo_passes_quality_gate(self):
        result = LocalOnlyQualityProvider().check(asset("cow_imagenet.jpg"))
        self.assertNotIn("not_cattle", result["issues"])
        self.assertTrue(result["passed"], result["issues"])

    @override_settings(DISEASE_CATTLE_GATE_ENABLED=False)
    def test_gate_can_be_switched_off(self):
        self.assertEqual(species_issues(asset("goat_plain.jpg")), ([], []))

    def test_gate_fails_open_when_models_cannot_load(self):
        with patch("disease_detection.species_gate.get_species_gate", return_value=None):
            blocking, info = species_issues(asset("goat_plain.jpg"))
        self.assertEqual(blocking, [])
        self.assertEqual(info, ["species_check_unavailable"])

    def test_gate_fails_open_when_a_check_raises(self):
        class Boom:
            def check(self, path):
                raise RuntimeError("boom")

        with patch("disease_detection.species_gate.get_species_gate", return_value=Boom()):
            blocking, info = species_issues(asset("goat_plain.jpg"))
        self.assertEqual((blocking, info), ([], ["species_check_unavailable"]))

    def test_info_issue_alone_does_not_fail_an_otherwise_clean_vision_photo(self):
        # "species_check_unavailable" is informational; with Vision approving a
        # clean cow photo it must not turn into a rejection.
        provider = GoogleVisionQualityProvider("test-key")
        with patch("disease_detection.quality.requests.post", side_effect=vision_says_cattle), \
             patch("disease_detection.species_gate.get_species_gate", return_value=None):
            result = provider.check(asset("cow_imagenet.jpg"))
        self.assertTrue(result["passed"], result["issues"])
        self.assertIn("species_check_unavailable", result["issues"])


@override_settings(DISEASE_CATTLE_GATE_ENABLED=True)
class HealthCenterEndpointTests(APITestCase):
    """The standalone check with species=COW selected — the exact situation
    in which a goat/person photo used to be screened."""

    def setUp(self):
        self.user = User.objects.create_user(username="gate_user", password="pass12345", role=User.Role.TRADER)
        self.client.force_authenticate(self.user)

    def post(self, name, classifier, animal_type="COW"):
        """animal_type=None sends NO species at all (what the page does now)."""
        payload = {"image": upload(name)}
        if animal_type is not None:
            payload["animal_type"] = animal_type
        with patch("disease_detection.views.get_disease_classifier", return_value=classifier):
            return self.client.post(reverse("disease_detection:check"), payload)

    # --- The Health Center page no longer has a species dropdown: it sends only the photo ---
    @override_settings(GOOGLE_CLOUD_VISION_API_KEY="")
    def test_no_species_sent_goat_is_not_screened_and_classifier_never_called(self):
        classifier = RecordingClassifier()
        response = self.post("goat_plain.jpg", classifier, animal_type=None)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["result"], "NOT_SCREENED")
        self.assertIn("not_cattle", response.data["quality_issues"])
        self.assertEqual(classifier.calls, 0)

    @override_settings(GOOGLE_CLOUD_VISION_API_KEY="")
    def test_no_species_sent_cow_is_screened(self):
        classifier = RecordingClassifier()
        response = self.post("cow_imagenet.jpg", classifier, animal_type=None)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["result"], "HEALTHY")
        self.assertEqual(classifier.calls, 1)

    @override_settings(GOOGLE_CLOUD_VISION_API_KEY="")
    def test_no_species_sent_random_non_animal_photo_is_not_screened(self):
        # The panel scenario: a random phone photo (noise stands in for "paper / wall").
        rng = np.random.RandomState(11)
        path = os.path.join(ASSETS, "_panel_tmp.jpg")
        try:
            Image.fromarray(rng.randint(0, 255, (320, 320, 3), dtype=np.uint8)).save(path)
            with open(path, "rb") as f:
                payload = {"image": SimpleUploadedFile("paper.jpg", f.read(), content_type="image/jpeg")}
            classifier = RecordingClassifier()
            with patch("disease_detection.views.get_disease_classifier", return_value=classifier):
                response = self.client.post(reverse("disease_detection:check"), payload)
        finally:
            if os.path.exists(path):
                os.remove(path)
        self.assertEqual(response.data["result"], "NOT_SCREENED")
        self.assertEqual(classifier.calls, 0)

    @override_settings(GOOGLE_CLOUD_VISION_API_KEY="")
    def test_goat_with_cow_selected_is_not_screened_and_classifier_is_never_called(self):
        classifier = RecordingClassifier()
        response = self.post("goat_plain.jpg", classifier)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["result"], "NOT_SCREENED")
        self.assertFalse(response.data["quality_passed"])
        self.assertIn("not_cattle", response.data["quality_issues"])
        self.assertEqual(response.data["model_version"], "species-not-cattle")
        self.assertEqual(classifier.calls, 0)

    @override_settings(GOOGLE_CLOUD_VISION_API_KEY="")
    def test_cow_reaches_the_classifier(self):
        classifier = RecordingClassifier()
        response = self.post("cow_imagenet.jpg", classifier)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(classifier.calls, 1)
        self.assertEqual(response.data["result"], "HEALTHY")
        self.assertNotIn("not_cattle", response.data["quality_issues"])

    @override_settings(GOOGLE_CLOUD_VISION_API_KEY="test-key-present", DISEASE_QUALITY_USE_VISION=True)
    def test_goat_is_still_blocked_when_google_vision_wrongly_approves_it(self):
        # THE layered-defence test: Vision says "Cattle / Dairy cow / Bovine"
        # for a goat. Before the local gate this went straight to the model.
        classifier = RecordingClassifier()
        with patch("disease_detection.quality.requests.post", side_effect=vision_says_cattle):
            response = self.post("goat_plain.jpg", classifier)
        self.assertEqual(response.data["result"], "NOT_SCREENED")
        self.assertIn("not_cattle", response.data["quality_issues"])
        self.assertEqual(classifier.calls, 0)

    @override_settings(GOOGLE_CLOUD_VISION_API_KEY="test-key-present", DISEASE_QUALITY_USE_VISION=True)
    def test_cow_still_passes_when_google_vision_and_local_gate_agree(self):
        classifier = RecordingClassifier()
        with patch("disease_detection.quality.requests.post", side_effect=vision_says_cattle):
            response = self.post("cow_imagenet.jpg", classifier)
        self.assertEqual(response.data["result"], "HEALTHY")
        self.assertEqual(classifier.calls, 1)

    # --- Vision is NOT a dependency (key in .env alone no longer enables it) ---
    @override_settings(GOOGLE_CLOUD_VISION_API_KEY="key-is-in-env", DISEASE_QUALITY_USE_VISION=False)
    def test_a_vision_key_alone_does_not_make_vision_a_dependency(self):
        from .quality import get_quality_provider

        self.assertIsInstance(get_quality_provider(), LocalOnlyQualityProvider)

    @override_settings(GOOGLE_CLOUD_VISION_API_KEY="key-is-in-env", DISEASE_QUALITY_USE_VISION=False)
    def test_a_google_outage_cannot_block_a_real_cow_and_never_helps_a_goat(self):
        classifier = RecordingClassifier()
        with patch("disease_detection.quality.requests.post", side_effect=RuntimeError("Google is down")) as vision_call:
            cow = self.post("cow_imagenet.jpg", classifier)
            goat = self.post("goat_plain.jpg", classifier)
        self.assertEqual(cow.data["result"], "HEALTHY")  # not blocked by the "outage"
        self.assertEqual(goat.data["result"], "NOT_SCREENED")  # still caught, locally
        vision_call.assert_not_called()  # Google was never even contacted
        self.assertEqual(classifier.calls, 1)

    @override_settings(GOOGLE_CLOUD_VISION_API_KEY="")
    def test_declaring_a_non_cow_species_still_short_circuits_before_everything(self):
        classifier = RecordingClassifier()
        response = self.post("cow_imagenet.jpg", classifier, animal_type="GOAT")
        self.assertEqual(response.data["result"], "NOT_SCREENED")
        self.assertEqual(response.data["model_version"], "species-out-of-scope")
        self.assertEqual(classifier.calls, 0)

    @override_settings(GOOGLE_CLOUD_VISION_API_KEY="", DISEASE_CATTLE_GATE_ENABLED=False)
    def test_with_the_gate_off_a_goat_reaches_the_classifier(self):
        classifier = RecordingClassifier()
        self.post("goat_plain.jpg", classifier)
        self.assertEqual(classifier.calls, 1)


@override_settings(DISEASE_CATTLE_GATE_ENABLED=True, GOOGLE_CLOUD_VISION_API_KEY="")
class ListingScreeningTests(TestCase):
    """A seller can tick 'cow' and upload a goat photo — the badge must
    not be a confident Healthy/LSD/FMD for it."""

    def make_listing(self, image_name):
        seller = User.objects.create_user(username=f"s_{image_name}", password="pass12345", role=User.Role.TRADER)
        listing = Listing.objects.create(
            seller=seller, title="Test", animal_type=Listing.AnimalType.COW, age_months=24, weight_kg=300,
            purpose=Listing.Purpose.DAIRY, starting_price=100000, location="Lahore", status=Listing.Status.ACTIVE,
        )
        ListingImage.objects.create(listing=listing, image=upload(image_name), is_primary=True)
        return listing

    def test_goat_photo_on_a_cow_listing_is_not_screened_and_not_classified(self):
        listing = self.make_listing("goat_plain.jpg")
        classifier = RecordingClassifier()
        with patch("disease_detection.classifier.get_disease_classifier", return_value=classifier):
            run_automatic_health_screening(listing)
        listing.refresh_from_db()
        self.assertEqual(listing.health_status, Listing.HealthStatus.NOT_SCREENED)
        self.assertIsNone(listing.health_confidence_score)
        self.assertEqual(classifier.calls, 0)
        report = DiseaseReport.objects.get(listing=listing)
        self.assertEqual(report.model_version, "species-not-cattle")
        self.assertIn("not_cattle", report.quality_issues)

    def test_cow_photo_on_a_cow_listing_is_classified(self):
        listing = self.make_listing("cow_imagenet.jpg")
        classifier = RecordingClassifier()
        with patch("disease_detection.classifier.get_disease_classifier", return_value=classifier):
            run_automatic_health_screening(listing)
        listing.refresh_from_db()
        self.assertEqual(listing.health_status, Listing.HealthStatus.HEALTHY)
        self.assertEqual(classifier.calls, 1)
