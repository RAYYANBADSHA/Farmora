import io
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image
from rest_framework.test import APIClient

from listings.models import Listing
from users.models import User
from .models import Conversation, Message
from .safety import ADVANCE_PAYMENT, SHARE_CODE, safety_flag_for


def make_user(username):
    return User.objects.create_user(username=username, email=f"{username}@test.pk", password="p12345678")


def jpeg():
    buffer = io.BytesIO()
    Image.new("RGB", (2400, 1800), "white").save(buffer, format="JPEG")
    return SimpleUploadedFile("animal.jpg", buffer.getvalue(), content_type="image/jpeg")


class ChatTests(TestCase):
    def setUp(self):
        self.seller = make_user("c_seller")
        self.buyer = make_user("c_buyer")
        listing = Listing.objects.create(
            seller=self.seller, title="Nili-Ravi buffalo", animal_type="BUFFALO", age_months=48,
            weight_kg=Decimal("550"), purpose="DAIRY", starting_price=Decimal("400000"), city="Sahiwal",
            location="Sahiwal", status=Listing.Status.ACTIVE,
        )
        self.conversation = Conversation.objects.create(listing=listing, buyer=self.buyer, seller=self.seller)
        self.url = f"/api/messaging/conversations/{self.conversation.id}/messages/"
        self.client = APIClient()
        self.client.force_authenticate(self.buyer)

    def test_long_thread_returns_newest_page_and_loads_older(self):
        for i in range(60):
            Message.objects.create(conversation=self.conversation, sender=self.buyer, body=f"m{i}")
        first = self.client.get(self.url).json()
        self.assertEqual(len(first["results"]), 50)
        self.assertTrue(first["has_more"])
        self.assertEqual(first["results"][-1]["body"], "m59")  # newest last

        older = self.client.get(self.url, {"before": first["results"][0]["id"]}).json()
        self.assertEqual([m["body"] for m in older["results"]], [f"m{i}" for i in range(10)])
        self.assertFalse(older["has_more"])

    def test_photo_message_is_private_to_participants(self):
        r = self.client.post(self.url, {"image": jpeg()}, format="multipart")
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.json()["has_image"])
        image_url = f"/api/messaging/messages/{r.json()['id']}/image/"

        seller = APIClient()
        seller.force_authenticate(self.seller)
        response = seller.get(image_url)
        self.assertEqual(response.status_code, 200)
        with Image.open(io.BytesIO(b"".join(response.streaming_content))) as stored:
            self.assertLessEqual(max(stored.size), 1600)

        outsider = APIClient()
        outsider.force_authenticate(make_user("c_outsider"))
        self.assertEqual(outsider.get(image_url).status_code, 404)

    def test_empty_message_without_photo_rejected(self):
        self.assertEqual(self.client.post(self.url, {"body": "   "}, format="json").status_code, 400)

    def test_scam_patterns_are_flagged(self):
        r = self.client.post(self.url, {"body": "Bhai pehle advance bhej do JazzCash pe"}, format="json")
        self.assertEqual(r.json()["safety_flag"], ADVANCE_PAYMENT)
        self.assertEqual(safety_flag_for("Please share the OTP you received"), SHARE_CODE)
        self.assertEqual(safety_flag_for("Is the animal vaccinated?"), "")
