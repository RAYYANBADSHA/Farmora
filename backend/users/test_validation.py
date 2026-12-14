from django.core.cache import cache
from django.test import TestCase
from rest_framework import serializers
from rest_framework.test import APIClient

from .models import User
from .testing import api_login
from .validators import clean_cnic, clean_person_name, clean_pk_phone, clean_pvmc_license


class ValidatorUnitTests(TestCase):
    def test_phone_numbers_are_normalised(self):
        for raw in ["03001234567", "0300-1234567", "0300 1234567", "+92 300 1234567", "923001234567", "00923001234567"]:
            self.assertEqual(clean_pk_phone(raw), "+923001234567", raw)
        self.assertIsNone(clean_pk_phone(""))

    def test_bad_phone_numbers_are_rejected(self):
        for raw in ["abc", "1", "0300123", "04235761234", "+14155550123", "030012345678"]:
            with self.assertRaises(serializers.ValidationError, msg=raw):
                clean_pk_phone(raw)

    def test_cnic(self):
        self.assertEqual(clean_cnic("3520212345671"), "35202-1234567-1")
        self.assertEqual(clean_cnic("35202-1234567-1"), "35202-1234567-1")
        self.assertIsNone(clean_cnic(""))
        for raw in ["12345", "35202-1234567", "abcde-1234567-1"]:
            with self.assertRaises(serializers.ValidationError, msg=raw):
                clean_cnic(raw)

    def test_person_name(self):
        self.assertEqual(clean_person_name("  Muhammad   Ali "), "Muhammad Ali")
        self.assertEqual(clean_person_name("محمد علی"), "محمد علی")
        self.assertEqual(clean_person_name("O'Neil-Khan"), "O'Neil-Khan")
        for raw in ["   ", "12345", "A", "Ali@123", "<script>"]:
            with self.assertRaises(serializers.ValidationError, msg=raw):
                clean_person_name(raw)

    def test_pvmc_license(self):
        self.assertEqual(clean_pvmc_license("pvmc-1234"), "PVMC-1234")
        for raw in ["", "ab", "NODIGITS", "12;DROP"]:
            with self.assertRaises(serializers.ValidationError, msg=raw):
                clean_pvmc_license(raw)


class RegisterValidationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def _register(self, **overrides):
        payload = {
            "email": "new@test.pk", "full_name": "Ali Khan",
            "password": "SecurePass123", "password_confirm": "SecurePass123",
        }
        payload.update(overrides)
        return self.client.post("/api/auth/register/", payload, format="json")

    def test_junk_name_is_rejected(self):
        r = self._register(full_name="12345")
        self.assertEqual(r.status_code, 400)
        self.assertIn("full_name", r.data)

    def test_name_is_tidied(self):
        r = self._register(full_name="  Ali   Khan ")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(User.objects.get(email="new@test.pk").first_name, "Ali Khan")


class ProfileValidationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(username="pv", password="p12345678", email="pv@test.pk")
        api_login(self.client, "pv", "p12345678")

    def patch(self, **data):
        return self.client.patch("/api/auth/profile/", data, format="json")

    def test_phone_is_normalised_on_save(self):
        r = self.patch(phone_number="0300-1234567")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["phone_number"], "+923001234567")

    def test_bad_phone_is_rejected(self):
        r = self.patch(phone_number="abc")
        self.assertEqual(r.status_code, 400)
        self.assertIn("phone_number", r.data)

    def test_two_users_can_both_clear_their_phone(self):
        other = User.objects.create_user(username="pv2", password="p12345678")
        other.phone_number = None
        other.save()
        self.assertEqual(self.patch(phone_number="").status_code, 200)
        self.user.refresh_from_db()
        self.assertIsNone(self.user.phone_number)

    def test_phone_taken_in_another_spelling_is_rejected(self):
        User.objects.create_user(username="pv3", password="p12345678", phone_number="+923001234567")
        r = self.patch(phone_number="03001234567")
        self.assertEqual(r.status_code, 400)
        self.assertIn("phone_number", r.data)

    def test_bad_cnic_is_rejected(self):
        r = self.patch(cnic_number="12345")
        self.assertEqual(r.status_code, 400)
        self.assertIn("cnic_number", r.data)

    def test_cnic_without_dashes_is_formatted(self):
        r = self.patch(cnic_number="3520212345671")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["cnic_number"], "35202-1234567-1")

    def test_junk_display_name_is_rejected(self):
        r = self.patch(display_name="!!!")
        self.assertEqual(r.status_code, 400)
        self.assertIn("display_name", r.data)


class PendingRegistrationTests(TestCase):
    """An account isn't really registered until its signup code is confirmed."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def _register(self, name="Ali Khan", password="SecurePass123"):
        return self.client.post("/api/auth/register/", {
            "email": "pending@test.pk", "full_name": name, "password": password, "password_confirm": password,
        }, format="json")

    def test_unconfirmed_signup_does_not_hold_the_email(self):
        self.assertEqual(self._register().status_code, 201)
        r = self._register(name="Ali Raza", password="OtherPass456")
        self.assertEqual(r.status_code, 201, r.data)
        users = User.objects.filter(email__iexact="pending@test.pk")
        self.assertEqual(users.count(), 1)
        self.assertEqual(users[0].first_name, "Ali Raza")
        self.assertTrue(users[0].check_password("OtherPass456"))

    def test_confirmed_account_still_holds_the_email(self):
        self._register()
        User.objects.filter(email="pending@test.pk").update(email_verified=True)
        r = self._register()
        self.assertEqual(r.status_code, 400)
        self.assertIn("email", r.data)

    def test_unconfirmed_signup_cannot_log_in(self):
        self._register()
        r = self.client.post("/api/auth/login/", {"username": "pending@test.pk", "password": "SecurePass123"}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.data["code"], "account_unverified")

    def test_admin_user_list_hides_unconfirmed_signups(self):
        self._register()
        User.objects.create_user(username="real", password="p12345678", email="real@test.pk", email_verified=True)
        admin = User.objects.create_user(username="boss", password="p12345678", is_staff=True)
        self.client.force_authenticate(admin)
        r = self.client.get("/api/auth/admin/users/")
        emails = [u["email"] for u in (r.data.get("results", r.data))]
        self.assertIn("real@test.pk", emails)
        self.assertNotIn("pending@test.pk", emails)

    def test_cleanup_deletes_only_old_unconfirmed_signups(self):
        from datetime import timedelta
        from django.core.management import call_command
        from django.utils import timezone

        old = timezone.now() - timedelta(hours=25)
        stale = User.objects.create_user(username="stale", password="p12345678", email="stale@test.pk")
        fresh = User.objects.create_user(username="fresh", password="p12345678", email="fresh@test.pk")
        real = User.objects.create_user(username="real2", password="p12345678", email="r@test.pk", email_verified=True)
        staff = User.objects.create_user(username="staff2", password="p12345678", is_staff=True)
        User.objects.filter(pk__in=[stale.pk, real.pk, staff.pk]).update(date_joined=old)

        call_command("delete_unverified_accounts", verbosity=0)

        remaining = set(User.objects.values_list("username", flat=True))
        self.assertNotIn("stale", remaining)
        self.assertTrue({"fresh", "real2", "staff2"} <= remaining)
