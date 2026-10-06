"""Reserve prices, the non-paying-winner process and second-chance offers."""

from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from listings.models import Listing
from users.models import User
from .models import Bid, NonPaymentReport


def make_user(username):
    return User.objects.create_user(username=username, email=f"{username}@test.pk", password="p12345678", email_verified=True)


def make_auction(seller, **kwargs):
    defaults = dict(
        title="Breeding bull", animal_type=Listing.AnimalType.COW, age_months=40, weight_kg=Decimal("500"),
        purpose=Listing.Purpose.BREEDING, starting_price=Decimal("200000"), city="Okara", location="Okara",
        status=Listing.Status.ACTIVE, listing_mode=Listing.ListingMode.AUCTION,
        auction_deadline=timezone.now() + timedelta(days=1),
    )
    defaults.update(kwargs)
    return Listing.objects.create(seller=seller, **defaults)


class ReserveTests(TestCase):
    def setUp(self):
        cache.clear()
        self.seller = make_user("rsv_seller")
        self.bidder = make_user("rsv_bidder")

    def test_reserve_is_hidden_from_buyers_but_met_flag_is_shown(self):
        auction = make_auction(self.seller, reserve_price=Decimal("300000"))
        Bid.objects.create(listing=auction, bidder=self.bidder, amount=Decimal("250000"))

        buyer = APIClient()
        buyer.force_authenticate(self.bidder)
        data = buyer.get(f"/api/listings/{auction.id}/").json()
        self.assertNotIn("reserve_price", data)
        self.assertTrue(data["has_reserve"])
        self.assertFalse(data["reserve_met"])

        owner = APIClient()
        owner.force_authenticate(self.seller)
        self.assertEqual(Decimal(owner.get(f"/api/listings/{auction.id}/").json()["reserve_price"]), Decimal("300000"))

    def test_auction_below_reserve_closes_unsold(self):
        auction = make_auction(self.seller, reserve_price=Decimal("300000"))
        Bid.objects.create(listing=auction, bidder=self.bidder, amount=Decimal("250000"))
        Listing.objects.filter(pk=auction.pk).update(auction_deadline=timezone.now() - timedelta(seconds=1))

        call_command("close_expired_auctions", verbosity=0)
        auction.refresh_from_db()
        self.assertEqual(auction.status, Listing.Status.CLOSED)
        self.assertIsNone(auction.winner)

    def test_auction_at_or_above_reserve_sells_and_records_price(self):
        auction = make_auction(self.seller, reserve_price=Decimal("300000"))
        Bid.objects.create(listing=auction, bidder=self.bidder, amount=Decimal("300000"))
        Listing.objects.filter(pk=auction.pk).update(auction_deadline=timezone.now() - timedelta(seconds=1))

        call_command("close_expired_auctions", verbosity=0)
        auction.refresh_from_db()
        self.assertEqual(auction.status, Listing.Status.SOLD)
        self.assertEqual(auction.sold_price, Decimal("300000"))


class NonPayingWinnerTests(TestCase):
    def setUp(self):
        cache.clear()
        self.seller = make_user("np_seller")
        self.winner = make_user("np_winner")
        self.runner = make_user("np_runner")
        self.auction = make_auction(self.seller)
        Bid.objects.create(listing=self.auction, bidder=self.runner, amount=Decimal("210000"))
        Bid.objects.create(listing=self.auction, bidder=self.winner, amount=Decimal("230000"))
        Listing.objects.filter(pk=self.auction.pk).update(
            status=Listing.Status.SOLD, winner=self.winner, sold_price=Decimal("230000"), sold_at=timezone.now()
        )
        self.client = APIClient()
        self.client.force_authenticate(self.seller)

    def test_no_show_strikes_winner_and_offers_runner_up(self):
        r = self.client.post(f"/api/listings/{self.auction.id}/winner-no-show/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Decimal(r.json()["runner_up"]["amount"]), Decimal("210000"))
        self.winner.refresh_from_db()
        self.assertEqual(self.winner.unpaid_auction_strikes, 1)

        r = self.client.post(f"/api/listings/{self.auction.id}/second-chance/")
        self.assertEqual(r.status_code, 200)
        self.auction.refresh_from_db()
        self.assertEqual(self.auction.winner, self.runner)
        self.assertEqual(self.auction.sold_price, Decimal("210000"))

    def test_runner_up_can_decline_without_a_strike(self):
        self.client.post(f"/api/listings/{self.auction.id}/winner-no-show/")
        self.client.post(f"/api/listings/{self.auction.id}/second-chance/")

        runner_client = APIClient()
        runner_client.force_authenticate(self.runner)
        self.assertEqual(runner_client.post(f"/api/listings/{self.auction.id}/decline-offer/").status_code, 204)
        self.auction.refresh_from_db()
        self.runner.refresh_from_db()
        self.assertEqual(self.auction.status, Listing.Status.CLOSED)
        self.assertEqual(self.runner.unpaid_auction_strikes, 0)

    def test_only_the_seller_can_report(self):
        other = APIClient()
        other.force_authenticate(self.runner)
        self.assertEqual(other.post(f"/api/listings/{self.auction.id}/winner-no-show/").status_code, 404)
        self.assertFalse(NonPaymentReport.objects.exists())

    def test_two_strikes_pause_bidding(self):
        User.objects.filter(pk=self.winner.pk).update(unpaid_auction_strikes=2)
        self.winner.refresh_from_db()
        fresh = make_auction(self.seller, title="Another bull")
        bidder = APIClient()
        bidder.force_authenticate(self.winner)
        r = bidder.post(f"/api/listings/{fresh.id}/bids/", {"amount": "200000"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("paused", str(r.json()))
