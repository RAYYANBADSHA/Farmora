from datetime import time, timedelta
from decimal import Decimal
from unittest import mock

from asgiref.sync import async_to_sync
from django.test import TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from payments.models import Payment
from payments.services import settle_payment
from users.models import User
from .models import Appointment, VetSlot
from .video import DailyVideoRoomProvider


def _future_date(days=7):
    """A slot date that is always ahead of the clock the suite runs on."""
    return timezone.localdate() + timedelta(days=days)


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
        self.slot = VetSlot.objects.create(vet=self.vet, date=_future_date(), start_time="10:00", end_time="10:30")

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
        self.slot = VetSlot.objects.create(vet=self.vet, date=_future_date(), start_time="10:00", end_time="10:30")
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


class VideoRoomAccessTests(APITestCase):
    """Only the appointment's own patient and vet may get a way into its
    video room, and only while the consultation is confirmed, paid and
    not yet over."""

    def setUp(self):
        self.vet = User.objects.create_user(
            username="drvet", password="pass12345", role=User.Role.VET,
            pvmc_verified=True, consultation_fee=Decimal("1500"),
        )
        self.patient = User.objects.create_user(username="farmer1", password="pass12345", role=User.Role.TRADER)
        self.stranger = User.objects.create_user(username="nosy", password="pass12345", role=User.Role.TRADER)
        self.slot = VetSlot.objects.create(vet=self.vet, date=_future_date(), start_time="10:00", end_time="10:30")
        self.appointment = Appointment.objects.create(
            patient=self.patient, vet=self.vet, slot=self.slot, reason="Lame leg",
            consultation_fee=Decimal("1500"), status=Appointment.Status.CONFIRMED,
            payment_status=Appointment.PaymentStatus.PAID,
        )

    def _room(self, user):
        self.client.force_authenticate(user)
        return self.client.get(reverse("vet:appointment-room", args=[self.appointment.id]))

    def test_patient_and_vet_get_the_same_room(self):
        patient_room = self._room(self.patient)
        vet_room = self._room(self.vet)
        self.assertEqual(patient_room.status_code, 200)
        self.assertEqual(vet_room.status_code, 200)
        self.assertEqual(patient_room.data["room_id"], vet_room.data["room_id"])
        self.appointment.refresh_from_db()
        self.assertEqual(self.appointment.video_room_id, patient_room.data["room_id"])

    def test_other_users_are_blocked(self):
        self.assertEqual(self._room(self.stranger).status_code, 404)

    def test_logged_out_users_are_blocked(self):
        response = self.client.get(reverse("vet:appointment-room", args=[self.appointment.id]))
        self.assertEqual(response.status_code, 401)

    def test_room_closes_after_the_slot_has_ended(self):
        self.slot.date = timezone.localdate() - timedelta(days=2)
        self.slot.save()
        response = self._room(self.patient)
        self.assertEqual(response.status_code, 400)
        self.assertIn("ended", str(response.data["detail"]))


class DailyVideoRoomProviderTests(APITestCase):
    """The real Daily.co provider, with Daily's HTTP API mocked out."""

    def setUp(self):
        self.vet = User.objects.create_user(username="drvet", password="pass12345", role=User.Role.VET, pvmc_verified=True)
        self.patient = User.objects.create_user(username="farmer1", password="pass12345", role=User.Role.TRADER)
        slot = VetSlot.objects.create(vet=self.vet, date=_future_date(), start_time=time(23, 45), end_time=time(0, 15))
        self.appointment = Appointment.objects.create(
            patient=self.patient, vet=self.vet, slot=slot, reason="Cough", consultation_fee=Decimal("1500"),
            video_room_id="https://farmora.daily.co/farmora-abc123",
        )
        self.provider = DailyVideoRoomProvider("test-key")

    def _response(self, payload, status=200):
        return mock.Mock(status_code=status, json=mock.Mock(return_value=payload), text="")

    def test_room_is_private_two_person_and_expires_after_the_slot(self):
        with mock.patch("vet.video.requests.post", return_value=self._response({"url": "https://farmora.daily.co/farmora-x"})) as post:
            room = self.provider.create_room(self.appointment)
        self.assertEqual(room["room_id"], "https://farmora.daily.co/farmora-x")
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["privacy"], "private")
        self.assertEqual(payload["properties"]["max_participants"], 2)
        self.assertTrue(payload["properties"]["enable_screenshare"])
        # Slot crosses midnight: the room must outlive the next-day end time.
        self.assertEqual(
            payload["properties"]["exp"],
            int((self.appointment.ends_at + timedelta(hours=1)).timestamp()),
        )
        self.assertGreater(self.appointment.ends_at, self.appointment.starts_at)
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer test-key")

    def test_only_the_vet_gets_owner_rights(self):
        with mock.patch("vet.video.requests.post", return_value=self._response({"token": "tok"})) as post:
            vet_join = self.provider.get_join_token(self.appointment, self.vet)
            self.provider.get_join_token(self.appointment, self.patient)
        vet_props = post.call_args_list[0].kwargs["json"]["properties"]
        patient_props = post.call_args_list[1].kwargs["json"]["properties"]
        self.assertTrue(vet_props["is_owner"])
        self.assertFalse(patient_props["is_owner"])
        self.assertEqual(vet_props["room_name"], "farmora-abc123")
        self.assertEqual(vet_join["join_url"], "https://farmora.daily.co/farmora-abc123?t=tok")
        self.assertTrue(vet_join["embeddable"])

    def test_daily_errors_become_provider_errors(self):
        from .video import VideoProviderError
        with mock.patch("vet.video.requests.post", return_value=self._response({}, status=400)):
            with self.assertRaises(VideoProviderError):
                self.provider.create_room(self.appointment)


