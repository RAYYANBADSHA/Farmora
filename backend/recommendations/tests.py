from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase

from bidding.models import Bid
from listings.models import Listing, ListingWatch
from .models import BuyerPreference, ListingView
from .recommender import get_recommendations, _collaborative_scores, MIN_INTERACTIONS_FOR_COLLABORATIVE

User = get_user_model()


def _make_listing(seller, animal_type="COW", purpose="DAIRY", price="100000.00", location="Lahore", title=None):
    return Listing.objects.create(
        seller=seller, title=title or f"{animal_type} listing", animal_type=animal_type,
        age_months=24, weight_kg=Decimal("300.00"), purpose=purpose, listing_mode="FIXED",
        starting_price=Decimal(price), location=location, status="ACTIVE",
    )


class ColdStartTests(APITestCase):
    """A brand-new buyer, brand-new platform: no preferences, no
    history, no interaction data anywhere. Scope 6.5 says content-based
    should still work immediately — here specifically, it degrades
    further to popularity, which is the documented, correct behavior
    for a user with literally zero signal of any kind."""

    def setUp(self):
        self.seller = User.objects.create_user(username="seller1", password="pass1234", role="TRADER")
        self.buyer = User.objects.create_user(username="buyer1", password="pass1234", role="TRADER")

    def test_falls_back_to_popularity_with_zero_signal(self):
        popular = _make_listing(self.seller, title="Popular Cow")
        unpopular = _make_listing(self.seller, title="Unpopular Cow")

        other_user = User.objects.create_user(username="watcher1", password="pass1234", role="TRADER")
        ListingWatch.objects.create(listing=popular, user=other_user)

        results = get_recommendations(self.buyer, limit=10)
        listing_ids = [r["listing"].id for r in results]
        self.assertIn(popular.id, listing_ids)
        self.assertEqual(results[0]["listing"].id, popular.id)  # more-watched listing ranks first
        self.assertEqual(results[0]["reason"], "popular on Farmora right now")

    def test_excludes_own_listings(self):
        _make_listing(self.buyer, title="My Own Cow")
        results = get_recommendations(self.buyer, limit=10)
        self.assertEqual(len(results), 0)

    def test_empty_platform_returns_empty_list(self):
        results = get_recommendations(self.buyer, limit=10)
        self.assertEqual(results, [])


class ContentBasedTests(APITestCase):
    def setUp(self):
        self.seller = User.objects.create_user(username="seller1", password="pass1234", role="TRADER")
        self.buyer = User.objects.create_user(username="buyer1", password="pass1234", role="TRADER")

    def test_explicit_preference_boosts_matching_listing(self):
        BuyerPreference.objects.create(
            user=self.buyer, preferred_animal_type="GOAT", purpose="QURBANI",
            budget_min=Decimal("20000"), budget_max=Decimal("40000"),
        )
        matching = _make_listing(self.seller, animal_type="GOAT", purpose="QURBANI", price="30000.00", title="Matching Goat")
        non_matching = _make_listing(self.seller, animal_type="CAMEL", purpose="MEAT", price="400000.00", title="Non-matching Camel")

        results = get_recommendations(self.buyer, limit=10)
        scores = {r["listing"].id: r["score"] for r in results}
        self.assertGreater(scores[matching.id], scores[non_matching.id])

        matching_result = next(r for r in results if r["listing"].id == matching.id)
        self.assertIsNotNone(matching_result["reason"])

    def test_budget_out_of_range_does_not_get_budget_boost(self):
        BuyerPreference.objects.create(user=self.buyer, budget_min=Decimal("20000"), budget_max=Decimal("40000"))
        in_budget = _make_listing(self.seller, price="30000.00", title="In Budget")
        out_of_budget = _make_listing(self.seller, price="500000.00", title="Out of Budget")

        results = get_recommendations(self.buyer, limit=10)
        scores = {r["listing"].id: r["score"] for r in results}
        self.assertGreater(scores[in_budget.id], scores[out_of_budget.id])

    def test_browsing_history_influences_score_without_explicit_preferences(self):
        # No BuyerPreference at all — purely implicit signal from views.
        goat1 = _make_listing(self.seller, animal_type="GOAT", title="Goat 1")
        goat2 = _make_listing(self.seller, animal_type="GOAT", title="Goat 2")
        camel = _make_listing(self.seller, animal_type="CAMEL", title="Camel 1")

        ListingView.objects.create(user=self.buyer, listing=goat1)

        results = get_recommendations(self.buyer, limit=10)
        scores = {r["listing"].id: r["score"] for r in results}
        self.assertGreater(scores[goat2.id], scores[camel.id])


