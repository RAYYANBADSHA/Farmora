import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.cache import cache
from unittest import mock

from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from users.models import User
from .models import Listing
from users.testing import api_login


def make_image(name="t.jpg"):
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), "green").save(buf, format="JPEG")
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type="image/jpeg")


# make_image() is a plain green square, not a real cow photo, so the cattle
# gate would (correctly) refuse these COW listings. Turn it off here; the
# refusal itself is covered by CowListingPhotoGateTests below.
@override_settings(DISEASE_CATTLE_GATE_ENABLED=False)
class ListingCreationTests(TestCase):
    def setUp(self):
        cache.clear()  # reset throttle counters between tests — otherwise the login rate limit (correctly working) blocks tests after ~10 logins in one run
        self.client = APIClient()
        self.seller = User.objects.create_user(
            username="lseller", password="p12345678", role=User.Role.TRADER, cnic_number="1"
        )
        api_login(self.client, "lseller", "p12345678")

    def _payload(self, **overrides):
        payload = {
            "title": "Test Cow", "animal_type": "COW", "age_months": 20, "weight_kg": "250.00",
            "purpose": "DAIRY", "listing_mode": "FIXED", "starting_price": "50000.00",
            "city": "Lahore", "location": "Lahore", "uploaded_images": [make_image()],
        }
        payload.update(overrides)
        return payload

    def test_create_listing_returns_id_in_response(self):
        r = self.client.post("/api/listings/", self._payload(), format="multipart")
        self.assertEqual(r.status_code, 201)
        self.assertIn("id", r.json())

    def test_unverified_seller_listing_is_pending_review(self):
        r = self.client.post("/api/listings/", self._payload(), format="multipart")
        self.assertEqual(r.json()["status"], "PENDING_REVIEW")

    def test_cnic_verified_seller_auto_approved(self):
        self.seller.cnic_verified = True
        self.seller.save()
        r = self.client.post("/api/listings/", self._payload(title="Verified Cow"), format="multipart")
        self.assertEqual(r.json()["status"], "ACTIVE")

    def test_auction_requires_deadline(self):
        r = self.client.post("/api/listings/", self._payload(listing_mode="AUCTION", auction_deadline=""), format="multipart")
        self.assertEqual(r.status_code, 400)

    def test_invalid_video_format_rejected_and_no_orphan_listing_created(self):
        bad_video = SimpleUploadedFile("clip.exe", b"not-a-video", content_type="application/octet-stream")
        r = self.client.post("/api/listings/", self._payload(title="Bad Video Listing", uploaded_video=bad_video), format="multipart")
        self.assertEqual(r.status_code, 400)
        self.assertFalse(Listing.objects.filter(title="Bad Video Listing").exists())


