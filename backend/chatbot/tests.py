from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from .models import ChatConversation, ChatMessage
from .provider import StubChatbotProvider

User = get_user_model()


class StubChatbotProviderTests(APITestCase):
    def test_stub_reply_is_disclosed(self):
        provider = StubChatbotProvider()
        result = provider.reply([{"role": "USER", "content": "hello"}])
        self.assertTrue(result["is_stub"])
        self.assertIn("Gemini API key", result["content"])


# No API key: the endpoint must use the offline stub, whatever the
# developer's own .env says (a real key would call Gemini from the tests).
@override_settings(GEMINI_API_KEY="")
class ChatEndpointTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="buyer1", password="pass1234", role="TRADER")
        self.client.force_authenticate(self.user)

    def test_history_creates_conversation_on_first_visit(self):
        self.assertEqual(ChatConversation.objects.count(), 0)
        resp = self.client.get(reverse("chatbot:history"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(ChatConversation.objects.filter(user=self.user).count(), 1)

    def test_send_message_creates_user_and_assistant_messages(self):
        resp = self.client.post(reverse("chatbot:send"), data={"content": "How do I list a cow for sale?"})
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertEqual(body["user_message"]["role"], "USER")
        self.assertEqual(body["assistant_message"]["role"], "ASSISTANT")
        # No GEMINI_API_KEY in test settings -> stub provider -> disclosed.
        self.assertTrue(body["assistant_message"]["is_stub_response"])

        conversation = ChatConversation.objects.get(user=self.user)
        self.assertEqual(conversation.messages.count(), 2)

    def test_empty_message_rejected(self):
        resp = self.client.post(reverse("chatbot:send"), data={"content": "   "})
        self.assertEqual(resp.status_code, 400)

    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        resp = self.client.get(reverse("chatbot:history"))
        self.assertEqual(resp.status_code, 401)
