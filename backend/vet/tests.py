from decimal import Decimal

from django.urls import reverse
from rest_framework.test import APITestCase

from users.models import User
from .models import Appointment, VetSlot


class VetVisibilityTests(APITestCase):
    def setUp(self):
        self.verified_vet = User.objects.create_user(
            username="drvet", password="pass12345", role=User.Role.VET,
            pvmc_verified=True, consultation_fee=Decimal("1500"),
        )
        self.unverified_vet = User.objects.create_user(
            username="drunverified", password="pass12345", role=User.Role.VET, pvmc_verified=False,
        )

    def test_public_list_only_shows_verified_vets(self):
        response = self.client.get(reverse("vet:vet-list"))
        usernames = [v["username"] for v in response.data["results"]] if isinstance(response.data, dict) else [v["username"] for v in response.data]
        self.assertIn("drvet", usernames)
        self.assertNotIn("drunverified", usernames)

    def test_browsing_does_not_require_login(self):
        response = self.client.get(reverse("vet:vet-detail", args=[self.verified_vet.id]))
        self.assertEqual(response.status_code, 200)


class BookingFlowTests(APITestCase):
    def setUp(self):
        self.vet = User.objects.create_user(
            username="drvet", password="pass12345", role=User.Role.VET,
            pvmc_verified=True, consultation_fee=Decimal("1500"),
        )
        self.patient = User.objects.create_user(username="farmer1", password="pass12345", role=User.Role.TRADER)
        self.slot = VetSlot.objects.create(vet=self.vet, date="2026-09-01", start_time="10:00", end_time="10:30")

    def test_booking_requires_login(self):
        response = self.client.post(reverse("vet:appointment-book"), {"slot": str(self.slot.id), "reason": "Lame leg"})
        self.assertEqual(response.status_code, 401)

    def test_authenticated_booking_creates_pending_appointment_and_locks_slot(self):
        self.client.force_authenticate(self.patient)
        response = self.client.post(reverse("vet:appointment-book"), {"slot": str(self.slot.id), "reason": "Lame leg"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], "PENDING")
        self.assertEqual(Decimal(response.data["consultation_fee"]), Decimal("1500"))
        self.slot.refresh_from_db()
        self.assertTrue(self.slot.is_booked)

    def test_cannot_double_book_same_slot(self):
        self.client.force_authenticate(self.patient)
        self.client.post(reverse("vet:appointment-book"), {"slot": str(self.slot.id), "reason": "Lame leg"})
        other_patient = User.objects.create_user(username="farmer2", password="pass12345", role=User.Role.TRADER)
        self.client.force_authenticate(other_patient)
        response = self.client.post(reverse("vet:appointment-book"), {"slot": str(self.slot.id), "reason": "Also lame leg"})
        self.assertEqual(response.status_code, 400)

    def test_vet_cannot_book_own_slot(self):
        self.client.force_authenticate(self.vet)
        response = self.client.post(reverse("vet:appointment-book"), {"slot": str(self.slot.id), "reason": "n/a"})
        self.assertEqual(response.status_code, 403)


class AppointmentLifecycleTests(APITestCase):
    def setUp(self):
        self.vet = User.objects.create_user(
            username="drvet", password="pass12345", role=User.Role.VET,
            pvmc_verified=True, consultation_fee=Decimal("1500"),
        )
        self.patient = User.objects.create_user(username="farmer1", password="pass12345", role=User.Role.TRADER)
        self.slot = VetSlot.objects.create(vet=self.vet, date="2026-09-01", start_time="10:00", end_time="10:30")
        self.appointment = Appointment.objects.create(
            patient=self.patient, vet=self.vet, slot=self.slot, reason="Lame leg", consultation_fee=Decimal("1500"),
        )
        self.slot.is_booked = True
        self.slot.save()

    def _action(self, user, action):
        self.client.force_authenticate(user)
        return self.client.post(reverse("vet:appointment-action", args=[self.appointment.id]), {"action": action})

    def test_only_vet_can_confirm(self):
        response = self._action(self.patient, "confirm")
        self.assertEqual(response.status_code, 403)
        response = self._action(self.vet, "confirm")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "CONFIRMED")
        self.assertTrue(response.data["video_room_id"])

    def test_video_room_blocked_until_confirmed_and_paid(self):
        self.client.force_authenticate(self.patient)
        response = self.client.get(reverse("vet:appointment-room", args=[self.appointment.id]))
        self.assertEqual(response.status_code, 400)

        self._action(self.vet, "confirm")
        self.client.force_authenticate(self.patient)
        response = self.client.get(reverse("vet:appointment-room", args=[self.appointment.id]))
        self.assertEqual(response.status_code, 400)  # confirmed but unpaid

        self.client.post(reverse("vet:appointment-pay", args=[self.appointment.id]))
        response = self.client.get(reverse("vet:appointment-room", args=[self.appointment.id]))
        self.assertEqual(response.status_code, 200)

    def test_cancel_frees_the_slot(self):
        self._action(self.patient, "cancel")
        self.slot.refresh_from_db()
        self.assertFalse(self.slot.is_booked)

    def test_prescription_requires_completed_status(self):
        self.client.force_authenticate(self.vet)
        response = self.client.post(
            reverse("vet:appointment-prescription", args=[self.appointment.id]),
            {"diagnosis": "FMD suspected", "treatment": "Rest + antiseptic spray", "recommendations": "Isolate animal"},
        )
        self.assertEqual(response.status_code, 400)

        self._action(self.vet, "confirm")
        self._action(self.vet, "complete")
        response = self.client.post(
            reverse("vet:appointment-prescription", args=[self.appointment.id]),
            {"diagnosis": "FMD suspected", "treatment": "Rest + antiseptic spray", "recommendations": "Isolate animal"},
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["pdf_file"])
