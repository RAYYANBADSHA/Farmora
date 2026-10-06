import io
import shutil
import tempfile

import numpy as np
from django.test import override_settings
from django.urls import reverse
from PIL import Image
from rest_framework.test import APITestCase

from listings.models import Listing
from users.models import User
from .classifier import (
    StubDiseaseClassifier,
    extract_features,
    get_disease_classifier,
    reset_classifier_cache,
)
from .models import DiseaseReport
from .quality import GoogleVisionQualityProvider, StubImageQualityProvider


def make_test_image(color=(120, 90, 60)):
    """
    A small JPEG with real pixel-level texture — enough for
    extract_features to run against, AND enough to pass the local blur
    gate (see quality.py's BlurDetector). A genuinely solid-color image
    has zero Laplacian variance, i.e. it IS indistinguishable from
    "extremely blurry" by that metric — correctly so, a flat color is
    not a photo of anything. Earlier test images here were solid color,
    which worked before BlurDetector existed but would now get every one
    of these tests' checks rejected at the quality gate before ever
    reaching the classifier. Deterministic noise (seeded) keeps output
    reproducible across runs rather than actually random.
    """
    rng = np.random.RandomState(42)
    arr = np.full((300, 300, 3), color, dtype=np.uint8)
    noise = rng.randint(-25, 25, size=(300, 300, 3))
    arr = np.clip(arr.astype(int) + noise, 0, 255).astype(np.uint8)
    image = Image.fromarray(arr, mode="RGB")
    buf = io.BytesIO()
    image.save(buf, format="JPEG")
    buf.seek(0)
    buf.name = "test.jpg"
    return buf


class ExtractFeaturesTests(APITestCase):
    def test_extract_features_returns_consistent_shape(self):
        with tempfile.NamedTemporaryFile(suffix=".jpg") as f:
            make_test_image().seek(0)
            img = make_test_image()
            f.write(img.read())
            f.flush()
            features = extract_features(f.name)
        # 32+32+32 (HSV histograms) + 26 (LBP) + 5 (GLCM: contrast,
        # homogeneity, energy, correlation, dissimilarity) + 1 (edge
        # density) = 128
        self.assertEqual(features.shape, (128,))
        self.assertFalse(np.isnan(features).any())


class StubProviderTests(APITestCase):
    def test_stub_classifier_returns_inconclusive_not_a_fake_diagnosis(self):
        result = StubDiseaseClassifier().predict("irrelevant-path")
        self.assertEqual(result["result"], "INCONCLUSIVE")
        self.assertEqual(result["confidence"], 0.0)
        self.assertTrue(result["is_stub"])

    def test_stub_quality_provider_passes_everything_but_says_unchecked(self):
        result = StubImageQualityProvider().check("irrelevant-path")
        self.assertTrue(result["passed"])
        self.assertFalse(result["checked"])  # honest: nothing was actually verified

    def test_get_disease_classifier_defaults_to_stub_with_no_model_path(self):
        reset_classifier_cache()
        # Both explicitly pointed at nothing — a bare DISEASE_MODEL_PATH=""
        # alone isn't enough to force the stub, since get_disease_classifier
        # falls back to the shipped torch model's default path when
        # DISEASE_MODEL_TORCH_PATH isn't set (see classifier.py); this
        # test is specifically about the "nothing configured anywhere"
        # floor, not about the shipped model being absent.
        with override_settings(DISEASE_MODEL_PATH="", DISEASE_MODEL_TORCH_PATH="/nonexistent"):
            classifier = get_disease_classifier()
        self.assertIsInstance(classifier, StubDiseaseClassifier)
        reset_classifier_cache()

    def test_get_disease_classifier_prefers_torch_model_when_available(self):
        """
        This is the one test in the suite whose outcome legitimately
        depends on whether torch is installed in the environment running
        it — everything else pins behavior; this documents the split.
        On a real deployment (torch in requirements.txt, normal internet
        access — see requirements.txt's comment on why this sandbox's
        constraints don't apply there), this resolves to
        TorchDiseaseClassifier. In an environment without torch
        installed, it should still degrade to the legacy/stub chain
        rather than raising — that's the actual thing being verified
        here, since the accuracy claim itself is already covered by
        model_data/torch_v1/training_report.json, not by this test.
        """
        reset_classifier_cache()
        with override_settings(DISEASE_MODEL_PATH="", DISEASE_MODEL_TORCH_PATH=""):
            classifier = get_disease_classifier()
        try:
            import torch  # noqa: F401
            from .classifier import TorchDiseaseClassifier
            self.assertIsInstance(classifier, TorchDiseaseClassifier)
        except ImportError:
            self.assertIsInstance(classifier, StubDiseaseClassifier)
        reset_classifier_cache()


