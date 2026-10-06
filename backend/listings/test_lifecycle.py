"""Listing lifecycle: validation, photo processing, city filter, expiry and
renewal, views, mark-as-sold, similar listings, reports and blocks."""

import io
from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from messaging.models import Conversation
from safety.models import Block, Report
from users.models import User
from .models import Listing, ListingImage


def make_user(username, **kwargs):
    return User.objects.create_user(
        username=username, email=f"{username}@test.pk", password="p12345678", email_verified=True, **kwargs
    )


def make_listing(seller, **kwargs):
    defaults = dict(
        title="Sahiwal cow", animal_type=Listing.AnimalType.COW, age_months=36, weight_kg=Decimal("400"),
        purpose=Listing.Purpose.DAIRY, starting_price=Decimal("150000"), city="Okara", location="Okara",
        status=Listing.Status.ACTIVE,
    )
    defaults.update(kwargs)
    return Listing.objects.create(seller=seller, **defaults)


def photo(name="cow.jpg", size=(3000, 2000)):
    buffer = io.BytesIO()
    image = Image.new("RGB", size, "brown")
    exif = image.getexif()
    exif[0x8825] = {2: (31.0, 30.0, 0.0)}  # a GPS block, as a phone would write
    image.save(buffer, format="JPEG", exif=exif)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/jpeg")


class CreateValidationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.seller = make_user("vseller")
        self.client.force_authenticate(self.seller)

    def payload(self, **overrides):
        data = {
            "title": "Healthy goat", "description": "", "animal_type": "GOAT", "breed": "Beetal",
            "age_months": 14, "weight_kg": "45", "purpose": "QURBANI", "listing_mode": "FIXED",
            "starting_price": "85000", "city": "Multan", "location": "Shujabad road",
            "uploaded_images": [photo()],
        }
        data.update(overrides)
        return data

    def test_negative_or_tiny_price_rejected(self):
        for price in ("-5", "0", "100"):
            r = self.client.post("/api/listings/", self.payload(starting_price=price), format="multipart")
            self.assertEqual(r.status_code, 400, price)
            self.assertIn("starting_price", r.json())

    def test_auction_deadline_must_be_in_a_sane_window(self):
        past = (timezone.now() - timedelta(hours=1)).isoformat()
        too_far = (timezone.now() + timedelta(days=45)).isoformat()
        for deadline in (past, too_far):
            r = self.client.post(
                "/api/listings/", self.payload(listing_mode="AUCTION", auction_deadline=deadline), format="multipart"
            )
            self.assertEqual(r.status_code, 400)
            self.assertIn("auction_deadline", r.json())

    def test_city_is_required_and_must_be_known(self):
        self.assertEqual(self.client.post("/api/listings/", self.payload(city=""), format="multipart").status_code, 400)
        self.assertEqual(self.client.post("/api/listings/", self.payload(city="Atlantis"), format="multipart").status_code, 400)

    def test_too_many_photos_rejected(self):
        r = self.client.post("/api/listings/", self.payload(uploaded_images=[photo(f"{i}.jpg", (50, 50)) for i in range(11)]), format="multipart")
        self.assertEqual(r.status_code, 400)

    def test_photos_are_downscaled_stripped_and_thumbnailed(self):
        r = self.client.post("/api/listings/", self.payload(), format="multipart")
        self.assertEqual(r.status_code, 201, r.json())
        stored = ListingImage.objects.get(listing_id=r.json()["id"])
        with Image.open(stored.image) as full:
            self.assertLessEqual(max(full.size), 1600)
            self.assertNotIn(0x8825, full.getexif())  # GPS gone
        with Image.open(stored.thumbnail) as thumb:
            self.assertLessEqual(max(thumb.size), 480)

    def test_verified_seller_listing_goes_live_with_an_expiry(self):
        self.seller.cnic_verified = True
        self.seller.save()
        r = self.client.post("/api/listings/", self.payload(), format="multipart")
        listing = Listing.objects.get(pk=r.json()["id"])
        self.assertEqual(listing.status, Listing.Status.ACTIVE)
        self.assertGreater(listing.expires_at, timezone.now() + timedelta(days=29))


class BrowseTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.seller = make_user("bseller")

    def test_city_filter_is_exact(self):
        make_listing(self.seller, city="Multan", title="Multan cow")
        make_listing(self.seller, city="Lahore", title="Lahore cow")
        titles = [r["title"] for r in self.client.get("/api/listings/", {"city": "Multan"}).json()["results"]]
        self.assertEqual(titles, ["Multan cow"])

    def test_auction_card_shows_current_bid(self):
        from bidding.models import Bid

        auction = make_listing(
            self.seller, listing_mode=Listing.ListingMode.AUCTION, auction_deadline=timezone.now() + timedelta(days=1)
        )
        Bid.objects.create(listing=auction, bidder=make_user("bidder"), amount=Decimal("175000"))
        row = self.client.get("/api/listings/").json()["results"][0]
        self.assertEqual(Decimal(row["current_bid"]), Decimal("175000"))

    def test_views_count_once_per_viewer_and_not_for_the_seller(self):
        listing = make_listing(self.seller)
        viewer = APIClient()
        viewer.force_authenticate(make_user("viewer"))
        viewer.get(f"/api/listings/{listing.id}/")
        viewer.get(f"/api/listings/{listing.id}/")
        owner = APIClient()
        owner.force_authenticate(self.seller)
        owner.get(f"/api/listings/{listing.id}/")
        listing.refresh_from_db()
        self.assertEqual(listing.view_count, 1)

    def test_similar_listings_same_animal_near_price(self):
        base = make_listing(self.seller, starting_price=Decimal("100000"))
        close = make_listing(self.seller, starting_price=Decimal("120000"), title="Close match")
        make_listing(self.seller, starting_price=Decimal("500000"), title="Too expensive")
        make_listing(self.seller, animal_type=Listing.AnimalType.GOAT, starting_price=Decimal("100000"), title="Goat")
        ids = [r["id"] for r in self.client.get(f"/api/listings/{base.id}/similar/").json()]
        self.assertEqual(ids, [str(close.id)])


