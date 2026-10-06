from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from listings.models import Listing
from users.models import User
from vet.models import Appointment, VetSlot
from .models import Review


def make_user(username, **kwargs):
    return User.objects.create_user(username=username, email=f"{username}@test.pk", password="p12345678", **kwargs)


class TwoWayReviewTests(TestCase):
    def setUp(self):
        self.seller = make_user("tw_seller")
        self.buyer = make_user("tw_buyer")
        self.listing = Listing.objects.create(
            seller=self.seller, winner=self.buyer, title="Beetal goat", animal_type="GOAT", age_months=14,
            weight_kg=Decimal("45"), purpose="QURBANI", starting_price=Decimal("90000"), city="Multan",
            location="Multan", status=Listing.Status.SOLD,
        )

    def _client(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def test_buyer_reviews_seller_and_seller_reviews_buyer(self):
        r = self._client(self.buyer).post("/api/reviews/", {"listing": str(self.listing.id), "rating": 5}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["reviewee_role"], "SELLER")

        r = self._client(self.seller).post("/api/reviews/", {"listing": str(self.listing.id), "rating": 4}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["reviewee_role"], "BUYER")

        self.buyer.refresh_from_db()
        self.assertEqual(self.buyer.rating_count, 1)

    def test_pending_reviews_include_both_sides(self):
        seller_pending = self._client(self.seller).get("/api/reviews/mine/pending/").json()
        self.assertEqual([p["reviewee_role"] for p in seller_pending], ["BUYER"])

    def test_reviewee_can_reply_once(self):
        self._client(self.buyer).post("/api/reviews/", {"listing": str(self.listing.id), "rating": 2, "comment": "Late"}, format="json")
        review = Review.objects.get()
        seller = self._client(self.seller)
        self.assertEqual(seller.post(f"/api/reviews/{review.id}/reply/", {"reply": "Traffic on the motorway"}, format="json").status_code, 200)
        self.assertEqual(seller.post(f"/api/reviews/{review.id}/reply/", {"reply": "Again"}, format="json").status_code, 400)
        # Nobody else can reply.
        self.assertEqual(self._client(self.buyer).post(f"/api/reviews/{review.id}/reply/", {"reply": "x"}, format="json").status_code, 404)


class VetReviewTests(TestCase):
    def setUp(self):
        self.vet = make_user("tw_vet", role=User.Role.VET, pvmc_verified=True, consultation_fee=Decimal("1500"))
        self.patient = make_user("tw_patient")
        slot = VetSlot.objects.create(vet=self.vet, date="2026-09-01", start_time="10:00", end_time="10:30", is_booked=True)
        self.appointment = Appointment.objects.create(
            patient=self.patient, vet=self.vet, slot=slot, reason="Limping", consultation_fee=Decimal("1500"),
        )
        self.client = APIClient()
        self.client.force_authenticate(self.patient)

    def test_only_completed_consultations_can_be_reviewed(self):
        payload = {"appointment": str(self.appointment.id), "rating": 5}
        self.assertEqual(self.client.post("/api/reviews/", payload, format="json").status_code, 400)

        Appointment.objects.filter(pk=self.appointment.pk).update(status=Appointment.Status.COMPLETED)
        r = self.client.post("/api/reviews/", payload, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["reviewee_role"], "VET")
        self.vet.refresh_from_db()
        self.assertEqual(self.vet.rating_count, 1)
