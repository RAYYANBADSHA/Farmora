from decimal import Decimal

from django.urls import reverse
from rest_framework.test import APITestCase

from listings.models import Listing
from users.models import User
from .engine import calculate_diet_plan
from .models import DietPlan


class DietEngineTests(APITestCase):
    def test_basic_calculation_returns_positive_values(self):
        result = calculate_diet_plan("COW", Decimal("300"), "DAIRY", "HEALTHY", 36)
        self.assertGreater(result["dry_matter_intake_kg"], 0)
        self.assertGreater(result["water_liters"], 0)
        self.assertEqual(
            result["green_fodder_kg"] + result["dry_fodder_kg"] + result["concentrate_kg"],
            result["dry_matter_intake_kg"],
        )

    def test_recovering_animal_gets_reduced_intake(self):
        healthy = calculate_diet_plan("COW", Decimal("300"), "MEAT", "HEALTHY", 36)
        recovering = calculate_diet_plan("COW", Decimal("300"), "MEAT", "RECOVERING", 36)
        self.assertLess(recovering["dry_matter_intake_kg"], healthy["dry_matter_intake_kg"])
        self.assertIn("Vet-on-Demand", recovering["notes"])

    def test_camel_has_lower_water_multiplier_than_cow(self):
        cow = calculate_diet_plan("COW", Decimal("300"), "MEAT", "HEALTHY", 36)
        camel = calculate_diet_plan("CAMEL", Decimal("300"), "MEAT", "HEALTHY", 36)
        # Camels drink less per kg of feed even though intake itself differs too.
        cow_ratio = cow["water_liters"] / cow["dry_matter_intake_kg"]
        camel_ratio = camel["water_liters"] / camel["dry_matter_intake_kg"]
        self.assertLess(camel_ratio, cow_ratio)


class DietCalculateViewTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="farmer1", password="pass12345", role=User.Role.TRADER)

    def _payload(self, **overrides):
        payload = {
            "animal_type": "COW",
            "breed": "Sahiwal",
            "age_months": 24,
            "weight_kg": "250.00",
            "purpose": "DAIRY",
            "health_status": "HEALTHY",
        }
        payload.update(overrides)
        return payload

    def test_calculate_requires_login(self):
        # Product decision: the Diet Advisor now requires an account
        # before it'll run at all, reversing the earlier "open to
        # browse" design.
        response = self.client.post(reverse("nutrition:calculate"), self._payload(), format="json")
        self.assertEqual(response.status_code, 401)

    def test_authenticated_calculation_is_saved_by_default(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(reverse("nutrition:calculate"), self._payload(), format="json")
        self.assertEqual(response.status_code, 201)
        self.assertIsNotNone(response.data["id"])
        self.assertEqual(DietPlan.objects.filter(user=self.user).count(), 1)

    def test_authenticated_calculation_can_opt_out_of_saving(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(reverse("nutrition:calculate"), self._payload(save=False), format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(DietPlan.objects.count(), 0)

    def test_history_only_returns_own_plans(self):
        other = User.objects.create_user(username="farmer2", password="pass12345", role=User.Role.TRADER)
        DietPlan.objects.create(
            user=other, animal_type="GOAT", age_months=12, weight_kg=Decimal("30"), purpose="MEAT",
            dry_matter_intake_kg=Decimal("1"), green_fodder_kg=Decimal("0.5"), dry_fodder_kg=Decimal("0.3"),
            concentrate_kg=Decimal("0.2"), water_liters=Decimal("3"), expected_weight_gain_kg_per_month=Decimal("1"),
        )
        self.client.force_authenticate(self.user)
        response = self.client.get(reverse("nutrition:history"))
        self.assertEqual(response.status_code, 200)
        # The endpoint is paginated, so response.data is the page envelope
        # ({count, next, previous, results}) and len() of it is 4 regardless
        # of how many plans came back. The view filters correctly; the
        # original assertion was reading the envelope, not the rows.
        self.assertEqual(response.data["count"], 0)
        self.assertEqual(response.data["results"], [])


class ListingAutoTriggerTests(APITestCase):
    def test_creating_listing_auto_generates_diet_plan(self):
        seller = User.objects.create_user(username="seller1", password="pass12345", role=User.Role.TRADER)
        listing = Listing.objects.create(
            seller=seller, title="Healthy Sahiwal Cow", animal_type="COW", age_months=30,
            weight_kg=Decimal("280"), purpose="DAIRY", starting_price=Decimal("150000"), location="Lahore",
        )
        plan = DietPlan.objects.filter(listing=listing).first()
        self.assertIsNotNone(plan)
        self.assertEqual(plan.source, DietPlan.Source.LISTING)
        self.assertEqual(plan.user, seller)
