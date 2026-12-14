from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import ChatConversation, ChatMessage
from .provider import get_chatbot_provider
from .scope import REFUSAL, message_is_in_scope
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
    # Not paginated: messages are oldest-first, so page 1 would be the OLDEST
    # 20 and the widget would never show recent chats. Instead return the
    # newest HISTORY_LIMIT messages, in chronological order.
    pagination_class = None
    HISTORY_LIMIT = 100

    def get_queryset(self):
        conversation, _ = ChatConversation.objects.get_or_create(user=self.request.user)
        newest = conversation.messages.order_by("-created_at")[: self.HISTORY_LIMIT]
        return conversation.messages.filter(id__in=[m.id for m in newest])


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

        content = serializer.validated_data["content"]
        previous_user_messages = list(
            conversation.messages.filter(role=ChatMessage.Role.USER)
            .order_by("-created_at")
            .values_list("content", flat=True)[:3]
        )[::-1]
        in_scope = message_is_in_scope(content, previous_user_messages)

        user_message = ChatMessage.objects.create(
            conversation=conversation,
            role=ChatMessage.Role.USER,
            content=content,
        )

        if in_scope:
            recent = list(conversation.messages.order_by("-created_at")[:MAX_HISTORY_MESSAGES])
            recent.reverse()
            history = [{"role": m.role, "content": m.content} for m in recent]
            result = get_chatbot_provider().reply(history)
        else:
            # Off-topic: never sent to Gemini. See chatbot/scope.py.
            result = {"content": REFUSAL, "is_stub": False}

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