# These tests exercise the pipeline PLUMBING with synthetic noise photos, which the
# cattle-only species gate would (correctly) reject — the gate has its own tests in
# disease_detection/tests_species_gate.py.
@override_settings(DISEASE_CATTLE_GATE_ENABLED=False)
class DiseaseCheckViewTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="farmer1", password="pass12345", role=User.Role.TRADER)
        self.other_user = User.objects.create_user(username="farmer2", password="pass12345", role=User.Role.TRADER)
        self.listing = Listing.objects.create(
            seller=self.user, title="Healthy cow", animal_type="COW", age_months=24,
            weight_kg=300, purpose="DAIRY", starting_price=100000, location="Lahore",
            status=Listing.Status.ACTIVE,
        )

    def test_check_requires_login(self):
        # Product decision: both Disease Check and Diet Advisor now
        # require an account before they'll run at all, reversing the
        # earlier "open to browse" design.
        response = self.client.post(reverse("disease_detection:check"), {"image": make_test_image()})
        self.assertEqual(response.status_code, 401)

    def test_standalone_check_does_not_require_a_listing(self):
        self.client.force_authenticate(self.user)
        # Force the stub explicitly — a real torch/legacy model resolving
        # here would still be a legitimate, non-stub INCONCLUSIVE-or-not
        # result; this test is about the *shape* of a standalone check
        # (no listing attached), not about which classifier happens to be
        # configured, so pin it rather than let it vary with environment.
        reset_classifier_cache()
        with override_settings(DISEASE_MODEL_TORCH_PATH="/nonexistent", DISEASE_MODEL_PATH="",
                                GOOGLE_CLOUD_VISION_API_KEY=""):
            response = self.client.post(
                reverse("disease_detection:check"), {"image": make_test_image(), "animal_type": "COW"}
            )
        reset_classifier_cache()
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.data["listing"])
        self.assertTrue(response.data["is_stub_result"])
        self.assertEqual(response.data["result"], "INCONCLUSIVE")

    def test_listing_field_is_explicitly_rejected_not_silently_ignored(self):
        """
        This used to be `test_check_attached_to_own_listing_updates_
        listing_health_status` — posting `listing` alongside an
        independently-uploaded image used to write straight to that
        listing's health_status, which is exactly the manipulation route
        closed in serializers.py (a seller could screen a healthy
        animal's photo and attach the pass to a different listing). The
        field is now rejected outright, not silently dropped, so an old
        API client finds out immediately rather than believing the
        attach still worked.
        """
        self.client.force_authenticate(self.user)
        response = self.client.post(
            reverse("disease_detection:check"),
            {"image": make_test_image(), "animal_type": "COW", "listing": str(self.listing.id)},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("listing", response.data)

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.health_status, "PENDING")  # untouched — created without images/screening

    def test_report_appears_in_my_reports(self):
        self.client.force_authenticate(self.user)
        self.client.post(reverse("disease_detection:check"), {"image": make_test_image(), "animal_type": "COW"})
        response = self.client.get(reverse("disease_detection:mine"))
        count = response.data["count"] if isinstance(response.data, dict) else len(response.data)
        self.assertEqual(count, 1)

    def test_only_seller_or_consulting_vet_can_view_listing_reports(self):
        # The report now comes from automatic screening at listing
        # creation (listings/health_screening.py), not from posting to
        # this endpoint with a listing id — see
        # listings/tests_health_screening.py for the screening behavior
        # itself; this test is only about who can view the resulting
        # history for a given listing.
        from django.core.files.uploadedfile import SimpleUploadedFile
        from listings.health_screening import run_automatic_health_screening
        from listings.models import ListingImage

        image_bytes = make_test_image()
        uploaded = SimpleUploadedFile("t.jpg", image_bytes.read(), content_type="image/jpeg")
        ListingImage.objects.create(listing=self.listing, image=uploaded, is_primary=True)
        run_automatic_health_screening(self.listing)

        # A random other user (not the seller, no appointment) is denied
        self.client.force_authenticate(self.other_user)
        response = self.client.get(
            reverse("disease_detection:listing-reports", args=[self.listing.id])
        )
        self.assertEqual(response.status_code, 403)

        # The seller can see their own listing's reports
        self.client.force_authenticate(self.user)
        response = self.client.get(
            reverse("disease_detection:listing-reports", args=[self.listing.id])
        )
        self.assertEqual(response.status_code, 200)
        count = response.data["count"] if isinstance(response.data, dict) else len(response.data)
        self.assertEqual(count, 1)


