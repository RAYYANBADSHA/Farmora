from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import ChatConversation, ChatMessage
from .provider import get_chatbot_provider
from .serializers import ChatMessageSerializer, ChatSendSerializer

# Keep the last N turns when building the prompt sent to Gemini — bounds
# both the request payload size and API cost as a conversation grows long,
# while still giving the model enough context for a coherent reply. The
# full history stays in the DB and is still returned to the frontend by
# ChatHistoryView regardless of this cap.
MAX_HISTORY_MESSAGES = 20


class ChatHistoryView(generics.ListAPIView):
    """GET /api/chatbot/messages/ — full conversation history for the
    logged-in user, creating an empty conversation on first visit so the
    widget always has something to render."""

    serializer_class = ChatMessageSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        conversation, _ = ChatConversation.objects.get_or_create(user=self.request.user)
        return conversation.messages.all()


class ChatSendView(APIView):
    """
    POST /api/chatbot/messages/  {content: str}

    Saves the user's message, calls the configured provider (real Gemini
    or the disclosed stub) with recent history for context, saves the
    assistant's reply, and returns both messages so the frontend can
    append them without a full history refetch.
    """

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "chat"

    def post(self, request):
        serializer = ChatSendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        conversation, _ = ChatConversation.objects.get_or_create(user=request.user)

        user_message = ChatMessage.objects.create(
            conversation=conversation,
            role=ChatMessage.Role.USER,
            content=serializer.validated_data["content"],
        )

        recent = list(conversation.messages.order_by("-created_at")[:MAX_HISTORY_MESSAGES])
        recent.reverse()
        history = [{"role": m.role, "content": m.content} for m in recent]

        provider = get_chatbot_provider()
        result = provider.reply(history)

        assistant_message = ChatMessage.objects.create(
            conversation=conversation,
            role=ChatMessage.Role.ASSISTANT,
            content=result["content"],
            is_stub_response=result["is_stub"],
        )

        # touch updated_at so the conversation list (if ever surfaced in an
        # admin/support view) can sort by most recently active
        conversation.save(update_fields=["updated_at"])

        return Response(
            {
                "user_message": ChatMessageSerializer(user_message).data,
                "assistant_message": ChatMessageSerializer(assistant_message).data,
            },
            status=status.HTTP_201_CREATED,
        )