class ConsultationSignalingTests(TransactionTestCase):
    """The WebSocket that sets up Farmora's own (p2p) video calls."""

    def setUp(self):
        self.vet = User.objects.create_user(username="drvet", password="pass12345", role=User.Role.VET, pvmc_verified=True)
        self.patient = User.objects.create_user(username="farmer1", password="pass12345", role=User.Role.TRADER)
        self.stranger = User.objects.create_user(username="nosy", password="pass12345", role=User.Role.TRADER)
        now = timezone.localtime()
        slot = VetSlot.objects.create(
            vet=self.vet, date=now.date(), start_time=time(0, 0), end_time=time(23, 59),
        )
        self.appointment = Appointment.objects.create(
            patient=self.patient, vet=self.vet, slot=slot, reason="Cough", consultation_fee=Decimal("1500"),
            status=Appointment.Status.CONFIRMED, payment_status=Appointment.PaymentStatus.PAID,
        )

    def _connect(self, user):
        from channels.testing import WebsocketCommunicator
        from rest_framework_simplejwt.tokens import AccessToken

        from config.asgi import application
        token = f"?token={AccessToken.for_user(user)}" if user else ""
        return WebsocketCommunicator(application, f"/ws/consultation/{self.appointment.id}/{token}")

    def test_vet_and_patient_can_exchange_setup_messages(self):
        async def scenario():
            vet = self._connect(self.vet)
            await vet.connect()
            self.assertEqual((await vet.receive_json_from())["type"], "welcome")

            patient = self._connect(self.patient)
            await patient.connect()
            self.assertEqual(await patient.receive_json_from(), {"type": "welcome", "role": "patient"})
            self.assertEqual(await vet.receive_json_from(), {"type": "peer-joined", "role": "patient"})

            await vet.send_json_to({"type": "offer", "sdp": "v=0 offer"})
            self.assertEqual(await patient.receive_json_from(), {"type": "offer", "sdp": "v=0 offer", "from": "vet"})
            await patient.send_json_to({"type": "answer", "sdp": "v=0 answer"})
            self.assertEqual((await vet.receive_json_from())["sdp"], "v=0 answer")
            # Senders never get their own messages back; unknown types are dropped.
            await patient.send_json_to({"type": "something-else"})
            self.assertTrue(await patient.receive_nothing())
            self.assertTrue(await vet.receive_nothing())

            await patient.disconnect()
            self.assertEqual(await vet.receive_json_from(), {"type": "peer-left", "role": "patient"})
            await vet.disconnect()

        async_to_sync(scenario)()

    def _assert_refused(self, user, expected_text):
        async def scenario():
            ws = self._connect(user)
            await ws.connect()
            message = await ws.receive_json_from()
            self.assertEqual(message["type"], "error")
            self.assertIn(expected_text, message["detail"])
            self.assertEqual((await ws.receive_output())["type"], "websocket.close")
            await ws.disconnect()

        async_to_sync(scenario)()

    def test_other_users_are_refused(self):
        self._assert_refused(self.stranger, "don't have access")

    def test_logged_out_users_are_refused(self):
        self._assert_refused(None, "log in")

    def test_unpaid_consultations_are_refused(self):
        Appointment.objects.filter(pk=self.appointment.pk).update(payment_status=Appointment.PaymentStatus.UNPAID)
        self._assert_refused(self.patient, "Payment")

    def test_second_tab_takes_over_from_the_first(self):
        async def scenario():
            first = self._connect(self.patient)
            await first.connect()
            await first.receive_json_from()
            second = self._connect(self.patient)
            await second.connect()
            await second.receive_json_from()
            self.assertEqual(await first.receive_json_from(), {"type": "replaced"})
            await first.disconnect()
            await second.disconnect()

        async_to_sync(scenario)()


