from rest_framework import serializers

from listings.images import MAX_UPLOAD_MB
from .models import Conversation, Message


class MessageSerializer(serializers.ModelSerializer):
    sender_name = serializers.CharField(source="sender.public_name", read_only=True)
    # The image is private (served by MessageImageView) — only its presence
    # is in the payload.
    has_image = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = [
            "id", "conversation", "sender", "sender_name", "body", "has_image", "safety_flag", "is_read", "created_at",
        ]
        read_only_fields = fields

    def get_has_image(self, obj):
        return bool(obj.image)


class MessageCreateSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    image = serializers.ImageField(required=False, allow_null=True)

    def validate_image(self, image):
        if image and image.size > MAX_UPLOAD_MB * 1024 * 1024:
            raise serializers.ValidationError(f"Photos must be under {MAX_UPLOAD_MB} MB.")
        return image

    def validate(self, attrs):
        attrs["body"] = (attrs.get("body") or "").strip()
        if not attrs["body"] and not attrs.get("image"):
            raise serializers.ValidationError("Message can't be empty.")
        return attrs


class ConversationSerializer(serializers.ModelSerializer):
    listing_title = serializers.CharField(source="listing.title", read_only=True)
    # A title alone doesn't reliably tell two listings apart (sellers often
    # have several similarly-named animals) — buyer and seller both need to
    # see exactly which animal a thread is about, not just its title. A
    # photo + price is unambiguous the way plain text isn't.
    listing_image = serializers.SerializerMethodField()
    listing_price = serializers.DecimalField(
        source="listing.starting_price", max_digits=12, decimal_places=2, read_only=True
    )
    listing_status = serializers.CharField(source="listing.status", read_only=True)
    buyer_name = serializers.CharField(source="buyer.public_name", read_only=True)
    seller_name = serializers.CharField(source="seller.public_name", read_only=True)
    last_message = serializers.SerializerMethodField()
    unread_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Conversation
        fields = [
            "id", "listing", "listing_title", "listing_image", "listing_price", "listing_status",
            "buyer", "buyer_name", "seller", "seller_name", "last_message", "unread_count", "updated_at",
        ]

    def get_listing_image(self, obj):
        # Reads from the view's prefetch cache (_ordered_images) when
        # available to avoid a query per conversation; falls back to a
        # direct query so this serializer also works standalone.
        images = getattr(obj.listing, "_ordered_images", None)
        if images is None:
            images = list(obj.listing.images.order_by("-is_primary", "uploaded_at")[:1])
        if not images:
            return None
        request = self.context.get("request")
        url = images[0].image.url
        return request.build_absolute_uri(url) if request else url

    def get_last_message(self, obj):
        # The view prefetches messages (newest first) into _ordered_messages
        # via Prefetch(to_attr=...) — reading that here avoids issuing one
        # extra query per conversation (the same N+1 mistake fixed
        # elsewhere in this codebase).
        messages = getattr(obj, "_ordered_messages", None)
        if messages is None:
            messages = list(obj.messages.order_by("-created_at")[:1])
        return MessageSerializer(messages[0]).data if messages else None
