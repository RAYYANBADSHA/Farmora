import re

from django.core import mail
from django.test import TestCase
from rest_framework.test import APIClient

from users.models import User
from .models import Notification, NotificationPreference
from .services import notify


class NotificationEmailTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="ne_user", email="ne@test.pk", password="p12345678")

    def _notify(self, notification_type, message="Hello"):
        with self.captureOnCommitCallbacks(execute=True):
            notify(user=self.user, notification_type=notification_type, message=message)

    def test_opted_out_category_gets_no_email_but_still_in_app(self):
        NotificationPreference.objects.create(user=self.user, email_bidding=False)
        self._notify(Notification.Type.OUTBID)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(Notification.objects.filter(user=self.user).count(), 1)

    def test_account_emails_cannot_be_turned_off(self):
        NotificationPreference.objects.create(
            user=self.user, email_bidding=False, email_messages=False, email_listings=False, email_vet=False
        )
        self._notify(Notification.Type.ACCOUNT_SUSPENDED)
        self.assertEqual(len(mail.outbox), 1)

    def test_chat_emails_are_batched(self):
        for i in range(5):
            self._notify(Notification.Type.NEW_MESSAGE, f"message {i}")
        self.assertEqual(len(mail.outbox), 1)

    def test_one_click_unsubscribe_link(self):
        self._notify(Notification.Type.OUTBID)
        token = re.search(r"unsubscribe\?token=(\S+)", mail.outbox[0].body).group(1)

        r = APIClient().post("/api/notifications/unsubscribe/", {"token": token}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(NotificationPreference.objects.get(user=self.user).email_bidding)

        self.assertEqual(
            APIClient().post("/api/notifications/unsubscribe/", {"token": token + "x"}, format="json").status_code, 400
        )

    def test_preferences_endpoint(self):
        client = APIClient()
        client.force_authenticate(self.user)
        self.assertTrue(client.get("/api/notifications/preferences/").json()["email_messages"])
        r = client.patch("/api/notifications/preferences/", {"email_messages": False}, format="json")
        self.assertFalse(r.json()["email_messages"])
