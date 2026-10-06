from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from bidding.models import Bid
from listings.models import Listing
from .features import compute_bid_features, check_ip_velocity
from .ml import RuleBasedDetector, IsolationForestDetector, get_detector
from .models import FraudAlert

User = get_user_model()


class RuleBasedDetectorTests(APITestCase):
    def test_flags_successive_outbidding(self):
        detector = RuleBasedDetector()
        result = detector.score({"Successive_Outbidding": 1.0, "Bidder_Tendency": 0.1, "Bidding_Ratio": 0.1})
        self.assertTrue(result["is_flagged"])
        self.assertTrue(result["is_stub_result"])
        self.assertTrue(any("outbidding" in r for r in result["reasons"]))

    def test_does_not_flag_normal_bidding(self):
        detector = RuleBasedDetector()
        result = detector.score({"Successive_Outbidding": 0.0, "Bidder_Tendency": 0.3, "Bidding_Ratio": 0.2})
        self.assertFalse(result["is_flagged"])

    def test_get_detector_falls_back_when_no_trained_model(self):
        with patch("fraud_detection.ml.glob.glob", return_value=[]):
            detector = get_detector()
        self.assertIsInstance(detector, RuleBasedDetector)


class ComputeBidFeaturesTests(APITestCase):
    """Confirms the UCI-schema feature computation doesn't crash on real
    Farmora model shapes, and that the values it produces are the
    documented approximations (in [0,1] range, correct successive-
    outbidding detection, etc.) rather than testing exact UCI parity
    (impossible — Farmora's schema differs, by design, see features.py)."""

    def setUp(self):
        self.seller = User.objects.create_user(username="seller1", password="pass1234", role="TRADER")
        self.bidder = User.objects.create_user(username="bidder1", password="pass1234", role="TRADER")
        self.listing = Listing.objects.create(
            seller=self.seller, title="Auction Cow", animal_type="COW", age_months=24,
            weight_kg=Decimal("300.00"), purpose="DAIRY", listing_mode="AUCTION",
            starting_price=Decimal("100000.00"), location="Lahore", status="ACTIVE",
            auction_deadline=timezone.now() + timezone.timedelta(days=3),
        )

    def test_features_are_bounded_and_computable(self):
        bid = Bid.objects.create(listing=self.listing, bidder=self.bidder, amount=Decimal("110000.00"))
        features = compute_bid_features(bid)

        for key in ["Bidder_Tendency", "Bidding_Ratio", "Last_Bidding", "Auction_Bids",
                    "Starting_Price_Average", "Early_Bidding", "Auction_Duration"]:
            self.assertGreaterEqual(features[key], 0.0)
            self.assertLessEqual(features[key], 1.0)

    def test_detects_successive_self_outbidding(self):
        Bid.objects.create(listing=self.listing, bidder=self.bidder, amount=Decimal("110000.00"))
        second_bid = Bid.objects.create(listing=self.listing, bidder=self.bidder, amount=Decimal("120000.00"))

        features = compute_bid_features(second_bid)
        self.assertEqual(features["Successive_Outbidding"], 1.0)

    def test_does_not_flag_different_bidders_outbidding_each_other(self):
        other_bidder = User.objects.create_user(username="bidder2", password="pass1234", role="TRADER")
        Bid.objects.create(listing=self.listing, bidder=self.bidder, amount=Decimal("110000.00"))
        second_bid = Bid.objects.create(listing=self.listing, bidder=other_bidder, amount=Decimal("120000.00"))

        features = compute_bid_features(second_bid)
        self.assertEqual(features["Successive_Outbidding"], 0.0)


class IPVelocityTests(APITestCase):
    def setUp(self):
        self.seller = User.objects.create_user(username="seller1", password="pass1234", role="TRADER")
        self.bidder = User.objects.create_user(username="bidder1", password="pass1234", role="TRADER")
        self.listing = Listing.objects.create(
            seller=self.seller, title="Auction Cow", animal_type="COW", age_months=24,
            weight_kg=Decimal("300.00"), purpose="DAIRY", listing_mode="AUCTION",
            starting_price=Decimal("100000.00"), location="Lahore", status="ACTIVE",
            auction_deadline=timezone.now() + timezone.timedelta(days=3),
        )

    def test_flags_rapid_bids_from_same_ip(self):
        for i in range(3):
            bid = Bid.objects.create(
                listing=self.listing, bidder=self.bidder,
                amount=Decimal(str(100000 + i * 1000)), ip_address="203.0.113.5",
            )
        reason = check_ip_velocity(bid, window_seconds=60, threshold=3)
        self.assertIsNotNone(reason)
        self.assertIn("203.0.113.5" not in reason, [True])  # reason is human-readable, not the raw IP
        self.assertIn("bids from the same IP", reason)

    def test_no_flag_for_single_bid(self):
        bid = Bid.objects.create(listing=self.listing, bidder=self.bidder, amount=Decimal("100000.00"), ip_address="203.0.113.5")
        reason = check_ip_velocity(bid, window_seconds=60, threshold=3)
        self.assertIsNone(reason)

    def test_no_flag_when_ip_missing(self):
        bid = Bid.objects.create(listing=self.listing, bidder=self.bidder, amount=Decimal("100000.00"), ip_address=None)
        reason = check_ip_velocity(bid)
        self.assertIsNone(reason)