class TrainedModelSmokeTest(APITestCase):
    """
    Trains a tiny real model on synthetic images to prove the training
    pipeline + TrainedDiseaseClassifier inference path actually works end
    to end — not just that the stub works. This is the test that would
    catch a real bug in extract_features/train_disease_model/classifier
    before you ever run it against the real Kaggle datasets.
    """

    def test_train_and_load_a_real_model_end_to_end(self):
        from sklearn.ensemble import RandomForestClassifier
        import joblib

        tmpdir = tempfile.mkdtemp()
        try:
            # Two visually distinct synthetic classes so the classifier
            # has something learnable — real accuracy on real photos is
            # what train_disease_model reports when you run it for real.
            healthy_features = [extract_features_from_color((200, 200, 200), tmpdir) for _ in range(15)]
            lsd_features = [extract_features_from_color((40, 40, 40), tmpdir) for _ in range(15)]

            X = np.array(healthy_features + lsd_features)
            y = np.array(["HEALTHY"] * 15 + ["LSD"] * 15)

            model = RandomForestClassifier(n_estimators=20, random_state=42)
            model.fit(X, y)

            model_path = f"{tmpdir}/test_model.joblib"
            joblib.dump({"classes": ["HEALTHY", "LSD"], "model": model, "model_version": "test-v0"}, model_path)

            reset_classifier_cache()
            # DISEASE_MODEL_TORCH_PATH is pointed at nothing so the shipped torch
            # model doesn't win the resolution order — this test is about the
            # legacy joblib path.
            with override_settings(DISEASE_MODEL_PATH=model_path, DISEASE_MODEL_TORCH_PATH="/nonexistent"):
                classifier = get_disease_classifier()
                from .classifier import TrainedDiseaseClassifier
                self.assertIsInstance(classifier, TrainedDiseaseClassifier)

                test_image_path = f"{tmpdir}/predict_test.jpg"
                Image.new("RGB", (300, 300), color=(200, 200, 200)).save(test_image_path)
                result = classifier.predict(test_image_path)

            self.assertFalse(result["is_stub"])
            self.assertIn(result["result"], ["HEALTHY", "LSD", "INCONCLUSIVE"])
            self.assertIn("HEALTHY", result["probabilities"])
            self.assertIn("LSD", result["probabilities"])
        finally:
            reset_classifier_cache()
            shutil.rmtree(tmpdir, ignore_errors=True)


def extract_features_from_color(color, tmpdir):
    path = f"{tmpdir}/{color}.jpg"
    Image.new("RGB", (300, 300), color=color).save(path)
    return extract_features(path)