class CollaborativeGatingTests(APITestCase):
    """Confirms the cold-start gate is a real, checkable threshold, not
    just a comment — collaborative filtering must report itself as
    inactive (None) below MIN_INTERACTIONS_FOR_COLLABORATIVE and active
    once that many real interactions exist."""

    def setUp(self):
        self.seller = User.objects.create_user(username="seller1", password="pass1234", role="TRADER")
        self.buyer = User.objects.create_user(username="buyer1", password="pass1234", role="TRADER")

    def test_inactive_below_threshold(self):
        listing = _make_listing(self.seller)
        # bulk_create with set_unusable_password (not create_user, which
        # hashes a real password per call — bcrypt hashing 50-100 users
        # individually was the entire runtime of this test file before
        # this fix, ~3 minutes for what should be a sub-second test).
        # These users are never authenticated as, so no real password/hash
        # is needed at all.
        users = [User(username=f"u{i}") for i in range(MIN_INTERACTIONS_FOR_COLLABORATIVE - 1)]
        for u in users:
            u.set_unusable_password()
        User.objects.bulk_create(users)

        ListingWatch.objects.bulk_create([ListingWatch(listing=listing, user=u) for u in users])

        result = _collaborative_scores(self.buyer, [listing])
        self.assertIsNone(result)

    def test_active_at_or_above_threshold(self):
        listings = [_make_listing(self.seller, title=f"L{i}") for i in range(3)]
        users = [User(username=f"u{i}") for i in range(MIN_INTERACTIONS_FOR_COLLABORATIVE)]
        for u in users:
            u.set_unusable_password()
        User.objects.bulk_create(users)

        ListingWatch.objects.bulk_create([
            ListingWatch(listing=listings[i % 3], user=u) for i, u in enumerate(users)
        ])

        result = _collaborative_scores(self.buyer, listings)
        self.assertIsNotNone(result)

    def test_reported_active_flag_in_full_recommendation_output(self):
        listings = [_make_listing(self.seller, title=f"L{i}") for i in range(3)]
        users = [User(username=f"u{i}") for i in range(MIN_INTERACTIONS_FOR_COLLABORATIVE)]
        for u in users:
            u.set_unusable_password()
        User.objects.bulk_create(users)

        ListingWatch.objects.bulk_create([
            ListingWatch(listing=listings[i % 3], user=u) for i, u in enumerate(users)
        ])

        results = get_recommendations(self.buyer, limit=10)
        self.assertTrue(all(r["is_collaborative_active"] for r in results))


class RecommendationEndpointTests(APITestCase):
    def setUp(self):
        self.seller = User.objects.create_user(username="seller1", password="pass1234", role="TRADER")
        self.buyer = User.objects.create_user(username="buyer1", password="pass1234", role="TRADER")
        self.client.force_authenticate(self.buyer)

    def test_recommendations_endpoint_requires_auth(self):
        self.client.force_authenticate(None)
        resp = self.client.get(reverse("recommendations:list"))
        self.assertEqual(resp.status_code, 401)

    def test_recommendations_endpoint_returns_listings(self):
        _make_listing(self.seller)
        resp = self.client.get(reverse("recommendations:list"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.data), 1)
        self.assertIn("score", resp.data[0])
        self.assertIn("reason", resp.data[0])

    def test_preferences_get_and_update(self):
        resp = self.client.put(reverse("recommendations:preferences"), {"preferred_animal_type": "GOAT", "purpose": "QURBANI"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["preferred_animal_type"], "GOAT")

        resp = self.client.get(reverse("recommendations:preferences"))
        self.assertEqual(resp.data["preferred_animal_type"], "GOAT")

    def test_track_view_creates_record(self):
        listing = _make_listing(self.seller)
        resp = self.client.post(reverse("recommendations:track-view", kwargs={"listing_id": listing.id}))
        self.assertEqual(resp.status_code, 204)
        self.assertTrue(ListingView.objects.filter(user=self.buyer, listing=listing).exists())

    def test_track_view_noops_for_own_listing(self):
        own_listing = _make_listing(self.buyer)
        resp = self.client.post(reverse("recommendations:track-view", kwargs={"listing_id": own_listing.id}))
        self.assertEqual(resp.status_code, 204)
        self.assertFalse(ListingView.objects.filter(user=self.buyer, listing=own_listing).exists())

    def test_track_view_is_idempotent(self):
        listing = _make_listing(self.seller)
        self.client.post(reverse("recommendations:track-view", kwargs={"listing_id": listing.id}))
        self.client.post(reverse("recommendations:track-view", kwargs={"listing_id": listing.id}))
        self.assertEqual(ListingView.objects.filter(user=self.buyer, listing=listing).count(), 1)
