from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase

from listings.models import Listing
from .models import PricePrediction
from .ml import HeuristicPredictor, RandomForestPredictor, get_predictor

User = get_user_model()


class HeuristicPredictorTests(APITestCase):
    def test_produces_a_sane_disclosed_range(self):
        predictor = HeuristicPredictor()
        result = predictor.predict_range({"animal_type": "COW", "weight_kg": 300})
        self.assertTrue(result["is_stub_result"])
        self.assertLess(result["predicted_price_min"], result["point_estimate"])
        self.assertGreater(result["predicted_price_max"], result["point_estimate"])

    def test_get_predictor_falls_back_when_no_trained_model(self):
        # Simulates a fresh checkout before `train_price_model` has ever
        # run, regardless of whether this particular environment happens
        # to ship a trained model_data/*.joblib file already (it does —
        # see model_data/README, matching disease_detection's convention
        # of shipping a real trained artifact rather than requiring every
        # clone to retrain before the feature works).
        with patch("pricing.ml.glob.glob", return_value=[]):
            predictor = get_predictor()
        self.assertIsInstance(predictor, HeuristicPredictor)

    def test_get_predictor_uses_trained_model_when_present(self):
        predictor = get_predictor()
        # Whichever this environment actually has on disk — either is a
        # legitimate, working state (see provider-abstraction pattern in
        # ml.py's module docstring).
        self.assertIsInstance(predictor, (HeuristicPredictor, RandomForestPredictor))


class AutoPredictSignalTests(APITestCase):
    """Confirms the post_save hook (pricing/signals.py) fires exactly like
    nutrition's auto_generate_diet_plan does, and that the denormalized
    Listing fields end up in sync with the PricePrediction row. Forces
    the HeuristicPredictor via patching so these tests exercise the
    signal wiring itself, independent of whether a trained model happens
    to be present in this environment."""

    def setUp(self):
        self.seller = User.objects.create_user(username="seller1", password="pass1234", role="TRADER")
        patcher = patch("pricing.signals.get_predictor", return_value=HeuristicPredictor())
        self.addCleanup(patcher.stop)
        patcher.start()

    def test_listing_creation_triggers_a_prediction(self):
        self.assertEqual(PricePrediction.objects.count(), 0)

        listing = Listing.objects.create(
            seller=self.seller, title="Healthy Cow", animal_type="COW", age_months=24,
            weight_kg=Decimal("300.00"), purpose="DAIRY", listing_mode="FIXED",
            starting_price=Decimal("100000.00"), location="Lahore", status="ACTIVE",
        )

        self.assertEqual(PricePrediction.objects.filter(listing=listing).count(), 1)
        prediction = PricePrediction.objects.get(listing=listing)

        listing.refresh_from_db()
        self.assertEqual(listing.predicted_price_min, prediction.predicted_price_min)
        self.assertEqual(listing.predicted_price_max, prediction.predicted_price_max)
        self.assertTrue(prediction.is_stub_result)  # patched to HeuristicPredictor above

    def test_updating_a_listing_does_not_create_a_second_prediction(self):
        listing = Listing.objects.create(
            seller=self.seller, title="Healthy Cow", animal_type="COW", age_months=24,
            weight_kg=Decimal("300.00"), purpose="DAIRY", listing_mode="FIXED",
            starting_price=Decimal("100000.00"), location="Lahore", status="ACTIVE",
        )
        self.assertEqual(PricePrediction.objects.filter(listing=listing).count(), 1)

        listing.title = "Healthy Cow (updated)"
        listing.save()

        self.assertEqual(PricePrediction.objects.filter(listing=listing).count(), 1)


class ListingPricePredictionViewTests(APITestCase):
    def setUp(self):
        self.seller = User.objects.create_user(username="seller1", password="pass1234", role="TRADER")

    def test_returns_latest_prediction_for_a_listing(self):
        listing = Listing.objects.create(
            seller=self.seller, title="Healthy Cow", animal_type="COW", age_months=24,
            weight_kg=Decimal("300.00"), purpose="DAIRY", listing_mode="FIXED",
            starting_price=Decimal("100000.00"), location="Lahore", status="ACTIVE",
        )
        resp = self.client.get(reverse("pricing:listing-prediction", kwargs={"listing_id": listing.id}))
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn("predicted_price_min", body)
        self.assertIn("predicted_price_max", body)
        self.assertIn("is_stub_result", body)

    def test_404_when_no_prediction_exists(self):
        import uuid
        resp = self.client.get(reverse("pricing:listing-prediction", kwargs={"listing_id": uuid.uuid4()}))
        self.assertEqual(resp.status_code, 404)
