from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from users.models import User
from .models import Notification


class NotificationTests(TestCase):
    def setUp(self):
        cache.clear()  # reset throttle counters between tests — otherwise the login rate limit (correctly working) blocks tests after ~10 logins in one run
        self.client = APIClient()
        self.user = User.objects.create_user(username="nuser", password="p12345678", role=User.Role.TRADER)
        r = self.client.post("/api/auth/login/", {"username": "nuser", "password": "p12345678"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['access']}")

    def test_mark_all_read(self):
        for i in range(5):
            Notification.objects.create(user=self.user, notification_type="NEW_MESSAGE", message=f"msg {i}")
        self.assertEqual(Notification.objects.filter(user=self.user, is_read=False).count(), 5)

        r = self.client.post("/api/notifications/mark-all-read/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["marked_read"], 5)
        self.assertEqual(Notification.objects.filter(user=self.user, is_read=False).count(), 0)

    def test_cannot_see_other_users_notifications(self):
        other = User.objects.create_user(username="nother", password="p12345678", role=User.Role.TRADER)
        Notification.objects.create(user=other, notification_type="NEW_MESSAGE", message="not yours")

        r = self.client.get("/api/notifications/")
        data = r.json().get("results", r.json())
        self.assertEqual(len(data), 0)
