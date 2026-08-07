from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from listings.models import Listing
from users.models import User
from .models import Review


class ReviewGateTests(TestCase):
    def setUp(self):
        cache.clear()  # reset throttle counters between tests — otherwise the login rate limit (correctly working) blocks tests after ~10 logins in one run
        self.client = APIClient()
        self.seller = User.objects.create_user(username="rseller", password="p12345678", role=User.Role.TRADER, cnic_number="1")
        self.winner = User.objects.create_user(username="rwinner", password="p12345678", role=User.Role.TRADER)
        self.other = User.objects.create_user(username="rother", password="p12345678", role=User.Role.TRADER)
        self.sold_listing = Listing.objects.create(
            seller=self.seller, title="Sold Cow", animal_type="COW", age_months=1, weight_kg=1,
            purpose="MEAT", listing_mode="AUCTION", starting_price=1000, location="L",
            status=Listing.Status.SOLD, winner=self.winner,
        )
        self.active_listing = Listing.objects.create(
            seller=self.seller, title="Active Cow", animal_type="COW", age_months=1, weight_kg=1,
            purpose="MEAT", listing_mode="AUCTION", starting_price=1000, location="L",
            status=Listing.Status.ACTIVE,
        )

    def _auth_as(self, username):
        r = self.client.post("/api/auth/login/", {"username": username, "password": "p12345678"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['access']}")

    def test_winner_can_review_sold_listing(self):
        self._auth_as("rwinner")
        r = self.client.post("/api/reviews/", {"listing": str(self.sold_listing.id), "rating": 5}, format="json")
        self.assertEqual(r.status_code, 201)

    def test_non_winner_cannot_review(self):
        self._auth_as("rother")
        r = self.client.post("/api/reviews/", {"listing": str(self.sold_listing.id), "rating": 1}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_cannot_review_listing_that_has_not_sold(self):
        self._auth_as("rwinner")
        r = self.client.post("/api/reviews/", {"listing": str(self.active_listing.id), "rating": 5}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_cannot_review_same_transaction_twice(self):
        self._auth_as("rwinner")
        self.client.post("/api/reviews/", {"listing": str(self.sold_listing.id), "rating": 5}, format="json")
        r = self.client.post("/api/reviews/", {"listing": str(self.sold_listing.id), "rating": 3}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Review.objects.count(), 1)

    def test_seller_rating_recomputed_after_review(self):
        self._auth_as("rwinner")
        self.client.post("/api/reviews/", {"listing": str(self.sold_listing.id), "rating": 5}, format="json")
        self.seller.refresh_from_db()
        self.assertEqual(float(self.seller.rating_average), 5.0)
        self.assertEqual(self.seller.rating_count, 1)

    def test_trust_level_progression(self):
        self.assertEqual(self.seller.trust_level, "New Seller")
        self.seller.rating_count = 3
        self.seller.rating_average = 4.0
        self.assertEqual(self.seller.trust_level, "Trusted Seller")
        self.seller.rating_count = 10
        self.seller.rating_average = 4.5
        self.assertEqual(self.seller.trust_level, "Top Rated Seller")

    def test_rating_out_of_range_rejected(self):
        self._auth_as("rwinner")
        r = self.client.post("/api/reviews/", {"listing": str(self.sold_listing.id), "rating": 6}, format="json")
        self.assertEqual(r.status_code, 400)
