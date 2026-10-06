"""Refunds on cancellation, vet payouts, Jitsi rooms and reminders."""

from datetime import timedelta
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from notifications.models import Notification
from payments.models import Payment
from payments.services import settle_payment, start_consultation_payment
from users.models import User
from .models import Appointment, VetSlot


def make_user(username, **kwargs):
    return User.objects.create_user(username=username, email=f"{username}@test.pk", password="p12345678", **kwargs)


class PaidAppointmentMixin:
    def make_paid_appointment(self, starts_in):
        start = timezone.localtime(timezone.now() + starts_in)
        slot = VetSlot.objects.create(
            vet=self.vet, date=start.date(), start_time=start.time().replace(microsecond=0),
            end_time=(start + timedelta(minutes=30)).time().replace(microsecond=0), is_booked=True,
        )
        appointment = Appointment.objects.create(
            patient=self.patient, vet=self.vet, slot=slot, reason="Fever", consultation_fee=Decimal("2000"),
            status=Appointment.Status.CONFIRMED,
        )
        payment = start_consultation_payment(
            user=self.patient, appointment=appointment, provider_name="MOCK", commission_rate=Decimal("0.15")
        )
        settle_payment(payment, succeeded=True, raw_response={})
        appointment.refresh_from_db()
        return appointment, payment

    def setUp(self):
        self.vet = make_user("pv_vet", role=User.Role.VET, pvmc_verified=True, consultation_fee=Decimal("2000"))
        self.patient = make_user("pv_patient")
        self.admin = User.objects.create_superuser(username="pv_admin", password="p12345678", email="a@test.pk")

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def cancel(self, user, appointment):
        return self.client_for(user).post(f"/api/vet/appointments/{appointment.id}/action/", {"action": "cancel"}, format="json")


class RefundTests(PaidAppointmentMixin, TestCase):
    def test_vet_cancelling_always_refunds(self):
        appointment, payment = self.make_paid_appointment(timedelta(minutes=30))
        self.assertEqual(self.cancel(self.vet, appointment).status_code, 200)
        payment.refresh_from_db()
        appointment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.REFUND_PENDING)
        self.assertEqual(appointment.payment_status, Appointment.PaymentStatus.REFUND_PENDING)

    def test_patient_cancelling_in_time_is_refunded(self):
        appointment, payment = self.make_paid_appointment(timedelta(days=1))
        self.cancel(self.patient, appointment)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.REFUND_PENDING)

    def test_patient_cancelling_last_minute_is_not_refunded(self):
        appointment, payment = self.make_paid_appointment(timedelta(minutes=30))
        self.cancel(self.patient, appointment)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.SUCCEEDED)

    def test_admin_marks_refund_done_and_vet_earns_nothing_for_it(self):
        appointment, payment = self.make_paid_appointment(timedelta(days=1))
        self.cancel(self.vet, appointment)
        r = self.client_for(self.admin).post(
            f"/api/payments/admin/payments/{payment.id}/refunded/", {"reference": "JC-REF-123"}, format="json"
        )
        self.assertEqual(r.status_code, 200)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.REFUNDED)
        earnings = self.client_for(self.vet).get("/api/payments/vet/earnings/").json()
        self.assertEqual(Decimal(earnings["balance_owed"]), Decimal("0"))


class PayoutTests(PaidAppointmentMixin, TestCase):
    def test_payout_reduces_balance_and_cannot_exceed_it(self):
        self.make_paid_appointment(timedelta(days=1))  # vet earns 2000 - 15% = 1700
        admin = self.client_for(self.admin)

        r = admin.post("/api/payments/admin/payouts/", {"vet": str(self.vet.id), "amount": "2000", "reference": "X"}, format="json")
        self.assertEqual(r.status_code, 400)

        r = admin.post("/api/payments/admin/payouts/", {"vet": str(self.vet.id), "amount": "1700", "reference": "IBFT-9"}, format="json")
        self.assertEqual(r.status_code, 201)
        earnings = self.client_for(self.vet).get("/api/payments/vet/earnings/").json()
        self.assertEqual(Decimal(earnings["paid_out"]), Decimal("1700"))
        self.assertEqual(Decimal(earnings["balance_owed"]), Decimal("0"))

    def test_non_admin_cannot_record_payouts(self):
        r = self.client_for(self.vet).post("/api/payments/admin/payouts/", {"vet": str(self.vet.id), "amount": "1", "reference": "x"}, format="json")
        self.assertEqual(r.status_code, 403)


