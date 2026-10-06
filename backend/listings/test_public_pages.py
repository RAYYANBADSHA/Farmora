"""Public, logged-out surfaces: homepage stats, recent reviews, link
previews, sitemap/robots and the contact form."""

from decimal import Decimal

from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from reviews.models import Review
from safety.models import ContactMessage
from users.models import User
from .models import Listing


class PublicPagesTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.seller = User.objects.create_user(
            username="pp_seller", email="pp@test.pk", password="p12345678", cnic_verified=True, first_name="Imran"
        )
        self.listing = Listing.objects.create(
            seller=self.seller, title="Teddy goat pair", animal_type="GOAT", breed="Teddy", age_months=10,
            weight_kg=Decimal("25"), purpose="QURBANI", starting_price=Decimal("70000"), city="Lahore",
            location="Bhatti Chowk", status=Listing.Status.ACTIVE,
        )

    def test_stats_are_real_counts(self):
        Listing.objects.create(
            seller=self.seller, title="Sold cow here", animal_type="COW", age_months=30, weight_kg=Decimal("300"),
            purpose="DAIRY", starting_price=Decimal("150000"), city="Lahore", location="Lahore", status=Listing.Status.SOLD,
        )
        data = self.client.get("/api/listings/stats/").json()
        self.assertEqual(data["active_listings"], 1)
        self.assertEqual(data["animals_sold"], 1)
        self.assertEqual(data["verified_sellers"], 1)

    def test_recent_reviews_only_show_written_good_seller_reviews(self):
        buyer = User.objects.create_user(username="pp_buyer", email="b@test.pk", password="p12345678")
        sold = Listing.objects.create(
            seller=self.seller, winner=buyer, title="Sold goat here", animal_type="GOAT", age_months=12,
            weight_kg=Decimal("30"), purpose="MEAT", starting_price=Decimal("50000"), city="Lahore", location="Lahore",
            status=Listing.Status.SOLD,
        )
        Review.objects.create(listing=sold, reviewer=buyer, reviewee=self.seller, rating=5, comment="Healthy goat, honest seller")
        Review.objects.create(listing=sold, reviewer=self.seller, reviewee=buyer, rating=5, comment="Paid on time",
                              reviewee_role=Review.RevieweeRole.BUYER)
        rows = self.client.get("/api/reviews/recent/").json()
        self.assertEqual([r["comment"] for r in rows], ["Healthy goat, honest seller"])
        self.assertEqual(rows[0]["reviewee_name"], "Imran")

    def test_share_page_has_preview_tags_and_redirects(self):
        html = self.client.get(f"/share/listings/{self.listing.id}/").content.decode()
        self.assertIn('property="og:title" content="Teddy goat pair"', html)
        self.assertIn("Rs. 70,000", html)
        self.assertIn(f"/listings/{self.listing.id}", html)

    def test_share_page_hides_unapproved_listings(self):
        Listing.objects.filter(pk=self.listing.pk).update(status=Listing.Status.PENDING_REVIEW)
        self.assertEqual(self.client.get(f"/share/listings/{self.listing.id}/").status_code, 404)

    def test_sitemap_and_robots(self):
        sitemap = self.client.get("/sitemap.xml").content.decode()
        self.assertIn(f"/listings/{self.listing.id}", sitemap)
        robots = self.client.get("/robots.txt").content.decode()
        self.assertIn("Disallow: /dashboard", robots)
        self.assertIn("Sitemap:", robots)

    def test_contact_form_is_stored_and_emailed_to_staff(self):
        User.objects.create_superuser(username="pp_admin", password="p12345678", email="ops@test.pk")
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post("/api/safety/contact/", {
                "name": "Ali", "email": "ali@test.pk", "topic": "PAYMENT", "message": "My refund hasn't arrived.",
            }, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(ContactMessage.objects.count(), 1)
        self.assertEqual(mail.outbox[-1].to, ["ops@test.pk"])
        self.assertIn("My refund hasn't arrived.", mail.outbox[-1].body)