@override_settings(DISEASE_CATTLE_GATE_ENABLED=False)
class RobustnessTests(APITestCase):
    """
    The evaluator-facing tests — this endpoint gets prodded with all
    kinds of unexpected input during a live demo, and none of it should
    ever surface as a raw 500. Each test here corresponds to a specific
    failure mode found by tracing the code, not a hypothetical.
    """

    def setUp(self):
        self.user = User.objects.create_user(username="robustness_tester", password="pass12345", role=User.Role.TRADER)
        self.client.force_authenticate(self.user)

    def make_corrupted_but_header_valid_jpeg(self):
        """A JPEG with a real header (passes Django/DRF's ImageField
        validation, which only opens + verifies the header via Pillow)
        but truncated/corrupted body data (fails when actually decoded
        by cv2.imread downstream). This is the specific gap between
        'passes upload validation' and 'is actually readable' that the
        defensive wrapper in views.py exists to catch."""
        buf = io.BytesIO()
        Image.new("RGB", (300, 300)).save(buf, format="JPEG")
        full_bytes = buf.getvalue()
        truncated = full_bytes[: len(full_bytes) // 3]  # chop off most of the body
        result = io.BytesIO(truncated)
        result.name = "corrupted.jpg"
        return result

    def test_corrupted_image_returns_graceful_result_not_a_crash(self):
        response = self.client.post(
            reverse("disease_detection:check"),
            {"image": self.make_corrupted_but_header_valid_jpeg()},
        )
        # Either DRF's own validation catches it (400) or it passes
        # validation and our defensive wrapper catches it downstream
        # (201, INCONCLUSIVE) — either is fine. A 500 is the only
        # unacceptable outcome, which is what this test actually guards.
        self.assertIn(response.status_code, [201, 400])
        if response.status_code == 201:
            self.assertEqual(response.data["result"], "INCONCLUSIVE")

    def test_oversized_image_rejected_with_clear_message_not_a_crash(self):
        from disease_detection.serializers import MAX_IMAGE_SIZE_BYTES

        # A real (valid) image, just padded past the size limit —
        # exercises the size check specifically, not image validity.
        buf = io.BytesIO()
        Image.new("RGB", (300, 300)).save(buf, format="JPEG")
        oversized = buf.getvalue() + b"\x00" * (MAX_IMAGE_SIZE_BYTES + 1024)
        result = io.BytesIO(oversized)
        result.name = "huge.jpg"

        response = self.client.post(reverse("disease_detection:check"), {"image": result})
        self.assertEqual(response.status_code, 400)
        self.assertIn("image", response.data)

    def test_broken_model_file_falls_back_to_stub_not_a_crash(self):
        # Simulates the exact risk flagged in classifier.py's docstring —
        # a DISEASE_MODEL_PATH pointing at a file that exists but isn't a
        # valid/compatible model bundle (version mismatch, corruption,
        # wrong file entirely).
        tmpdir = tempfile.mkdtemp()
        try:
            bad_model_path = f"{tmpdir}/not_actually_a_model.joblib"
            with open(bad_model_path, "w") as f:
                f.write("this is not a pickle file")

            reset_classifier_cache()
            # Torch path disabled too, so the fallback chain really ends at the stub.
            with override_settings(DISEASE_MODEL_PATH=bad_model_path, DISEASE_MODEL_TORCH_PATH="/nonexistent"):
                classifier = get_disease_classifier()
                self.assertIsInstance(classifier, StubDiseaseClassifier)

                # And the endpoint itself still works end to end, using
                # the stub it fell back to — not a 500.
                response = self.client.post(
                    reverse("disease_detection:check"), {"image": make_test_image(), "animal_type": "COW"}
                )
                self.assertEqual(response.status_code, 201)
                self.assertEqual(response.data["result"], "INCONCLUSIVE")
        finally:
            reset_classifier_cache()
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_quality_provider_raising_unexpectedly_still_returns_a_result(self):
        # Simulates a bug in a quality provider itself (not just a
        # network failure, which GoogleVisionQualityProvider already
        # handles internally) — the outer defensive wrapper in
        # DiseaseCheckView._run_quality_check should catch this too.
        from unittest.mock import patch

        with patch("disease_detection.views.get_quality_provider") as mock_provider:
            mock_provider.return_value.check.side_effect = RuntimeError("simulated bug")
            response = self.client.post(
                reverse("disease_detection:check"), {"image": make_test_image(), "animal_type": "COW"}
            )

        self.assertEqual(response.status_code, 201)  # not 500
        self.assertIn(response.data["result"], ["HEALTHY", "LSD", "FMD", "INCONCLUSIVE"])


# These tests exercise the pipeline PLUMBING with synthetic noise photos, which the
# cattle-only species gate would (correctly) reject — the gate has its own tests in
# disease_detection/tests_species_gate.py.
# Vision is opt-in (DISEASE_QUALITY_USE_VISION, default False); these tests are about the Vision path.
@override_settings(DISEASE_CATTLE_GATE_ENABLED=False, DISEASE_QUALITY_USE_VISION=True)
class VisionQualityGateIncidentTests(APITestCase):
    """
    Regression tests for a real production incident: a photo of a human
    foot was classified FMD-positive at 99.93% confidence because it
    passed the quality gate. See GoogleVisionQualityProvider's class
    docstring in quality.py for the full root-cause writeup. These tests
    mock requests.post because this sandbox cannot call the real Vision
    API — they verify the *logic* fix (label matching, exclusion list,
    fallback behavior) against the label set Vision most plausibly
    returned for that photo, not the live API itself. The actual key's
    behavior should still be spot-checked against a handful of real
    non-animal photos (a human hand, a car, a blank wall) periodically.
    """

    def _vision_response(self, labels, violence="VERY_UNLIKELY"):
        return {
            "responses": [{
                "labelAnnotations": [{"description": l, "score": 0.9} for l in labels],
                "safeSearchAnnotation": {"violence": violence},
            }]
        }

    def test_human_foot_photo_is_rejected_not_passed_through(self):
        """
        The actual incident. Vision's general-purpose label detection
        plausibly returned something like ["Skin", "Foot", "Toe",
        "Mammal", "Organism"] for a close-up human foot photo — "Mammal"
        being the kind of generic taxonomic label that used to slip past
        the old ANIMAL_LABELS check. This must now fail.
        """
        provider = GoogleVisionQualityProvider(api_key="test-key")
        mock_response_data = self._vision_response(["Skin", "Foot", "Toe", "Mammal", "Nail", "Organism"])

        import unittest.mock as mock
        with mock.patch("disease_detection.quality.requests.post") as mock_post:
            mock_post.return_value.raise_for_status.return_value = None
            mock_post.return_value.json.return_value = mock_response_data
            with tempfile.NamedTemporaryFile(suffix=".jpg") as tmp:
                make_test_image().seek(0)
                img = make_test_image()
                tmp.write(img.read())
                tmp.flush()
                result = provider.check(tmp.name)

        self.assertFalse(result["passed"], "human foot photo must be rejected by the quality gate")
        self.assertIn("human_subject_detected", result["issues"])

    def test_generic_mammal_label_alone_no_longer_passes(self):
        """The narrower regression: "Mammal" with no human indicators and
        no specific livestock term either should also not pass — it's
        too generic to confirm livestock, not just too generic to rule
        out humans."""
        provider = GoogleVisionQualityProvider(api_key="test-key")
        mock_response_data = self._vision_response(["Mammal", "Organism", "Vertebrate"])

        import unittest.mock as mock
        with mock.patch("disease_detection.quality.requests.post") as mock_post:
            mock_post.return_value.raise_for_status.return_value = None
            mock_post.return_value.json.return_value = mock_response_data
            with tempfile.NamedTemporaryFile(suffix=".jpg") as tmp:
                img = make_test_image()
                tmp.write(img.read())
                tmp.flush()
                result = provider.check(tmp.name)

        self.assertFalse(result["passed"])
        self.assertIn("no_animal_detected", result["issues"])

    def test_real_cattle_labels_still_pass(self):
        """The fix must not have overcorrected into rejecting real cattle
        photos — this is the false-negative check on the other side."""
        provider = GoogleVisionQualityProvider(api_key="test-key")
        mock_response_data = self._vision_response(["Cattle", "Cow", "Pasture", "Grassland", "Dairy cow"])

        import unittest.mock as mock
        with mock.patch("disease_detection.quality.requests.post") as mock_post:
            mock_post.return_value.raise_for_status.return_value = None
            mock_post.return_value.json.return_value = mock_response_data
            with tempfile.NamedTemporaryFile(suffix=".jpg") as tmp:
                img = make_test_image()
                tmp.write(img.read())
                tmp.flush()
                result = provider.check(tmp.name)

        self.assertTrue(result["passed"], f"real cattle photo wrongly rejected: {result['issues']}")

    def test_vision_api_failure_fails_closed_on_a_blank_image(self):
        provider = GoogleVisionQualityProvider(api_key="test-key")

        import unittest.mock as mock
        import requests
        with mock.patch("disease_detection.quality.requests.post", side_effect=requests.ConnectionError("simulated")):
            blank = Image.new("RGB", (300, 300), (128, 128, 128))
            with tempfile.NamedTemporaryFile(suffix=".jpg") as tmp:
                blank.save(tmp.name)
                result = provider.check(tmp.name)

        self.assertEqual(result["provider"], "vision_error_fail_closed")
        self.assertFalse(result["passed"])

    def test_vision_api_failure_fails_closed_even_on_a_normal_sharp_photo(self):
        """
        THIRD production incident, and the actual bug: a human foot photo
        — sharp, well-lit, normal aspect ratio — got a 99.93%-confidence
        FMD result even with the human-exclusion label list in place from
        the second fix. Root cause: when Vision's request itself fails,
        the old fallback ran the classifier anyway as long as the (very
        weak) local heuristic passed — which it does for almost any
        normal, non-blank photo, human feet included. A sharp, well-lit,
        normal-aspect-ratio photo — i.e. a human foot photo, or any other
        non-blank image — MUST now fail the quality gate whenever Vision
        itself fails, regardless of what the weak local checks say.
        """
        provider = GoogleVisionQualityProvider(api_key="test-key")

        import unittest.mock as mock
        import requests
        with mock.patch("disease_detection.quality.requests.post", side_effect=requests.Timeout("simulated")):
            # Deliberately NOT blank and NOT an extreme aspect ratio —
            # this is exactly the kind of photo the old fallback let
            # through, because LocalAnimalPresenceHeuristic has no way to
            # tell a sharp foot photo from a sharp cattle photo.
            sharp_normal_photo = make_test_image()
            with tempfile.NamedTemporaryFile(suffix=".jpg") as tmp:
                tmp.write(sharp_normal_photo.read())
                tmp.flush()
                result = provider.check(tmp.name)

        self.assertFalse(result["passed"], "a Vision failure must fail closed regardless of local-check outcome")
        self.assertEqual(result["provider"], "vision_error_fail_closed")

    def test_vision_failure_end_to_end_never_reaches_the_classifier(self):
        """Same incident, exercised through the real view, confirming the
        classifier is never even called — not just that the quality
        result object looks right in isolation."""
        from unittest.mock import patch
        import requests as requests_module

        user = User.objects.create_user(username="vision_fail_tester", password="pass12345", role=User.Role.TRADER)
        self.client.force_authenticate(user)

        with patch("disease_detection.quality.requests.post", side_effect=requests_module.Timeout("simulated")), \
             patch("disease_detection.classifier.get_disease_classifier") as mock_classifier, \
             override_settings(GOOGLE_CLOUD_VISION_API_KEY="test-key-present"):
            response = self.client.post(
                reverse("disease_detection:check"),
                {"image": make_test_image(), "animal_type": "COW"},
            )
            mock_classifier.assert_not_called()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["result"], "INCONCLUSIVE")

    def test_goat_labels_are_rejected_by_the_quality_gate(self):
        """
        Second real production incident: a goat photo returned "Healthy"
        at 99.99% confidence via the standalone check. This is the
        defense-in-depth layer (Vision's own species labels) — the
        PRIMARY fix is the deterministic animal_type gate tested in
        SpeciesGateStandaloneCheckTests below, which doesn't depend on
        Vision at all. Both must independently catch this.
        """
        provider = GoogleVisionQualityProvider(api_key="test-key")
        mock_response_data = self._vision_response(["Goat", "Horn", "Grass", "Pasture", "Livestock"])

        import unittest.mock as mock
        with mock.patch("disease_detection.quality.requests.post") as mock_post:
            mock_post.return_value.raise_for_status.return_value = None
            mock_post.return_value.json.return_value = mock_response_data
            with tempfile.NamedTemporaryFile(suffix=".jpg") as tmp:
                img = make_test_image()
                tmp.write(img.read())
                tmp.flush()
                result = provider.check(tmp.name)

        self.assertFalse(result["passed"], "goat photo must be rejected — model is cattle-only")
        self.assertIn("non_cattle_species_detected", result["issues"])