@override_settings(VIDEO_PROVIDER="jitsi", JITSI_DOMAIN="meet.jit.si")
class JitsiRoomTests(PaidAppointmentMixin, TestCase):
    def test_paid_participants_get_an_unguessable_jitsi_room(self):
        appointment, _ = self.make_paid_appointment(timedelta(days=1))
        data = self.client_for(self.patient).get(f"/api/vet/appointments/{appointment.id}/room/").json()
        self.assertTrue(data["join_url"].startswith("https://meet.jit.si/Farmora-"))
        self.assertNotIn(str(appointment.id), data["join_url"])
        self.assertFalse(data["embeddable"])

        # Both sides get the same room.
        vet_data = self.client_for(self.vet).get(f"/api/vet/appointments/{appointment.id}/room/").json()
        self.assertEqual(vet_data["join_url"], data["join_url"])


class ReminderTests(PaidAppointmentMixin, TestCase):
    def test_reminder_sent_once_to_both_sides(self):
        self.make_paid_appointment(timedelta(hours=1))
        self.make_paid_appointment(timedelta(days=2))  # too far ahead
        call_command("send_appointment_reminders", verbosity=0)
        call_command("send_appointment_reminders", verbosity=0)

        reminders = Notification.objects.filter(message__startswith="Reminder:")
        self.assertEqual(reminders.filter(user=self.patient).count(), 1)
        self.assertEqual(reminders.filter(user=self.vet).count(), 1)


class FakeDailyResponse:
    def __init__(self, payload, status=200):
        self.payload, self.status_code, self.text = payload, status, ""

    def json(self):
        return self.payload


@override_settings(VIDEO_PROVIDER="daily", DAILY_API_KEY="test-daily-key")
class DailyRoomTests(PaidAppointmentMixin, TestCase):
    def fake_post(self, url, json=None, headers=None, timeout=None):
        self.calls.append((url, json, headers))
        if url.endswith("/rooms"):
            return FakeDailyResponse({"url": f"https://farmora.daily.co/{json['name']}", "name": json["name"]})
        return FakeDailyResponse({"token": f"tok-{json['properties']['user_id'][:8]}"})

    def setUp(self):
        super().setUp()
        self.calls = []

    def test_private_room_and_per_person_tokens(self):
        from unittest import mock

        appointment, _ = self.make_paid_appointment(timedelta(minutes=10))
        with mock.patch("vet.video.requests.post", side_effect=self.fake_post):
            patient = self.client_for(self.patient).get(f"/api/vet/appointments/{appointment.id}/room/").json()
            vet = self.client_for(self.vet).get(f"/api/vet/appointments/{appointment.id}/room/").json()

        room_call = next(c for c in self.calls if c[0].endswith("/rooms"))
        self.assertEqual(room_call[1]["privacy"], "private")
        self.assertEqual(room_call[2]["Authorization"], "Bearer test-daily-key")
        self.assertTrue(patient["embeddable"])
        self.assertTrue(patient["join_url"].startswith("https://farmora.daily.co/farmora-"))
        self.assertNotEqual(patient["join_url"], vet["join_url"])  # each person gets their own token

        token_calls = [c[1]["properties"] for c in self.calls if c[0].endswith("/meeting-tokens")]
        owners = {props["user_id"]: props["is_owner"] for props in token_calls}
        self.assertTrue(owners[str(self.vet.id)])
        self.assertFalse(owners[str(self.patient.id)])

    def test_daily_outage_gives_a_clear_error_not_a_crash(self):
        from unittest import mock

        import requests

        appointment, _ = self.make_paid_appointment(timedelta(minutes=10))
        with mock.patch("vet.video.requests.post", side_effect=requests.ConnectionError("down")):
            r = self.client_for(self.patient).get(f"/api/vet/appointments/{appointment.id}/room/")
        self.assertEqual(r.status_code, 503)

    def test_confirming_still_works_when_daily_is_down(self):
        from unittest import mock

        import requests

        start = timezone.localtime(timezone.now() + timedelta(days=1))
        slot = VetSlot.objects.create(vet=self.vet, date=start.date(), start_time="10:00", end_time="10:30", is_booked=True)
        appointment = Appointment.objects.create(
            patient=self.patient, vet=self.vet, slot=slot, reason="Cough", consultation_fee=Decimal("2000"),
        )
        with mock.patch("vet.video.requests.post", side_effect=requests.ConnectionError("down")):
            r = self.client_for(self.vet).post(f"/api/vet/appointments/{appointment.id}/action/", {"action": "confirm"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "CONFIRMED")

    @override_settings(DAILY_API_KEY="")
    def test_without_a_key_it_falls_back_to_jitsi(self):
        from .video import JitsiVideoRoomProvider, get_video_provider

        self.assertIsInstance(get_video_provider(), JitsiVideoRoomProvider)
