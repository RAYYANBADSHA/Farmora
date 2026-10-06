import uuid
from django.conf import settings
from django.db import models


class ChatConversation(models.Model):
    """
    One ongoing thread per user — the Intercom/Fin pattern, not a
    throwaway single-shot Q&A. A returning user reopens the widget and
    sees their history, the same way support chat works everywhere else
    they've used it. `OneToOne` rather than allowing multiple threads:
    the scope doc (6.7) describes one always-available assistant, not a
    ticketing system with separate cases — simpler data model, and
    matches the actual UX (one floating launcher, one panel).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chat_conversation")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"Chat with {self.user.username}"


class ChatMessage(models.Model):
    class Role(models.TextChoices):
        USER = "USER", "User"
        ASSISTANT = "ASSISTANT", "Farmora Bot"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(ChatConversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10, choices=Role.choices)
    content = models.TextField()
    is_stub_response = models.BooleanField(
        default=False,
        help_text="True when GEMINI_API_KEY isn't configured and a canned fallback answered instead.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["conversation", "created_at"])]

    def __str__(self):
        return f"{self.role}: {self.content[:50]}"
