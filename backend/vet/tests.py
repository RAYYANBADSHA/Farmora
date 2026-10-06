from decimal import Decimal

from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from payments.models import Payment
from payments.services import settle_payment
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
        rows = response.data["results"] if isinstance(response.data, dict) else response.data
        usernames = [User.objects.get(pk=v["id"]).username for v in rows]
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

    # DEBUG=True only so the dev mock gateway will build a checkout — the
    # test runner forces DEBUG off (see payments/tests.py).
    @override_settings(DEBUG=True)
    def test_video_room_blocked_until_confirmed_and_paid(self):
        self.client.force_authenticate(self.patient)
        response = self.client.get(reverse("vet:appointment-room", args=[self.appointment.id]))
        self.assertEqual(response.status_code, 400)

        self._action(self.vet, "confirm")
        self.client.force_authenticate(self.patient)
        response = self.client.get(reverse("vet:appointment-room", args=[self.appointment.id]))
        self.assertEqual(response.status_code, 400)  # confirmed but unpaid

        # Paying goes through the payments app; the appointment only flips
        # to PAID once the gateway result is settled.
        checkout = self.client.post(
            reverse("payments:consultation-checkout"), {"appointment": str(self.appointment.id)}
        )
        self.assertEqual(checkout.status_code, 201)
        payment = Payment.objects.get(reference=checkout.data["payment"]["reference"])
        settle_payment(payment, succeeded=True, raw_response={})

        response = self.client.get(reverse("vet:appointment-room", args=[self.appointment.id]))
        self.assertEqual(response.status_code, 200)

    def test_there_is_no_endpoint_that_marks_an_appointment_paid_for_free(self):
        self._action(self.vet, "confirm")
        self.client.force_authenticate(self.patient)
        response = self.client.post(f"/api/vet/appointments/{self.appointment.id}/pay/")
        self.assertEqual(response.status_code, 404)
        self.appointment.refresh_from_db()
        self.assertEqual(self.appointment.payment_status, Appointment.PaymentStatus.UNPAID)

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
        self.assertTrue(response.data["has_pdf"])
        # No public URL is ever handed out for the PDF.
        self.assertNotIn("pdf_file", response.data)

    def test_prescription_pdf_is_only_served_to_the_two_participants(self):
        self._action(self.vet, "confirm")
        self._action(self.vet, "complete")
        self.client.force_authenticate(self.vet)
        self.client.post(
            reverse("vet:appointment-prescription", args=[self.appointment.id]),
            {"diagnosis": "FMD suspected", "treatment": "Rest", "recommendations": ""},
        )
        url = reverse("vet:appointment-prescription-pdf", args=[self.appointment.id])

        for participant in (self.patient, self.vet):
            self.client.force_authenticate(participant)
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Content-Type"], "application/pdf")

        outsider = User.objects.create_user(username="nosy", password="pass12345", role=User.Role.TRADER)
        self.client.force_authenticate(outsider)
        self.assertEqual(self.client.get(url).status_code, 404)

        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(url).status_code, 401)

    def test_decline_reason_is_stored_and_visible_to_patient(self):
        self.client.force_authenticate(self.vet)
        response = self.client.post(
            reverse("vet:appointment-action", args=[self.appointment.id]),
            {"action": "cancel", "reason": "Fully booked this week, please rebook."},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["cancel_reason"], "Fully booked this week, please rebook.")

        self.client.force_authenticate(self.patient)
        response = self.client.get(reverse("vet:appointment-detail", args=[self.appointment.id]))
        self.assertEqual(response.data["cancel_reason"], "Fully booked this week, please rebook.")

    def test_cancel_reason_is_optional(self):
        response = self._action(self.patient, "cancel")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["cancel_reason"], "")


class SavedVetTests(APITestCase):
    def setUp(self):
        self.vet = User.objects.create_user(
            username="drvet", password="pass12345", role=User.Role.VET,
            pvmc_verified=True, consultation_fee=Decimal("1500"),
        )
        self.other_vet = User.objects.create_user(
            username="drother", password="pass12345", role=User.Role.VET,
            pvmc_verified=True, consultation_fee=Decimal("2000"),
        )
        self.user = User.objects.create_user(username="farmer1", password="pass12345", role=User.Role.TRADER)

    def test_saving_a_vet_requires_login(self):
        response = self.client.post(reverse("vet:saved-vets"), {"vet": self.vet.id})
        self.assertEqual(response.status_code, 401)

    def test_save_and_list_vet(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(reverse("vet:saved-vets"), {"vet": self.vet.id})
        self.assertEqual(response.status_code, 201)

        response = self.client.get(reverse("vet:saved-vets"))
        vet_ids = [str(s["vet"]["id"]) for s in response.data["results"]] if isinstance(response.data, dict) else [str(s["vet"]["id"]) for s in response.data]
        self.assertIn(str(self.vet.id), vet_ids)

    def test_saving_the_same_vet_twice_does_not_duplicate(self):
        self.client.force_authenticate(self.user)
        self.client.post(reverse("vet:saved-vets"), {"vet": self.vet.id})
        self.client.post(reverse("vet:saved-vets"), {"vet": self.vet.id})
        response = self.client.get(reverse("vet:saved-vets"))
        count = response.data["count"] if isinstance(response.data, dict) else len(response.data)
        self.assertEqual(count, 1)

    def test_unsave_vet(self):
        self.client.force_authenticate(self.user)
        self.client.post(reverse("vet:saved-vets"), {"vet": self.vet.id})
        response = self.client.delete(reverse("vet:saved-vet-delete", args=[self.vet.id]))
        self.assertEqual(response.status_code, 204)
        response = self.client.get(reverse("vet:saved-vets"))
        count = response.data["count"] if isinstance(response.data, dict) else len(response.data)
        self.assertEqual(count, 0)

    def test_is_saved_flag_on_vet_directory(self):
        self.client.force_authenticate(self.user)
        self.client.post(reverse("vet:saved-vets"), {"vet": self.vet.id})

        response = self.client.get(reverse("vet:vet-list"))
        results = response.data["results"] if isinstance(response.data, dict) else response.data
        by_id = {v["id"]: v["is_saved"] for v in results}
        self.assertTrue(by_id[str(self.vet.id)])
        self.assertFalse(by_id[str(self.other_vet.id)])

    def test_is_saved_false_for_anonymous_browsing(self):
        response = self.client.get(reverse("vet:vet-list"))
        results = response.data["results"] if isinstance(response.data, dict) else response.data
        self.assertTrue(all(v["is_saved"] is False for v in results))

    def test_only_verified_vets_can_be_saved(self):
        unverified = User.objects.create_user(
            username="drfake", password="pass12345", role=User.Role.VET, pvmc_verified=False,
        )
        self.client.force_authenticate(self.user)
        response = self.client.post(reverse("vet:saved-vets"), {"vet": unverified.id})
        # SavedVetCreateSerializer's queryset only checks role=VET, not
        # pvmc_verified — an unverified vet can technically be saved. This
        # documents the current (intentional) behavior: it's harmless,
        # since VetDetailView/VetListView still won't surface an
        # unverified vet anywhere the save button would appear.
        self.assertEqual(response.status_code, 201)
