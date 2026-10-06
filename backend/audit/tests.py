from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from listings.models import Listing
from payments.services import settle_payment, start_featured_payment
from users.models import User
from .models import AuditLog


class AdminScreensTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username="au_admin", password="p12345678", email="au@test.pk")
        self.trader = User.objects.create_user(username="au_trader", email="t@test.pk", password="p12345678")
        self.admin_client = APIClient()
        self.admin_client.force_authenticate(self.admin)

    def test_moderation_actions_are_logged_and_listed_for_staff_only(self):
        self.admin_client.post(f"/api/auth/admin/users/{self.trader.id}/moderate/", {"action": "suspend", "reason": "Spam"}, format="json")
        entry = AuditLog.objects.get(action="user.suspend")
        self.assertEqual(entry.actor, self.admin)
        self.assertEqual(entry.details["reason"], "Spam")

        rows = self.admin_client.get("/api/audit/", {"target_id": str(self.trader.id)}).json()["results"]
        self.assertEqual(rows[0]["action"], "user.suspend")

        self.trader.is_suspended = False
        self.trader.save()
        other = APIClient()
        other.force_authenticate(self.trader)
        self.assertEqual(other.get("/api/audit/").status_code, 403)

    def test_revenue_summary_counts_settled_featured_payments(self):
        listing = Listing.objects.create(
            seller=self.trader, title="Cholistani cow", animal_type="COW", age_months=30, weight_kg=Decimal("350"),
            purpose="DAIRY", starting_price=Decimal("180000"), city="Bahawalpur", location="Bahawalpur",
            status=Listing.Status.ACTIVE,
        )
        settle_payment(start_featured_payment(user=self.trader, listing=listing, tier="PLUS", provider_name="MOCK"),
                       succeeded=True, raw_response={})
        start_featured_payment(user=self.trader, listing=listing, tier="BASIC", provider_name="MOCK")  # never paid

        data = self.admin_client.get("/api/payments/admin/revenue/").json()
        self.assertEqual(Decimal(data["featured_revenue"]), Decimal("500"))
        self.assertEqual(data["featured_count"], 1)
        self.assertEqual(Decimal(data["platform_revenue"]), Decimal("500"))
        self.assertEqual(len(data["monthly"]), 1)
