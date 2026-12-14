import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.cache import cache
from django.test import TestCase
from PIL import Image
from rest_framework.test import APIClient

from .models import User
from users.testing import api_login


def make_image(name="t.jpg"):
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), "green").save(buf, format="JPEG")
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type="image/jpeg")


class RegistrationTests(TestCase):
    """Covers the IntegrityError bug: two users both leaving phone/CNIC
    blank must not collide on Postgres's unique constraint (which treats
    '' as a real, comparable value unlike NULL)."""

    def setUp(self):
        cache.clear()  # reset throttle counters between tests — otherwise the login rate limit (correctly working) blocks tests after ~10 logins in one run
        self.client = APIClient()

    def test_two_traders_with_blank_phone_and_cnic_both_register(self):
        payload = lambda username, email: {
            "username": username, "email": email, "full_name": {"1": "Buyer One", "2": "Buyer Two"}[username[-1]], "password": "SecurePass123",
            "password_confirm": "SecurePass123", "role": "TRADER",
            "phone_number": "", "location": "Lahore", "cnic_number": "", "pvmc_license_number": "",
        }
        r1 = self.client.post("/api/auth/register/", payload("buyer1", "b1@test.com"), format="json")
        r2 = self.client.post("/api/auth/register/", payload("buyer2", "b2@test.com"), format="json")
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 201)
        self.assertIsNone(User.objects.get(email="b1@test.com").cnic_number)
        self.assertIsNone(User.objects.get(email="b2@test.com").cnic_number)

    def test_trader_registration_does_not_require_cnic_number(self):
        # CNIC is opt-in from the profile page now, not a signup gate — a
        # trader can register, browse, list, and bid with no CNIC at all,
        # and add it later whenever they want the "Verified" badge.
        r = self.client.post("/api/auth/register/", {
            "username": "trader_no_cnic", "email": "s@test.com", "full_name": "Trader", "password": "SecurePass123",
            "password_confirm": "SecurePass123", "role": "TRADER", "location": "Lahore",
        }, format="json")
        self.assertEqual(r.status_code, 201)

    def test_vet_registration_requires_pvmc_license_number(self):
        r = self.client.post("/api/auth/register/", {
            "username": "vet_no_pvmc", "email": "v@test.com", "password": "SecurePass123",
            "password_confirm": "SecurePass123", "role": "VET", "location": "Lahore",
        }, format="json")
        self.assertEqual(r.status_code, 400)

    def test_mismatched_passwords_rejected(self):
        r = self.client.post("/api/auth/register/", {
            "username": "mismatch", "email": "m@test.com", "password": "SecurePass123",
            "password_confirm": "DifferentPass456", "role": "TRADER",
        }, format="json")
        self.assertEqual(r.status_code, 400)