class BidCreationFraudIntegrationTests(APITestCase):
    """Confirms the fraud check actually runs as part of placing a bid
    (bidding/views.py::_run_fraud_check) and creates a FraudAlert when
    warranted — without ever blocking the bid itself, per scope 6.6's
    'alert the admin panel', not 'reject the bid'."""

    def setUp(self):
        self.seller = User.objects.create_user(username="seller1", password="pass1234", role="TRADER")
        self.bidder = User.objects.create_user(username="bidder1", password="pass1234", role="TRADER")
        self.listing = Listing.objects.create(
            seller=self.seller, title="Auction Cow", animal_type="COW", age_months=24,
            weight_kg=Decimal("300.00"), purpose="DAIRY", listing_mode="AUCTION",
            starting_price=Decimal("100000.00"), location="Lahore", status="ACTIVE",
            auction_deadline=timezone.now() + timezone.timedelta(days=3),
        )
        self.client.force_authenticate(self.bidder)

    def test_successive_self_outbid_creates_alert_but_bid_still_succeeds(self):
        url = reverse("bidding:bid-list-create", kwargs={"listing_id": self.listing.id})
        r1 = self.client.post(url, {"amount": "110000.00"})
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(FraudAlert.objects.count(), 0)  # first bid alone isn't suspicious

        r2 = self.client.post(url, {"amount": "120000.00"})
        self.assertEqual(r2.status_code, 201)  # bid is NEVER blocked by fraud detection
        self.assertEqual(FraudAlert.objects.count(), 1)

        alert = FraudAlert.objects.first()
        self.assertEqual(alert.status, FraudAlert.Status.PENDING)
        # Written before the Isolation Forest was trained, when the stub
        # detector was the only implementation. A trained model now ships
        # in fraud_detection/model_data/, so what matters is that the alert
        # records WHICH detector produced it, not that it was the stub.
        self.assertTrue(alert.model_version)

    def test_normal_single_bid_creates_no_alert(self):
        url = reverse("bidding:bid-list-create", kwargs={"listing_id": self.listing.id})
        r = self.client.post(url, {"amount": "110000.00"})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(FraudAlert.objects.count(), 0)


class FraudAlertAdminViewTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin1", password="pass1234", role="TRADER", is_staff=True)
        self.non_admin = User.objects.create_user(username="user1", password="pass1234", role="TRADER")
        self.seller = User.objects.create_user(username="seller1", password="pass1234", role="TRADER")
        self.bidder = User.objects.create_user(username="bidder1", password="pass1234", role="TRADER")
        self.listing = Listing.objects.create(
            seller=self.seller, title="Auction Cow", animal_type="COW", age_months=24,
            weight_kg=Decimal("300.00"), purpose="DAIRY", listing_mode="AUCTION",
            starting_price=Decimal("100000.00"), location="Lahore", status="ACTIVE",
        )
        self.bid = Bid.objects.create(listing=self.listing, bidder=self.bidder, amount=Decimal("110000.00"))
        self.alert = FraudAlert.objects.create(bid=self.bid, anomaly_score=-0.5, reasons=["test"], is_stub_result=True)

    def test_non_admin_cannot_list_alerts(self):
        self.client.force_authenticate(self.non_admin)
        resp = self.client.get(reverse("fraud_detection:alert-list"))
        self.assertEqual(resp.status_code, 403)

    def test_admin_can_list_pending_alerts(self):
        self.client.force_authenticate(self.admin)
        resp = self.client.get(reverse("fraud_detection:alert-list"))
        self.assertEqual(resp.status_code, 200)
        # DEFAULT_PAGINATION_CLASS is set globally (PageNumberPagination),
        # so this is {count, next, previous, results}, not a bare list —
        # same shape every other paginated list endpoint in this project
        # returns.
        self.assertEqual(resp.data["count"], 1)
        self.assertEqual(len(resp.data["results"]), 1)

    def test_admin_can_review_alert(self):
        self.client.force_authenticate(self.admin)
        resp = self.client.post(
            reverse("fraud_detection:alert-review", kwargs={"pk": self.alert.id}),
            {"status": "DISMISSED"},
        )
        self.assertEqual(resp.status_code, 200)
        self.alert.refresh_from_db()
        self.assertEqual(self.alert.status, FraudAlert.Status.DISMISSED)
        self.assertEqual(self.alert.reviewed_by, self.admin)

    def test_stats_endpoint(self):
        self.client.force_authenticate(self.admin)
        resp = self.client.get(reverse("fraud_detection:stats"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["pending"], 1)
        self.assertEqual(resp.data["total"], 1)
