from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from listings.models import Listing

from .models import FeaturedPlacement, Payment
from .providers import JazzCashProvider
from .services import settle_payment, start_featured_payment

User = get_user_model()


def make_user(username, role="TRADER"):
    return User.objects.create_user(
        username=username, email=f"{username}@test.pk", password="pw-for-tests-only", role=role
    )


def make_listing(seller, **kwargs):
    defaults = dict(
        title="Sahiwal cow",
        animal_type=Listing.AnimalType.COW,
        age_months=36,
        weight_kg=Decimal("400.00"),
        purpose=Listing.Purpose.DAIRY,
        starting_price=Decimal("150000.00"),
        location="Okara",
        status=Listing.Status.ACTIVE,
    )
    defaults.update(kwargs)
    return Listing.objects.create(seller=seller, **defaults)


# Django's test runner forces DEBUG=False, and MockProvider correctly
# refuses to run outside DEBUG. Re-enabling it here is not a workaround:
# the refusal is the behaviour under test elsewhere, and these cases are
# about the checkout endpoint, not about the guard.
@override_settings(DEBUG=True)
class FeaturedCheckoutTests(TestCase):
    def setUp(self):
        self.seller = make_user("seller")
        self.other = make_user("other")
        self.listing = make_listing(self.seller)
        self.client = APIClient()

    def test_price_comes_from_tier_table_not_the_request(self):
        """A client that sends its own amount must not be able to set it."""
        self.client.force_authenticate(self.seller)
        response = self.client.post(
            reverse("payments:featured-checkout"),
            {"listing": str(self.listing.id), "tier": "PREMIUM", "amount": "1.00"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        payment = Payment.objects.get(reference=response.data["payment"]["reference"])
        self.assertEqual(payment.amount, FeaturedPlacement.TIERS["PREMIUM"]["price"])

    def test_cannot_promote_someone_elses_listing(self):
        self.client.force_authenticate(self.other)
        response = self.client.post(
            reverse("payments:featured-checkout"),
            {"listing": str(self.listing.id), "tier": "BASIC"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_anonymous_cannot_start_checkout(self):
        response = self.client.post(
            reverse("payments:featured-checkout"),
            {"listing": str(self.listing.id), "tier": "BASIC"},
            format="json",
        )
        self.assertIn(response.status_code, (401, 403))


class FulfilmentTests(TestCase):
    def setUp(self):
        self.seller = make_user("seller2")
        self.listing = make_listing(self.seller)

    def _pay(self, tier="BASIC"):
        return start_featured_payment(
            user=self.seller, listing=self.listing, tier=tier, provider_name="MOCK"
        )

    def test_success_creates_placement_and_sets_featured_until(self):
        payment = self._pay("PLUS")
        settle_payment(payment, succeeded=True, raw_response={"ok": True})

        self.listing.refresh_from_db()
        self.assertTrue(self.listing.is_featured)
        placement = FeaturedPlacement.objects.get(payment=payment)
        self.assertEqual(placement.tier, "PLUS")
        self.assertAlmostEqual(
            (placement.ends_at - placement.starts_at).days, 14, delta=1
        )

    def test_settlement_is_idempotent(self):
        """A gateway retry, or a user refreshing the return page, must not
        buy a second promotion window."""
        payment = self._pay()
        self.assertTrue(settle_payment(payment, succeeded=True, raw_response={}))
        self.assertFalse(settle_payment(payment, succeeded=True, raw_response={}))
        self.assertEqual(FeaturedPlacement.objects.filter(payment=payment).count(), 1)

    def test_second_purchase_extends_rather_than_overwrites(self):
        first = self._pay("BASIC")
        settle_payment(first, succeeded=True, raw_response={})
        self.listing.refresh_from_db()
        first_end = self.listing.featured_until

        second = self._pay("BASIC")
        settle_payment(second, succeeded=True, raw_response={})
        self.listing.refresh_from_db()

        self.assertGreater(self.listing.featured_until, first_end)
        self.assertAlmostEqual(
            (self.listing.featured_until - first_end).days, 7, delta=1
        )

    def test_failure_does_not_feature_the_listing(self):
        payment = self._pay()
        settle_payment(payment, succeeded=False, raw_response={}, failure_reason="Insufficient balance")

        self.listing.refresh_from_db()
        payment.refresh_from_db()
        self.assertFalse(self.listing.is_featured)
        self.assertEqual(payment.status, Payment.Status.FAILED)
        self.assertEqual(payment.failure_reason, "Insufficient balance")

    def test_failed_payment_cannot_later_be_settled_as_success(self):
        payment = self._pay()
        settle_payment(payment, succeeded=False, raw_response={}, failure_reason="declined")
        self.assertFalse(settle_payment(payment, succeeded=True, raw_response={}))
        self.assertEqual(FeaturedPlacement.objects.count(), 0)


@override_settings(
    JAZZCASH_MERCHANT_ID="MC00000",
    JAZZCASH_PASSWORD="testpassword",
    JAZZCASH_HASH_KEY="testhashkey123456",
)
class JazzCashSignatureTests(TestCase):
    def setUp(self):
        self.provider = JazzCashProvider()
        self.seller = make_user("seller3")
        self.listing = make_listing(self.seller)
        self.payment = start_featured_payment(
            user=self.seller, listing=self.listing, tier="BASIC", provider_name="JAZZCASH"
        )

    def test_amount_is_sent_in_paisa(self):
        """Sending rupees instead of paisa is a silent 100x undercharge and
        the most common integration bug with this gateway."""
        checkout = self.provider.build_checkout(self.payment, "https://example.pk/cb/")
        self.assertEqual(checkout["fields"]["pp_Amount"], "30000")  # Rs. 300.00

    def test_valid_callback_is_accepted(self):
        checkout = self.provider.build_checkout(self.payment, "https://example.pk/cb/")
        callback = {
            "pp_TxnRefNo": self.payment.reference,
            "pp_ResponseCode": "000",
            "pp_Amount": checkout["fields"]["pp_Amount"],
        }
        callback["pp_SecureHash"] = self.provider._sign(callback, "testhashkey123456")

        reference, ok, reason = self.provider.parse_callback(callback)
        self.assertEqual(reference, self.payment.reference)
        self.assertTrue(ok)

    def test_tampered_callback_is_rejected(self):
        """The whole security model rests on this: without it, anyone who
        knows a reference can POST themselves a free featured listing."""
        callback = {
            "pp_TxnRefNo": self.payment.reference,
            "pp_ResponseCode": "000",
            "pp_Amount": "30000",
        }
        callback["pp_SecureHash"] = self.provider._sign(callback, "testhashkey123456")
        callback["pp_Amount"] = "1"  # tamper after signing

        _, ok, reason = self.provider.parse_callback(callback)
        self.assertFalse(ok)
        self.assertIn("Signature", reason)

    def test_unsigned_callback_is_rejected(self):
        _, ok, _ = self.provider.parse_callback(
            {"pp_TxnRefNo": self.payment.reference, "pp_ResponseCode": "000"}
        )
        self.assertFalse(ok)

    def test_declined_response_code_is_a_failure(self):
        callback = {"pp_TxnRefNo": self.payment.reference, "pp_ResponseCode": "210",
                    "pp_ResponseMessage": "Insufficient balance"}
        callback["pp_SecureHash"] = self.provider._sign(callback, "testhashkey123456")
        _, ok, reason = self.provider.parse_callback(callback)
        self.assertFalse(ok)
        self.assertEqual(reason, "Insufficient balance")


@override_settings(DEBUG=True)
class CallbackEndpointTests(TestCase):
    def setUp(self):
        self.seller = make_user("seller4")
        self.listing = make_listing(self.seller)
        self.client = APIClient()

    def test_unknown_reference_is_rejected(self):
        response = self.client.post(
            reverse("payments:gateway-callback"), {"reference": "TDOESNOTEXIST", "decision": "APPROVE"}
        )
        self.assertEqual(response.status_code, 404)

    def test_mock_approval_settles_the_payment(self):
        payment = start_featured_payment(
            user=self.seller, listing=self.listing, tier="BASIC", provider_name="MOCK"
        )
        response = self.client.post(
            reverse("payments:gateway-callback"), {"reference": payment.reference, "decision": "APPROVE"}
        )
        self.assertEqual(response.status_code, 302)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.SUCCEEDED)


class ExpiryTests(TestCase):
    def test_expired_placement_clears_featured_until(self):
        from django.core.management import call_command

        seller = make_user("seller5")
        listing = make_listing(seller)
        payment = start_featured_payment(
            user=seller, listing=listing, tier="BASIC", provider_name="MOCK"
        )
        settle_payment(payment, succeeded=True, raw_response={})

        placement = FeaturedPlacement.objects.get(payment=payment)
        past = timezone.now() - timedelta(days=1)
        FeaturedPlacement.objects.filter(pk=placement.pk).update(ends_at=past)
        Listing.objects.filter(pk=listing.pk).update(featured_until=past)

        call_command("expire_featured_placements", verbosity=0)

        listing.refresh_from_db()
        placement.refresh_from_db()
        self.assertTrue(placement.is_expired)
        self.assertIsNone(listing.featured_until)


class MockProviderGuardTests(TestCase):
    def test_mock_provider_refuses_outside_debug(self):
        """Shipping to production with PAYMENT_PROVIDER unset must fail loudly,
        not quietly hand out free featured listings."""
        from .providers import MockProvider

        seller = make_user("seller6")
        listing = make_listing(seller)
        payment = start_featured_payment(
            user=seller, listing=listing, tier="BASIC", provider_name="MOCK"
        )
        with self.assertRaises(RuntimeError):
            MockProvider().build_checkout(payment, "https://example.pk/cb/")

    def test_unsigned_mock_callback_cannot_approve_outside_debug(self):
        """The callback endpoint is public. With DEBUG off, an unsigned
        mock "APPROVE" must not settle anything — it would otherwise be a
        free featured listing for anyone who can guess a reference."""
        seller = make_user("seller7")
        listing = make_listing(seller)
        payment = start_featured_payment(
            user=seller, listing=listing, tier="BASIC", provider_name="MOCK"
        )
        self.client.post(
            reverse("payments:gateway-callback"), {"reference": payment.reference, "decision": "APPROVE"}
        )
        payment.refresh_from_db()
        listing.refresh_from_db()
        self.assertNotEqual(payment.status, Payment.Status.SUCCEEDED)
        self.assertIsNone(listing.featured_until)


class FeaturedVisibilityTests(TestCase):
    """What a paid promotion actually buys: first place in the default
    browse order, and a flag the frontend renders as a Featured badge."""

    def setUp(self):
        self.seller = make_user("seller8")
        self.client = APIClient()

    def test_featured_listing_sorts_first_and_is_flagged(self):
        promoted = make_listing(self.seller, title="Promoted")
        newer = make_listing(self.seller, title="Newer, not promoted")
        payment = start_featured_payment(
            user=self.seller, listing=promoted, tier="BASIC", provider_name="MOCK"
        )
        settle_payment(payment, succeeded=True, raw_response={})

        results = self.client.get("/api/listings/").data["results"]
        self.assertEqual(results[0]["id"], str(promoted.id))
        self.assertTrue(results[0]["is_featured"])
        newer_row = next(r for r in results if r["id"] == str(newer.id))
        self.assertFalse(newer_row["is_featured"])

    def test_expired_window_no_longer_sorts_first(self):
        lapsed = make_listing(self.seller, title="Lapsed")
        Listing.objects.filter(pk=lapsed.pk).update(featured_until=timezone.now() - timedelta(minutes=1))
        newer = make_listing(self.seller, title="Newer")

        results = self.client.get("/api/listings/").data["results"]
        self.assertEqual(results[0]["id"], str(newer.id))

    def test_seller_cannot_grant_themselves_featured_or_a_winner(self):
        listing = make_listing(self.seller)
        stranger = make_user("stranger8")
        self.client.force_authenticate(self.seller)
        self.client.patch(
            f"/api/listings/{listing.id}/",
            {"featured_until": "2030-01-01T00:00:00Z", "winner": str(stranger.id)},
            format="json",
        )
        listing.refresh_from_db()
        self.assertIsNone(listing.featured_until)
        self.assertIsNone(listing.winner)