class SuspensionAndBanEnforcementTests(TestCase):
    """The most security-sensitive behavior in the app: a suspension/ban
    must take effect immediately on already-issued tokens, not just on
    the next login."""

    def setUp(self):
        cache.clear()  # reset throttle counters between tests — otherwise the login rate limit (correctly working) blocks tests after ~10 logins in one run
        self.client = APIClient()
        self.target = User.objects.create_user(username="target", password="p12345678", role=User.Role.TRADER)
        self.admin = User.objects.create_superuser(username="admin1", password="p12345678", email="a@a.com")

    def _login(self, username, password="p12345678"):
        return api_login(self.client, username, password)

    def test_suspension_invalidates_existing_token_immediately(self):
        token = self._login("target")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(self.client.get("/api/auth/profile/").status_code, 200)

        admin_token = self._login("admin1")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")
        r = self.client.post(f"/api/auth/admin/users/{self.target.id}/moderate/", {"action": "suspend"}, format="json")
        self.assertEqual(r.status_code, 200)

        # Same pre-existing token — not a fresh one — must now be rejected.
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(self.client.get("/api/auth/profile/").status_code, 401)

    def test_suspended_user_cannot_log_in(self):
        self.target.is_suspended = True
        self.target.save()
        r = self.client.post("/api/auth/login/", {"username": "target", "password": "p12345678"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_banned_user_cannot_log_in(self):
        self.target.is_active = False
        self.target.save()
        r = self.client.post("/api/auth/login/", {"username": "target", "password": "p12345678"}, format="json")
        self.assertEqual(r.status_code, 401)

    def test_non_admin_cannot_moderate_users(self):
        buyer_token = self._login("target")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {buyer_token}")
        r = self.client.post(f"/api/auth/admin/users/{self.admin.id}/moderate/", {"action": "suspend"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_staff_accounts_excluded_from_moderation_list(self):
        admin_token = self._login("admin1")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")
        r = self.client.get("/api/auth/admin/users/", {"search": "admin1"})
        data = r.json()
        results = data["results"] if isinstance(data, dict) and "results" in data else data
        usernames = [u["username"] for u in results]
        self.assertNotIn("admin1", usernames)


class VerificationWorkflowTests(TestCase):
    def setUp(self):
        cache.clear()  # reset throttle counters between tests — otherwise the login rate limit (correctly working) blocks tests after ~10 logins in one run
        self.client = APIClient()
        self.seller = User.objects.create_user(
            username="verseller", password="p12345678", role=User.Role.TRADER, cnic_number="1-1-1"
        )
        self.admin = User.objects.create_superuser(username="veradmin", password="p12345678", email="a@a.com")

    def _auth_as(self, username, password="p12345678"):
        api_login(self.client, username, password)

    def test_upload_document_then_admin_approves(self):
        self._auth_as("verseller")
        upload = self.client.patch("/api/auth/profile/", {"cnic_document": make_image()}, format="multipart")
        self.assertEqual(upload.status_code, 200)
        self.assertTrue(upload.json()["has_cnic_document"])
        self.assertFalse(upload.json()["cnic_verified"])

        self._auth_as("veradmin")
        queue = self.client.get("/api/auth/admin/verification-requests/")
        usernames = [u["username"] for u in (queue.json().get("results") or queue.json())]
        self.assertIn("verseller", usernames)

        approve = self.client.post(
            f"/api/auth/admin/verify/{self.seller.id}/", {"field": "cnic", "action": "approve"}, format="json"
        )
        self.assertEqual(approve.status_code, 200)
        self.assertTrue(approve.json()["cnic_verified"])

    def test_reupload_resets_verification(self):
        self.seller.cnic_verified = True
        self.seller.save()
        self._auth_as("verseller")
        r = self.client.patch("/api/auth/profile/", {"cnic_document": make_image()}, format="multipart")
        self.assertFalse(r.json()["cnic_verified"])

    def test_editing_cnic_number_resets_verification(self):
        # CNIC is editable from the profile now (no longer fixed at
        # registration), but changing it must reset cnic_verified — an
        # admin approved the OLD number, not this one.
        self.seller.cnic_verified = True
        self.seller.save()
        self._auth_as("verseller")
        r = self.client.patch("/api/auth/profile/", {"cnic_number": "99999-9999999-9"}, format="json")
        self.assertEqual(r.json()["cnic_number"], "99999-9999999-9")
        self.assertFalse(r.json()["cnic_verified"])


class RegistrationOtpSecurityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username="otpuser", email="otp@test.pk", password="SecurePass123")

    def _send(self):
        from unittest import mock
        from . import registration_otp

        with mock.patch.object(registration_otp, "_generate_code", return_value="123456"):
            registration_otp.send_registration_otp(self.user)
        self.user.refresh_from_db()

    def test_code_is_stored_hashed_not_in_plain_text(self):
        self._send()
        self.assertNotEqual(self.user.registration_otp_code, "123456")
        self.assertNotIn("123456", self.user.registration_otp_code)

    def test_correct_code_verifies(self):
        from .registration_otp import verify_registration_otp

        self._send()
        self.assertTrue(verify_registration_otp(self.user, "123456"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.email_verified)

    def test_code_is_burned_after_max_wrong_attempts(self):
        from .registration_otp import MAX_OTP_ATTEMPTS, verify_registration_otp

        self._send()
        for _ in range(MAX_OTP_ATTEMPTS):
            self.assertFalse(verify_registration_otp(self.user, "000000"))
        # Even the right code no longer works — a new one must be requested.
        self.assertFalse(verify_registration_otp(self.user, "123456"))
        self.user.refresh_from_db()
        self.assertFalse(self.user.email_verified)

    def test_resending_resets_the_attempt_counter(self):
        from .registration_otp import MAX_OTP_ATTEMPTS, verify_registration_otp

        self._send()
        for _ in range(MAX_OTP_ATTEMPTS):
            verify_registration_otp(self.user, "000000")
        self._send()
        self.assertTrue(verify_registration_otp(self.user, "123456"))


class DuplicateEmailTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        User.objects.create_user(username="first", email="taken@test.pk", password="SecurePass123", email_verified=True)

    def test_registration_with_existing_email_is_rejected_case_insensitively(self):
        r = self.client.post("/api/auth/register/", {
            "email": "TAKEN@test.pk", "full_name": "Second Person",
            "password": "SecurePass123!x", "password_confirm": "SecurePass123!x",
        }, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("email", r.json())
        self.assertEqual(User.objects.filter(email__iexact="taken@test.pk").count(), 1)

    def test_email_cannot_be_changed_from_profile(self):
        user = User.objects.get(username="first")
        self.client.force_authenticate(user)
        self.client.patch("/api/auth/profile/", {"email": "someone-else@test.pk"}, format="json")
        user.refresh_from_db()
        self.assertEqual(user.email, "taken@test.pk")


class GoogleLoginTakeoverTests(TestCase):
    """Pre-account-takeover: an attacker registers victim@... with their own
    password but never verifies it. When the real owner later signs in with
    Google, the attacker's password must stop working."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def _google_login(self, email):
        from unittest import mock

        from django.test import override_settings

        google_payload = {"aud": "test-client-id", "email": email, "email_verified": "true"}
        response = mock.Mock(status_code=200)
        response.json.return_value = google_payload
        with override_settings(GOOGLE_CLIENT_ID="test-client-id"), \
                mock.patch("users.views.requests.get", return_value=response):
            return self.client.post("/api/auth/social/google/", {"credential": "x"}, format="json")

    def test_unverified_squatter_password_is_discarded(self):
        squatter = User.objects.create_user(
            username="victim", email="victim@test.pk", password="attacker-knows-this"
        )
        self.assertFalse(squatter.email_verified)

        r = self._google_login("victim@test.pk")
        self.assertEqual(r.status_code, 200)

        squatter.refresh_from_db()
        self.assertTrue(squatter.email_verified)
        self.assertFalse(squatter.has_usable_password())
        self.assertFalse(squatter.check_password("attacker-knows-this"))

    def test_verified_account_keeps_its_password(self):
        owner = User.objects.create_user(
            username="owner", email="owner@test.pk", password="owners-own-password", email_verified=True
        )
        self.assertEqual(self._google_login("owner@test.pk").status_code, 200)
        owner.refresh_from_db()
        self.assertTrue(owner.check_password("owners-own-password"))

    def test_banned_account_cannot_sign_in_with_google(self):
        User.objects.create_user(
            username="banned", email="banned@test.pk", password="x-Secure-123", email_verified=True, is_active=False
        )
        self.assertEqual(self._google_login("banned@test.pk").status_code, 403)
