from datetime import timedelta

from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from listings.models import Listing
from users.models import User
from .models import Bid
from users.testing import api_login


class BidValidationTests(TestCase):
    def setUp(self):
        cache.clear()  # reset throttle counters between tests — otherwise the login rate limit (correctly working) blocks tests after ~10 logins in one run
        self.client = APIClient()
        self.seller = User.objects.create_user(username="bseller", password="p12345678", role=User.Role.TRADER, cnic_number="1")
        self.buyer1 = User.objects.create_user(username="bbuyer1", password="p12345678", role=User.Role.TRADER)
        self.buyer2 = User.objects.create_user(username="bbuyer2", password="p12345678", role=User.Role.TRADER)
        self.listing = Listing.objects.create(
            seller=self.seller, title="Auction Cow", animal_type="COW", age_months=1, weight_kg=1,
            purpose="MEAT", listing_mode="AUCTION", starting_price=10000, location="L",
            status=Listing.Status.ACTIVE, auction_deadline="2030-01-01T00:00:00Z",
        )

    def _auth_as(self, username):
        api_login(self.client, username, "p12345678")

    def test_bid_below_starting_price_rejected(self):
        self._auth_as("bbuyer1")
        r = self.client.post(f"/api/listings/{self.listing.id}/bids/", {"amount": "5000"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_bid_at_or_above_starting_price_accepted(self):
        self._auth_as("bbuyer1")
        r = self.client.post(f"/api/listings/{self.listing.id}/bids/", {"amount": "10000"}, format="json")
        self.assertEqual(r.status_code, 201)

    def test_bid_must_exceed_current_highest_not_just_equal(self):
        self._auth_as("bbuyer1")
        self.client.post(f"/api/listings/{self.listing.id}/bids/", {"amount": "15000"}, format="json")
        self._auth_as("bbuyer2")
        r = self.client.post(f"/api/listings/{self.listing.id}/bids/", {"amount": "15000"}, format="json")
        self.assertEqual(r.status_code, 400)

    # Updated when the published increment ladder landed (see proxy.py):
    # clearing the current bid by one rupee is no longer a valid bid, so
    # this now asserts the next increment is accepted rather than +1.
    def test_higher_bid_accepted_after_existing_bid(self):
        self._auth_as("bbuyer1")
        self.client.post(f"/api/listings/{self.listing.id}/bids/", {"amount": "15000"}, format="json")
        self._auth_as("bbuyer2")
        r = self.client.post(f"/api/listings/{self.listing.id}/bids/", {"amount": "15500"}, format="json")
        self.assertEqual(r.status_code, 201)

    def test_seller_cannot_bid_on_own_listing(self):
        self._auth_as("bseller")
        r = self.client.post(f"/api/listings/{self.listing.id}/bids/", {"amount": "20000"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_cannot_bid_on_fixed_price_listing(self):
        fixed = Listing.objects.create(
            seller=self.seller, title="Fixed Cow", animal_type="COW", age_months=1, weight_kg=1,
            purpose="MEAT", listing_mode="FIXED", starting_price=5000, location="L", status=Listing.Status.ACTIVE,
        )
        self._auth_as("bbuyer1")
        r = self.client.post(f"/api/listings/{fixed.id}/bids/", {"amount": "6000"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_unauthenticated_cannot_place_bid(self):
        r = self.client.post(f"/api/listings/{self.listing.id}/bids/", {"amount": "20000"}, format="json")
        self.assertEqual(r.status_code, 401)

    def test_outbid_notification_created_for_previous_highest_bidder(self):
        self._auth_as("bbuyer1")
        self.client.post(f"/api/listings/{self.listing.id}/bids/", {"amount": "15000"}, format="json")
        self._auth_as("bbuyer2")
        self.client.post(f"/api/listings/{self.listing.id}/bids/", {"amount": "16000"}, format="json")

        from notifications.models import Notification
        notif = Notification.objects.filter(user=self.buyer1, notification_type="OUTBID").first()
        self.assertIsNotNone(notif)


class AntiSnipingTests(TestCase):
    """Bring a Trailer's well-established rule: a bid in the final 2
    minutes extends the deadline by 2 more minutes, so nobody can win by
    bidding with no time left for anyone else to respond."""

    def setUp(self):
        cache.clear()
        self.seller = User.objects.create_user(username="asseller", password="p12345678", role=User.Role.TRADER, cnic_number="1")
        self.buyer = User.objects.create_user(username="asbuyer", password="p12345678", role=User.Role.TRADER)
        self.client = APIClient()
        api_login(self.client, "asbuyer", "p12345678")

    def test_bid_within_final_window_extends_deadline(self):
        from django.utils import timezone
        soon = timezone.now() + timedelta(seconds=90)  # inside the 2-minute window
        listing = Listing.objects.create(
            seller=self.seller, title="Sniping Test", animal_type="COW", age_months=1, weight_kg=1,
            purpose="MEAT", listing_mode="AUCTION", starting_price=1000, location="L",
            status=Listing.Status.ACTIVE, auction_deadline=soon,
        )
        r = self.client.post(f"/api/listings/{listing.id}/bids/", {"amount": "2000"}, format="json")
        self.assertEqual(r.status_code, 201)

        listing.refresh_from_db()
        remaining = listing.auction_deadline - timezone.now()
        # Should now be extended to roughly 2 minutes out, not the original ~90s
        self.assertGreater(remaining, timedelta(minutes=1, seconds=50))

    def test_bid_well_before_deadline_does_not_extend(self):
        from django.utils import timezone
        far_off = timezone.now() + timedelta(days=3)
        listing = Listing.objects.create(
            seller=self.seller, title="No Sniping Concern", animal_type="COW", age_months=1, weight_kg=1,
            purpose="MEAT", listing_mode="AUCTION", starting_price=1000, location="L",
            status=Listing.Status.ACTIVE, auction_deadline=far_off,
        )
        self.client.post(f"/api/listings/{listing.id}/bids/", {"amount": "2000"}, format="json")
        listing.refresh_from_db()
        self.assertEqual(listing.auction_deadline, far_off)


class ClientIpTests(TestCase):
    """The IP-velocity fraud rule is only as good as the IP it's fed."""

    def _request(self, remote_addr, forwarded=None):
        from django.test import RequestFactory

        meta = {"REMOTE_ADDR": remote_addr}
        if forwarded:
            meta["HTTP_X_FORWARDED_FOR"] = forwarded
        return RequestFactory().post("/", **meta)

    def test_spoofed_forwarded_for_is_ignored_by_default(self):
        from .serializers import _get_client_ip

        request = self._request("203.0.113.9", forwarded="1.2.3.4")
        self.assertEqual(_get_client_ip(request), "203.0.113.9")

    def test_with_one_trusted_proxy_the_proxy_appended_entry_is_used(self):
        from django.test import override_settings

        from .serializers import _get_client_ip

        # Client sent a fake "1.2.3.4"; our proxy appended the real peer.
        request = self._request("10.0.0.2", forwarded="1.2.3.4, 198.51.100.7")
        with override_settings(NUM_TRUSTED_PROXIES=1):
            self.assertEqual(_get_client_ip(request), "198.51.100.7")
