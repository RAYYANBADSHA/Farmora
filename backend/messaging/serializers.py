from rest_framework import serializers

from .models import Conversation, Message


class MessageSerializer(serializers.ModelSerializer):
    sender_username = serializers.CharField(source="sender.username", read_only=True)

    class Meta:
        model = Message
        fields = ["id", "conversation", "sender", "sender_username", "body", "is_read", "created_at"]
        read_only_fields = ["id", "sender", "is_read", "created_at"]


class MessageCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ["body"]

    def validate_body(self, value):
        if not value.strip():
            raise serializers.ValidationError("Message can't be empty.")
        return value.strip()


class ConversationSerializer(serializers.ModelSerializer):
    listing_title = serializers.CharField(source="listing.title", read_only=True)
    buyer_username = serializers.CharField(source="buyer.username", read_only=True)
    seller_username = serializers.CharField(source="seller.username", read_only=True)
    last_message = serializers.SerializerMethodField()
    unread_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Conversation
        fields = [
            "id", "listing", "listing_title", "buyer", "buyer_username",
            "seller", "seller_username", "last_message", "unread_count", "updated_at",
        ]

    def get_last_message(self, obj):
        # The view prefetches messages (newest first) into _ordered_messages
        # via Prefetch(to_attr=...) — reading that here avoids issuing one
        # extra query per conversation (the same N+1 mistake fixed
        # elsewhere in this codebase).
        messages = getattr(obj, "_ordered_messages", None)
        if messages is None:
            messages = list(obj.messages.order_by("-created_at")[:1])
        return MessageSerializer(messages[0]).data if messages else None