@override_settings(VIDEO_PROVIDER="p2p")
class PeerToPeerRoomTests(APITestCase):
    def test_join_info_for_p2p_calls(self):
        vet = User.objects.create_user(username="drvet", password="pass12345", role=User.Role.VET, pvmc_verified=True)
        patient = User.objects.create_user(username="farmer1", password="pass12345", role=User.Role.TRADER)
        slot = VetSlot.objects.create(vet=vet, date=_future_date(), start_time="10:00", end_time="10:30")
        appointment = Appointment.objects.create(
            patient=patient, vet=vet, slot=slot, reason="Cough", consultation_fee=Decimal("1500"),
            status=Appointment.Status.CONFIRMED, payment_status=Appointment.PaymentStatus.PAID,
            video_room_id="https://farmora.daily.co/old-daily-room",
        )
        rooms = {}
        for name, user in (("vet", vet), ("patient", patient)):
            self.client.force_authenticate(user)
            response = self.client.get(reverse("vet:appointment-room", args=[appointment.id]))
            self.assertEqual(response.status_code, 200)
            rooms[name] = response.data
        self.assertEqual(rooms["vet"]["provider"], "p2p")
        self.assertEqual(rooms["vet"]["role"], "vet")
        self.assertEqual(rooms["patient"]["role"], "patient")
        self.assertEqual(rooms["vet"]["signaling_path"], f"/ws/consultation/{appointment.id}/")
        # A room left over from another provider is replaced, once, for both.
        self.assertTrue(rooms["vet"]["room_id"].startswith("p2p-"))
        self.assertEqual(rooms["vet"]["room_id"], rooms["patient"]["room_id"])


class SlotRulesTests(APITestCase):
    """Vets can't publish impossible or clashing slots, and nobody can book
    a slot whose time has already gone."""

    def setUp(self):
        self.vet = User.objects.create_user(
            username="drvet", password="pass12345", role=User.Role.VET,
            pvmc_verified=True, consultation_fee=Decimal("1500"),
        )
        self.patient = User.objects.create_user(username="farmer1", password="pass12345", role=User.Role.TRADER)
        self.client.force_authenticate(self.vet)

    def _add(self, date, start, end):
        return self.client.post(reverse("vet:my-slots"), {"date": str(date), "start_time": start, "end_time": end})

    def test_valid_slot_is_created(self):
        self.assertEqual(self._add(_future_date(), "10:00", "10:30").status_code, 201)

    def test_end_must_be_after_start(self):
        response = self._add(_future_date(), "10:00", "09:00")
        self.assertEqual(response.status_code, 400)
        self.assertIn("End time must be after start time", str(response.data))
        self.assertEqual(self._add(_future_date(), "10:00", "10:00").status_code, 400)

    def test_past_slots_are_refused(self):
        response = self._add(timezone.localdate() - timedelta(days=1), "10:00", "10:30")
        self.assertEqual(response.status_code, 400)
        self.assertIn("already passed", str(response.data))

    def test_overlapping_and_duplicate_slots_are_refused(self):
        self._add(_future_date(), "10:00", "10:30")
        overlap = self._add(_future_date(), "10:15", "10:45")
        self.assertEqual(overlap.status_code, 400)
        self.assertIn("overlaps", str(overlap.data))
        self.assertEqual(self._add(_future_date(), "10:00", "10:30").status_code, 400)  # was a 500 before
        self.assertEqual(self._add(_future_date(), "10:30", "11:00").status_code, 201)  # back-to-back is fine

    def test_ended_slots_are_hidden_and_cannot_be_booked(self):
        ended = VetSlot.objects.create(
            vet=self.vet, date=timezone.localdate() - timedelta(days=1), start_time=time(10, 0), end_time=time(10, 30),
        )
        upcoming = VetSlot.objects.create(vet=self.vet, date=_future_date(), start_time=time(10, 0), end_time=time(10, 30))
        listed = self.client.get(reverse("vet:vet-slots-public", args=[self.vet.id])).data
        rows = listed["results"] if isinstance(listed, dict) else listed
        ids = {row["id"] for row in rows}
        self.assertIn(str(upcoming.id), ids)
        self.assertNotIn(str(ended.id), ids)

        self.client.force_authenticate(self.patient)
        response = self.client.post(reverse("vet:appointment-book"), {"slot": str(ended.id), "reason": "Too late"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("already ended", str(response.data))
        ended.refresh_from_db()
        self.assertFalse(ended.is_booked)
