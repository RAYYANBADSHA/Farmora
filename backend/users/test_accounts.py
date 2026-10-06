"""Account lifecycle: password reset/change, logout, deletion, staff second
factor, vet applications and public names."""

import re

from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from .models import User
from .testing import api_login


def make_user(username, **kwargs):
    defaults = dict(email=f"{username}@test.pk", password="p12345678", email_verified=True)
    defaults.update(kwargs)
    return User.objects.create_user(username=username, **defaults)


class PasswordResetTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = make_user("forgetful")

    def _reset_link(self):
        self.client.post("/api/auth/password/forgot/", {"email": "FORGETFUL@test.pk"}, format="json")
        body = mail.outbox[-1].body
        return re.search(r"uid=([^&\s]+)&token=([^\s]+)", body).groups()

    def test_unknown_email_gets_the_same_answer_and_no_mail(self):
        r = self.client.post("/api/auth/password/forgot/", {"email": "nobody@test.pk"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

    def test_reset_sets_new_password_and_ends_old_sessions(self):
        old_access = api_login(self.client, "forgetful")
        uid, token = self._reset_link()

        self.client.credentials()
        r = self.client.post("/api/auth/password/reset/", {
            "uid": uid, "token": token, "password": "Brand-new-pass-91", "password_confirm": "Brand-new-pass-91",
        }, format="json")
        self.assertEqual(r.status_code, 200)

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Brand-new-pass-91"))
        # The access token issued before the reset no longer works.
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {old_access}")
        self.assertEqual(self.client.get("/api/auth/profile/").status_code, 401)

    def test_reset_link_works_only_once(self):
        uid, token = self._reset_link()
        payload = {"uid": uid, "token": token, "password": "Brand-new-pass-91", "password_confirm": "Brand-new-pass-91"}
        self.assertEqual(self.client.post("/api/auth/password/reset/", payload, format="json").status_code, 200)
        payload.update(password="Another-pass-77", password_confirm="Another-pass-77")
        self.assertEqual(self.client.post("/api/auth/password/reset/", payload, format="json").status_code, 400)


class PasswordChangeAndLogoutTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = make_user("changer")

    def test_change_requires_current_password(self):
        api_login(self.client, "changer")
        r = self.client.post("/api/auth/password/change/", {
            "current_password": "wrong", "new_password": "Brand-new-pass-91", "new_password_confirm": "Brand-new-pass-91",
        }, format="json")
        self.assertEqual(r.status_code, 400)

    def test_change_returns_fresh_tokens_and_kills_other_sessions(self):
        other_device = APIClient()
        other_access = api_login(other_device, "changer")
        api_login(self.client, "changer")

        r = self.client.post("/api/auth/password/change/", {
            "current_password": "p12345678", "new_password": "Brand-new-pass-91", "new_password_confirm": "Brand-new-pass-91",
        }, format="json")
        self.assertEqual(r.status_code, 200)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['access']}")
        self.assertEqual(self.client.get("/api/auth/profile/").status_code, 200)
        other_device.credentials(HTTP_AUTHORIZATION=f"Bearer {other_access}")
        self.assertEqual(other_device.get("/api/auth/profile/").status_code, 401)

    def test_google_account_can_set_a_first_password(self):
        self.user.set_unusable_password()
        self.user.save()
        self.client.force_authenticate(self.user)
        r = self.client.post("/api/auth/password/change/", {
            "new_password": "Brand-new-pass-91", "new_password_confirm": "Brand-new-pass-91",
        }, format="json")
        self.assertEqual(r.status_code, 200)

    def test_logout_blacklists_the_refresh_token(self):
        login = self.client.post("/api/auth/login/", {"username": "changer", "password": "p12345678"}, format="json").json()
        self.assertEqual(self.client.post("/api/auth/logout/", {"refresh": login["refresh"]}, format="json").status_code, 204)
        r = self.client.post("/api/auth/login/refresh/", {"refresh": login["refresh"]}, format="json")
        self.assertEqual(r.status_code, 401)


class StaffTwoFactorTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        User.objects.create_superuser(username="boss", password="p12345678", email="boss@test.pk")

    def test_password_alone_returns_a_challenge_not_tokens(self):
        r = self.client.post("/api/auth/login/", {"username": "boss", "password": "p12345678"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["two_factor_required"])
        self.assertNotIn("access", r.json())

    def test_wrong_code_is_refused_and_right_code_logs_in(self):
        challenge = self.client.post(
            "/api/auth/login/", {"username": "boss", "password": "p12345678"}, format="json"
        ).json()["challenge"]
        code = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
        wrong = "000000" if code != "000000" else "111111"

        r = self.client.post("/api/auth/login/verify/", {"challenge": challenge, "code": wrong}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/auth/login/verify/", {"challenge": challenge, "code": code}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.json())

    def test_tampered_challenge_is_refused(self):
        r = self.client.post("/api/auth/login/verify/", {"challenge": "forged", "code": "123456"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_normal_users_skip_the_second_factor(self):
        make_user("regular")
        r = self.client.post("/api/auth/login/", {"username": "regular", "password": "p12345678"}, format="json")
        self.assertIn("access", r.json())


class AccountDeletionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = make_user("leaver", first_name="Ali", phone_number="+923001234567", cnic_number="35202-1234567-1")

    def test_deletion_scrubs_personal_data_and_blocks_login(self):
        from decimal import Decimal

        from listings.models import Listing

        listing = Listing.objects.create(
            seller=self.user, title="Goat", animal_type="GOAT", age_months=12, weight_kg=Decimal("30"),
            purpose="MEAT", starting_price=Decimal("40000"), location="Lahore", status=Listing.Status.ACTIVE,
        )
        api_login(self.client, "leaver")
        r = self.client.post("/api/auth/account/delete/", {"password": "p12345678"}, format="json")
        self.assertEqual(r.status_code, 204)

        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)
        self.assertEqual(self.user.email, "")
        self.assertIsNone(self.user.phone_number)
        self.assertIsNone(self.user.cnic_number)
        self.assertEqual(self.user.public_name, "Deleted user")
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.Status.CLOSED)

        r = self.client.post("/api/auth/login/", {"username": "leaver@test.pk", "password": "p12345678"}, format="json")
        self.assertNotEqual(r.status_code, 200)

    def test_wrong_password_does_not_delete(self):
        self.client.force_authenticate(self.user)
        r = self.client.post("/api/auth/account/delete/", {"password": "nope"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

    def test_leading_bidder_on_live_auction_cannot_delete(self):
        from datetime import timedelta
        from decimal import Decimal

        from django.utils import timezone

        from bidding.models import Bid
        from listings.models import Listing

        seller = make_user("auctioneer")
        auction = Listing.objects.create(
            seller=seller, title="Bull", animal_type="COW", age_months=30, weight_kg=Decimal("400"),
            purpose="MEAT", starting_price=Decimal("200000"), location="Okara", status=Listing.Status.ACTIVE,
            listing_mode=Listing.ListingMode.AUCTION, auction_deadline=timezone.now() + timedelta(days=1),
        )
        Bid.objects.create(listing=auction, bidder=self.user, amount=Decimal("200000"))

        self.client.force_authenticate(self.user)
        r = self.client.post("/api/auth/account/delete/", {"password": "p12345678"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("highest bidder", str(r.json()))


class VetApplicationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = make_user("wouldbevet")

    def test_trader_becomes_unverified_vet_and_joins_the_queue(self):
        self.client.force_authenticate(self.user)
        r = self.client.post("/api/auth/vet-application/", {
            "pvmc_license_number": "PVMC-1234",
            "specialization": "Large animals",
            "consultation_fee": "1500",
            "pvmc_document": SimpleUploadedFile("licence.pdf", b"%PDF-1.4 test", content_type="application/pdf"),
        }, format="multipart")
        self.assertEqual(r.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, User.Role.VET)
        self.assertFalse(self.user.pvmc_verified)
        # Not listed publicly until an admin verifies the licence.
        self.assertEqual(self.client.get(f"/api/vet/vets/{self.user.id}/").status_code, 404)


class PublicNameTests(TestCase):
    def test_public_profile_never_exposes_the_email_derived_username(self):
        user = make_user("rayyan.private", first_name="Rayyan", last_name="B")
        r = APIClient().get(f"/api/auth/{user.id}/public-profile/")
        self.assertEqual(r.json()["public_name"], "Rayyan B")
        self.assertNotIn("rayyan.private", str(r.json()))

    def test_masked_name(self):
        self.assertEqual(User(first_name="Rayyan", last_name="Badshah").masked_name, "R***h")
        self.assertEqual(User(display_name="Al").masked_name, "A***")


class LoginResolutionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def test_duplicate_email_logs_into_the_account_whose_password_matches(self):
        # Two accounts sharing an email (possible for accounts created before
        # emails were made unique): the unverified duplicate came first.
        make_user("dup_unverified", email="same@test.pk", password="other-pass-123", email_verified=False)
        make_user("dup_owner", email="same@test.pk", password="owners-pass-123")
        r = self.client.post("/api/auth/login/", {"username": "same@test.pk", "password": "owners-pass-123"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.json())

    def test_unverified_account_gets_a_fresh_code_instead_of_a_dead_end(self):
        user = make_user("late_verifier", email="late@test.pk", email_verified=False)
        r = self.client.post("/api/auth/login/", {"username": "late@test.pk", "password": "p12345678"}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["code"], "account_unverified")
        self.assertEqual(r.json()["username"], "late_verifier")

        code = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
        r = self.client.post("/api/auth/register/verify/", {"username": "late_verifier", "code": code}, format="json")
        self.assertEqual(r.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.email_verified)

    def test_wrong_password_on_unverified_account_reveals_nothing(self):
        make_user("quiet", email="quiet@test.pk", email_verified=False)
        r = self.client.post("/api/auth/login/", {"username": "quiet@test.pk", "password": "wrong"}, format="json")
        self.assertEqual(r.status_code, 401)
        self.assertNotIn("username", r.json())
        self.assertEqual(len(mail.outbox), 0)

    def test_username_still_works(self):
        make_user("by_username")
        r = self.client.post("/api/auth/login/", {"username": "by_username", "password": "p12345678"}, format="json")
        self.assertEqual(r.status_code, 200)
