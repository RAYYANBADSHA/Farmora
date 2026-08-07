from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from listings.models import Listing
from users.models import User
from .models import Conversation, Message


class MessagingTests(TestCase):
    def setUp(self):
        cache.clear()  # reset throttle counters between tests — otherwise the login rate limit (correctly working) blocks tests after ~10 logins in one run
        self.client = APIClient()
        self.seller = User.objects.create_user(username="mseller", password="p12345678", role=User.Role.TRADER, cnic_number="1")
        self.buyer = User.objects.create_user(username="mbuyer", password="p12345678", role=User.Role.TRADER)
        self.stranger = User.objects.create_user(username="mstranger", password="p12345678", role=User.Role.TRADER)
        self.listing = Listing.objects.create(
            seller=self.seller, title="Chat Cow", animal_type="COW", age_months=1, weight_kg=1,
            purpose="MEAT", listing_mode="FIXED", starting_price=1000, location="L", status=Listing.Status.ACTIVE,
        )

    def _auth_as(self, username):
        r = self.client.post("/api/auth/login/", {"username": username, "password": "p12345678"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['access']}")

    def test_buyer_starts_conversation(self):
        self._auth_as("mbuyer")
        r = self.client.post("/api/messaging/conversations/", {"listing": str(self.listing.id)}, format="json")
        self.assertEqual(r.status_code, 201)

    def test_starting_conversation_twice_returns_same_one(self):
        self._auth_as("mbuyer")
        r1 = self.client.post("/api/messaging/conversations/", {"listing": str(self.listing.id)}, format="json")
        r2 = self.client.post("/api/messaging/conversations/", {"listing": str(self.listing.id)}, format="json")
        self.assertEqual(r1.json()["id"], r2.json()["id"])
        self.assertEqual(Conversation.objects.count(), 1)

    def test_seller_cannot_message_own_listing(self):
        self._auth_as("mseller")
        r = self.client.post("/api/messaging/conversations/", {"listing": str(self.listing.id)}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_stranger_cannot_read_conversation_they_are_not_part_of(self):
        self._auth_as("mbuyer")
        conv = self.client.post("/api/messaging/conversations/", {"listing": str(self.listing.id)}, format="json").json()

        self._auth_as("mstranger")
        r = self.client.get(f"/api/messaging/conversations/{conv['id']}/messages/")
        self.assertEqual(r.status_code, 404)

    def test_empty_message_rejected(self):
        self._auth_as("mbuyer")
        conv = self.client.post("/api/messaging/conversations/", {"listing": str(self.listing.id)}, format="json").json()
        r = self.client.post(f"/api/messaging/conversations/{conv['id']}/messages/", {"body": "   "}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_opening_thread_marks_messages_read(self):
        self._auth_as("mbuyer")
        conv = self.client.post("/api/messaging/conversations/", {"listing": str(self.listing.id)}, format="json").json()
        self.client.post(f"/api/messaging/conversations/{conv['id']}/messages/", {"body": "hi"}, format="json")

        self._auth_as("mseller")
        self.client.get(f"/api/messaging/conversations/{conv['id']}/messages/")  # opens the thread
        unread = self.client.get("/api/messaging/unread-count/").json()["unread_count"]
        self.assertEqual(unread, 0)

    def test_read_status_reflected_in_message_serializer(self):
        self._auth_as("mbuyer")
        conv = self.client.post("/api/messaging/conversations/", {"listing": str(self.listing.id)}, format="json").json()
        self.client.post(f"/api/messaging/conversations/{conv['id']}/messages/", {"body": "hi"}, format="json")

        self._auth_as("mseller")
        self.client.get(f"/api/messaging/conversations/{conv['id']}/messages/")  # marks read

        self._auth_as("mbuyer")
        r = self.client.get(f"/api/messaging/conversations/{conv['id']}/messages/")
        messages = r.json() if isinstance(r.json(), list) else r.json().get("results", [])
        self.assertTrue(messages[0]["is_read"])

    def test_message_thread_not_paginated_even_when_long(self):
        """Regression test: pagination silently hid messages beyond page 1
        (oldest-first ordering + 20/page default meant new messages could
        vanish from a long thread). Confirms the full thread returns."""
        self._auth_as("mbuyer")
        conv_data = self.client.post("/api/messaging/conversations/", {"listing": str(self.listing.id)}, format="json").json()
        conversation = Conversation.objects.get(id=conv_data["id"])
        for i in range(30):
            Message.objects.create(conversation=conversation, sender=self.buyer, body=f"message {i}")

        r = self.client.get(f"/api/messaging/conversations/{conversation.id}/messages/")
        messages = r.json() if isinstance(r.json(), list) else r.json().get("results", [])
        self.assertEqual(len(messages), 30)
