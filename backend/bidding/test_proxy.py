"""
Proxy-bidding behaviour. These assertions are the feature's contract:
if any of them changes, bidders' money changes with it.
"""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from listings.models import Listing

from .models import AutoBid, Bid
from .proxy import increment_for, next_valid_bid, resolve_auction_state

User = get_user_model()


def make_user(name):
    return User.objects.create_user(
        username=name, email=f"{name}@test.pk", password="pw-for-tests-only"
    )


class IncrementLadderTests(TestCase):
    def test_increment_scales_with_price(self):
        """A flat increment is wrong across two orders of magnitude: Rs. 500
        is a real step on a goat and noise on a breeding buffalo."""
        self.assertEqual(increment_for(Decimal("10000")), Decimal("500"))
        self.assertEqual(increment_for(Decimal("60000")), Decimal("1000"))
        self.assertEqual(increment_for(Decimal("250000")), Decimal("5000"))
        self.assertEqual(increment_for(Decimal("800000")), Decimal("10000"))
        self.assertEqual(increment_for(Decimal("5000000")), Decimal("25000"))


class ProxyBiddingTests(TestCase):
    def setUp(self):
        self.seller = make_user("seller")
        self.alice = make_user("alice")
        self.bob = make_user("bob")
        self.listing = Listing.objects.create(
            seller=self.seller,
            title="Nili-Ravi buffalo",
            animal_type=Listing.AnimalType.BUFFALO,
            age_months=48,
            weight_kg=Decimal("600.00"),
            purpose=Listing.Purpose.DAIRY,
            listing_mode=Listing.ListingMode.AUCTION,
            starting_price=Decimal("200000.00"),
            auction_deadline=timezone.now() + timedelta(days=3),
            location="Sahiwal",
            status=Listing.Status.ACTIVE,
        )

    def set_max(self, user, amount):
        AutoBid.objects.update_or_create(
            listing=self.listing, bidder=user, defaults={"max_amount": Decimal(amount), "is_active": True}
        )
        return resolve_auction_state(self.listing)

    def highest(self):
        return self.listing.bids.order_by("-amount", "created_at").first()

    def test_single_maximum_does_not_bid_against_itself(self):
        """The bug that destroys trust in auto-bid: entering a maximum of
        500,000 on a 200,000 animal and immediately owing 500,000."""
        self.set_max(self.alice, "500000")
        highest = self.highest()
        self.assertEqual(highest.bidder, self.alice)
        self.assertEqual(highest.amount, Decimal("200000.00"))

    def test_winner_pays_one_increment_over_the_runner_up(self):
        self.set_max(self.alice, "500000")
        self.set_max(self.bob, "300000")

        highest = self.highest()
        self.assertEqual(highest.bidder, self.alice)
        # Runner-up max 300,000; increment at that level is 5,000.
        self.assertEqual(highest.amount, Decimal("305000.00"))

    def test_runner_up_is_shown_in_the_bid_history(self):
        """The public history must show the real contest, not one
        unexplained jump from the opening price to the final price."""
        self.set_max(self.alice, "500000")
        self.set_max(self.bob, "300000")

        amounts = list(self.listing.bids.order_by("created_at").values_list("amount", flat=True))
        self.assertIn(Decimal("300000.00"), amounts)
        self.assertIn(Decimal("305000.00"), amounts)

    def test_outbidding_the_leaders_ceiling_wins(self):
        self.set_max(self.alice, "300000")
        self.set_max(self.bob, "400000")

        highest = self.highest()
        self.assertEqual(highest.bidder, self.bob)
        self.assertLessEqual(highest.amount, Decimal("400000.00"))
        self.assertGreater(highest.amount, Decimal("300000.00"))

    def test_exhausted_maximum_is_deactivated(self):
        self.set_max(self.alice, "250000")
        self.set_max(self.bob, "400000")

        alice_max = AutoBid.objects.get(listing=self.listing, bidder=self.alice)
        self.assertFalse(alice_max.is_active)

    def test_equal_maximums_go_to_whoever_committed_first(self):
        """The only tie rule that doesn't reward refreshing the page."""
        self.set_max(self.alice, "350000")
        self.set_max(self.bob, "350000")

        self.assertEqual(self.highest().bidder, self.alice)

    def test_automatic_bids_are_flagged_as_automatic(self):
        self.set_max(self.alice, "500000")
        self.set_max(self.bob, "300000")
        self.assertTrue(all(bid.is_auto for bid in self.listing.bids.all()))


class BidIncrementApiTests(TestCase):
    def setUp(self):
        self.seller = make_user("seller2")
        self.buyer = make_user("buyer2")
        self.listing = Listing.objects.create(
            seller=self.seller,
            title="Beetal goat",
            animal_type=Listing.AnimalType.GOAT,
            age_months=12,
            weight_kg=Decimal("40.00"),
            purpose=Listing.Purpose.QURBANI,
            listing_mode=Listing.ListingMode.AUCTION,
            starting_price=Decimal("40000.00"),
            auction_deadline=timezone.now() + timedelta(days=2),
            location="Faisalabad",
            status=Listing.Status.ACTIVE,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.buyer)

    def url(self):
        return reverse("bidding:bid-list-create", args=[self.listing.id])

    def test_first_bid_at_starting_price_is_accepted(self):
        response = self.client.post(self.url(), {"amount": "40000"}, format="json")
        self.assertEqual(response.status_code, 201)

    def test_one_rupee_raise_is_rejected(self):
        """Technically a higher bid; practically a denial of service on the
        other bidder's attention. Every auction house publishes increments
        for exactly this reason."""
        Bid.objects.create(listing=self.listing, bidder=self.seller, amount=Decimal("50000"))
        response = self.client.post(self.url(), {"amount": "50001"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_response_tells_the_client_the_next_valid_bid(self):
        response = self.client.post(self.url(), {"amount": "40000"}, format="json")
        self.assertIn("next_valid_bid", response.data)
        self.assertEqual(Decimal(str(response.data["next_valid_bid"])), Decimal("41000"))

    def test_cannot_lower_an_existing_maximum(self):
        url = reverse("bidding:autobid", args=[self.listing.id])
        self.client.put(url, {"max_amount": "80000"}, format="json")
        response = self.client.put(url, {"max_amount": "60000"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_seller_cannot_set_a_maximum_on_own_listing(self):
        self.client.force_authenticate(self.seller)
        url = reverse("bidding:autobid", args=[self.listing.id])
        response = self.client.put(url, {"max_amount": "80000"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_nobody_else_can_read_your_maximum(self):
        url = reverse("bidding:autobid", args=[self.listing.id])
        self.client.put(url, {"max_amount": "90000"}, format="json")

        snooper = make_user("snooper")
        self.client.force_authenticate(snooper)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)

    def test_next_valid_bid_helper_matches_the_ladder(self):
        self.assertEqual(next_valid_bid(self.listing), Decimal("40000.00"))
        Bid.objects.create(listing=self.listing, bidder=self.buyer, amount=Decimal("40000"))
        self.assertEqual(next_valid_bid(self.listing), Decimal("41000.00"))