# These tests exercise the pipeline PLUMBING with synthetic noise photos, which the
# cattle-only species gate would (correctly) reject — the gate has its own tests in
# disease_detection/tests_species_gate.py.
@override_settings(DISEASE_CATTLE_GATE_ENABLED=False)
class SpeciesGateStandaloneCheckTests(APITestCase):
    """
    The PRIMARY fix for the goat incident: a required, enforced
    animal_type field on the standalone check, checked before the
    classifier (or even the quality gate) ever runs — deterministic, not
    dependent on Vision correctly labeling the photo. See species.py.
    """

    def setUp(self):
        self.user = User.objects.create_user(username="species_tester", password="pass12345", role=User.Role.TRADER)
        self.client.force_authenticate(self.user)

    def test_invalid_animal_type_is_rejected(self):
        response = self.client.post(
            reverse("disease_detection:check"),
            {"image": make_test_image(), "animal_type": "DOG"},
        )
        self.assertEqual(response.status_code, 400)

    def test_goat_selected_returns_not_screened_without_calling_classifier(self):
        from unittest.mock import patch
        with patch("disease_detection.classifier.get_disease_classifier") as mock_get, \
             patch("disease_detection.quality.get_quality_provider") as mock_quality:
            response = self.client.post(
                reverse("disease_detection:check"),
                {"image": make_test_image(), "animal_type": "GOAT"},
            )
            mock_get.assert_not_called()
            mock_quality.assert_not_called()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["result"], "NOT_SCREENED")
        self.assertFalse(response.data["is_stub_result"])

    def test_every_non_cow_species_returns_not_screened(self):
        for species in ["BUFFALO", "SHEEP", "CAMEL", "OTHER"]:
            response = self.client.post(
                reverse("disease_detection:check"),
                {"image": make_test_image(), "animal_type": species},
            )
            self.assertEqual(response.status_code, 201, msg=f"failed for {species}")
            self.assertEqual(response.data["result"], "NOT_SCREENED", msg=f"failed for {species}")

    def test_cow_selected_still_runs_the_real_pipeline(self):
        reset_classifier_cache()
        with override_settings(DISEASE_MODEL_TORCH_PATH="/nonexistent", DISEASE_MODEL_PATH="",
                                GOOGLE_CLOUD_VISION_API_KEY=""):
            response = self.client.post(
                reverse("disease_detection:check"),
                {"image": make_test_image(), "animal_type": "COW"},
            )
        reset_classifier_cache()
        self.assertEqual(response.status_code, 201)
        self.assertNotEqual(response.data["result"], "NOT_SCREENED")