class ExpiryAndRenewalTests(TestCase):
    def setUp(self):
        self.seller = make_user("eseller")
        self.client = APIClient()
        self.client.force_authenticate(self.seller)

    def test_expired_listings_leave_the_feed_and_can_be_renewed(self):
        listing = make_listing(self.seller, expires_at=timezone.now() - timedelta(minutes=1))
        call_command("expire_listings", verbosity=0)
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.Status.EXPIRED)
        self.assertEqual(APIClient().get("/api/listings/").json()["count"], 0)

        r = self.client.post(f"/api/listings/{listing.id}/renew/")
        self.assertEqual(r.status_code, 200)
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.Status.ACTIVE)
        self.assertGreater(listing.expires_at, timezone.now() + timedelta(days=29))

    def test_fresh_listing_cannot_be_renewed_early(self):
        listing = make_listing(self.seller, expires_at=timezone.now() + timedelta(days=20))
        self.assertEqual(self.client.post(f"/api/listings/{listing.id}/renew/").status_code, 400)

    def test_seller_is_warned_once_before_expiry(self):
        from notifications.models import Notification

        make_listing(self.seller, expires_at=timezone.now() + timedelta(days=1))
        call_command("expire_listings", verbosity=0)
        call_command("expire_listings", verbosity=0)
        self.assertEqual(
            Notification.objects.filter(user=self.seller, notification_type=Notification.Type.LISTING_EXPIRING).count(), 1
        )


class MarkSoldTests(TestCase):
    def setUp(self):
        self.seller = make_user("sseller")
        self.buyer = make_user("sbuyer")
        self.listing = make_listing(self.seller)
        Conversation.objects.create(listing=self.listing, buyer=self.buyer, seller=self.seller)
        self.client = APIClient()
        self.client.force_authenticate(self.seller)

    def test_candidates_are_people_who_messaged(self):
        r = self.client.get(f"/api/listings/{self.listing.id}/buyer-candidates/")
        self.assertEqual([c["id"] for c in r.json()], [str(self.buyer.id)])

    def test_mark_sold_to_buyer(self):
        r = self.client.post(
            f"/api/listings/{self.listing.id}/mark-sold/", {"buyer": str(self.buyer.id), "sold_price": "140000"}, format="json"
        )
        self.assertEqual(r.status_code, 200)
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, Listing.Status.SOLD)
        self.assertEqual(self.listing.winner, self.buyer)

    def test_cannot_name_a_stranger_as_buyer(self):
        stranger = make_user("stranger")
        r = self.client.post(f"/api/listings/{self.listing.id}/mark-sold/", {"buyer": str(stranger.id)}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_only_the_seller_can_mark_sold(self):
        other = APIClient()
        other.force_authenticate(self.buyer)
        self.assertEqual(other.post(f"/api/listings/{self.listing.id}/mark-sold/", {}, format="json").status_code, 404)


class ReportAndBlockTests(TestCase):
    def setUp(self):
        cache.clear()
        self.seller = make_user("rseller")
        self.buyer = make_user("rbuyer")
        self.listing = make_listing(self.seller)
        self.client = APIClient()
        self.client.force_authenticate(self.buyer)

    def test_report_listing_once(self):
        payload = {"listing": str(self.listing.id), "reason": "SCAM", "details": "Asked for advance payment"}
        self.assertEqual(self.client.post("/api/safety/reports/", payload, format="json").status_code, 201)
        self.assertEqual(self.client.post("/api/safety/reports/", payload, format="json").status_code, 400)
        self.assertEqual(Report.objects.count(), 1)

    def test_cannot_report_own_listing(self):
        seller_client = APIClient()
        seller_client.force_authenticate(self.seller)
        r = seller_client.post("/api/safety/reports/", {"listing": str(self.listing.id), "reason": "SPAM"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_admin_resolves_and_it_is_audited(self):
        from audit.models import AuditLog

        self.client.post("/api/safety/reports/", {"reported_user": str(self.seller.id), "reason": "ABUSE"}, format="json")
        admin = User.objects.create_superuser(username="radmin", password="p12345678", email="r@test.pk")
        admin_client = APIClient()
        admin_client.force_authenticate(admin)
        report = Report.objects.get()
        r = admin_client.post(f"/api/safety/admin/reports/{report.id}/resolve/", {"status": "ACTIONED", "note": "Suspended"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="report.resolve", actor=admin).exists())

    def test_block_stops_messaging_both_ways(self):
        conversation = Conversation.objects.create(listing=self.listing, buyer=self.buyer, seller=self.seller)
        seller_client = APIClient()
        seller_client.force_authenticate(self.seller)
        seller_client.post("/api/safety/blocks/", {"blocked": str(self.buyer.id)}, format="json")

        url = f"/api/messaging/conversations/{conversation.id}/messages/"
        self.assertEqual(self.client.post(url, {"body": "hello?"}, format="json").status_code, 403)
        self.assertEqual(seller_client.post(url, {"body": "hi"}, format="json").status_code, 403)

        seller_client.delete(f"/api/safety/blocks/{self.buyer.id}/")
        self.assertFalse(Block.objects.exists())
        self.assertEqual(self.client.post(url, {"body": "hello again"}, format="json").status_code, 201)