class ListingModificationRuleTests(TestCase):
    """The can_be_modified rule: editable/closeable only before a bid
    exists, per spec 6.1's exact wording."""

    def setUp(self):
        cache.clear()  # reset throttle counters between tests — otherwise the login rate limit (correctly working) blocks tests after ~10 logins in one run
        self.client = APIClient()
        self.seller = User.objects.create_user(username="mseller", password="p12345678", role=User.Role.TRADER, cnic_number="1", cnic_verified=True)
        self.buyer = User.objects.create_user(username="mbuyer", password="p12345678", role=User.Role.TRADER)
        self.listing = Listing.objects.create(
            seller=self.seller, title="Auction Cow", animal_type="COW", age_months=1, weight_kg=1,
            purpose="MEAT", listing_mode="AUCTION", starting_price=1000, location="L",
            status=Listing.Status.ACTIVE, auction_deadline="2030-01-01T00:00:00Z",
        )

    def _auth_as(self, username):
        api_login(self.client, username, "p12345678")

    def test_owner_can_edit_before_any_bid(self):
        self._auth_as("mseller")
        r = self.client.patch(f"/api/listings/{self.listing.id}/", {"title": "Edited"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["title"], "Edited")

    def test_edit_requeues_active_listing_for_review(self):
        self._auth_as("mseller")
        r = self.client.patch(f"/api/listings/{self.listing.id}/", {"title": "Edited"}, format="json")
        self.assertEqual(r.json()["status"], "PENDING_REVIEW")

    def test_owner_can_close_before_any_bid(self):
        self._auth_as("mseller")
        r = self.client.post(f"/api/listings/{self.listing.id}/close/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "CLOSED")

    def test_edit_blocked_once_a_bid_exists(self):
        self._auth_as("mbuyer")
        self.client.post(f"/api/listings/{self.listing.id}/bids/", {"amount": "2000"}, format="json")
        self._auth_as("mseller")
        r = self.client.patch(f"/api/listings/{self.listing.id}/", {"title": "Should Fail"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_close_blocked_once_a_bid_exists(self):
        self._auth_as("mbuyer")
        self.client.post(f"/api/listings/{self.listing.id}/bids/", {"amount": "2000"}, format="json")
        self._auth_as("mseller")
        r = self.client.post(f"/api/listings/{self.listing.id}/close/")
        self.assertEqual(r.status_code, 400)

    def test_different_seller_cannot_close_someone_elses_listing(self):
        other = User.objects.create_user(username="other_seller", password="p12345678", role=User.Role.TRADER, cnic_number="2")
        self._auth_as("other_seller")
        r = self.client.post(f"/api/listings/{self.listing.id}/close/")
        self.assertEqual(r.status_code, 404)


class ListingVisibilityTests(TestCase):
    """Non-active listings must not leak to the public or to unrelated users."""

    def setUp(self):
        cache.clear()  # reset throttle counters between tests — otherwise the login rate limit (correctly working) blocks tests after ~10 logins in one run
        self.client = APIClient()
        self.seller = User.objects.create_user(username="vseller", password="p12345678", role=User.Role.TRADER, cnic_number="1")
        self.other_buyer = User.objects.create_user(username="obuyer", password="p12345678", role=User.Role.TRADER)
        self.pending = Listing.objects.create(
            seller=self.seller, title="Unapproved", animal_type="COW", age_months=1, weight_kg=1,
            purpose="MEAT", listing_mode="FIXED", starting_price=1000, location="L",
            status=Listing.Status.PENDING_REVIEW,
        )

    def test_anonymous_cannot_see_pending_listing(self):
        r = self.client.get(f"/api/listings/{self.pending.id}/")
        self.assertEqual(r.status_code, 404)

    def test_unrelated_authenticated_user_cannot_see_pending_listing(self):
        api_login(self.client, "obuyer", "p12345678")
        r = self.client.get(f"/api/listings/{self.pending.id}/")
        self.assertEqual(r.status_code, 404)

    def test_owner_can_see_own_pending_listing(self):
        api_login(self.client, "vseller", "p12345678")
        r = self.client.get(f"/api/listings/{self.pending.id}/")
        self.assertEqual(r.status_code, 200)

    def test_anonymous_can_view_bid_history_of_active_listing(self):
        active = Listing.objects.create(
            seller=self.seller, title="Active Auction", animal_type="COW", age_months=1, weight_kg=1,
            purpose="MEAT", listing_mode="AUCTION", starting_price=1000, location="L",
            status=Listing.Status.ACTIVE, auction_deadline="2030-01-01T00:00:00Z",
        )
        r = self.client.get(f"/api/listings/{active.id}/bids/")
        self.assertEqual(r.status_code, 200)


class CowListingPhotoGateTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        User.objects.create_user(
            username="gseller", password="p12345678", role=User.Role.TRADER, cnic_number="1"
        )
        api_login(self.client, "gseller", "p12345678")

    def _post(self, animal_type):
        return self.client.post("/api/listings/", {
            "title": "Gate test", "animal_type": animal_type, "age_months": 20, "weight_kg": "250.00",
            "purpose": "DAIRY", "listing_mode": "FIXED", "starting_price": "50000.00",
            "city": "Lahore", "location": "Lahore", "uploaded_images": [make_image()],
        }, format="multipart")

    @mock.patch("disease_detection.species_gate.species_issues", return_value=(["not_cattle"], {}))
    def test_cow_listing_with_non_cow_first_photo_is_refused(self, _gate):
        r = self._post("COW")
        self.assertEqual(r.status_code, 400)
        self.assertIn("uploaded_images", r.data)
        self.assertFalse(Listing.objects.exists())

    @mock.patch("disease_detection.species_gate.species_issues", return_value=([], {}))
    def test_cow_listing_with_cow_first_photo_is_accepted(self, _gate):
        self.assertEqual(self._post("COW").status_code, 201)


@override_settings(DISEASE_CATTLE_GATE_ENABLED=False)
class ListingFieldValidationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        User.objects.create_user(username="vseller", password="p12345678", role=User.Role.TRADER, cnic_number="1")
        api_login(self.client, "vseller", "p12345678")

    def _post(self, **overrides):
        payload = {
            "title": "Healthy Sahiwal", "animal_type": "COW", "age_months": 20, "weight_kg": "250.00",
            "purpose": "DAIRY", "listing_mode": "FIXED", "starting_price": "50000.00",
            "city": "Lahore", "location": "Model Town", "uploaded_images": [make_image()],
        }
        payload.update(overrides)
        return self.client.post("/api/listings/", payload, format="multipart")

    def test_junk_location_is_rejected(self):
        r = self._post(location="1")
        self.assertEqual(r.status_code, 400)
        self.assertIn("location", r.data)

    def test_junk_breed_is_rejected(self):
        r = self._post(breed="123")
        self.assertEqual(r.status_code, 400)
        self.assertIn("breed", r.data)

    def test_overlong_description_is_rejected(self):
        r = self._post(description="x" * 2001)
        self.assertEqual(r.status_code, 400)
        self.assertIn("description", r.data)

    def test_listing_without_photo_is_rejected(self):
        payload = {"uploaded_images": []}
        r = self._post(**payload)
        self.assertEqual(r.status_code, 400)
        self.assertIn("uploaded_images", r.data)

    def test_valid_listing_is_accepted(self):
        self.assertEqual(self._post(breed="Sahiwal", description="Calm, vaccinated.").status_code, 201)
