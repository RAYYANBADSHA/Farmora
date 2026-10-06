from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from listings.models import Listing, ListingImage
from notifications.models import Notification
from notifications.services import notify
from listings.images import process_listing_image
from safety.models import is_blocked_between
from .safety import safety_flag_for
from .models import Conversation, Message
from .serializers import ConversationSerializer, MessageSerializer, MessageCreateSerializer


def broadcast_new_message(conversation_id, message):
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    async_to_sync(channel_layer.group_send)(
        f"conversation_{conversation_id}",
        {
            "type": "chat.message",
            "data": {
                "id": str(message.id),
                "conversation": str(conversation_id),
                "sender": str(message.sender_id),
                "sender_name": message.sender.public_name,
                "body": message.body,
                "has_image": bool(message.image),
                "safety_flag": message.safety_flag,
                "created_at": message.created_at.isoformat(),
                "is_read": False,
            },
        },
    )


def broadcast_messages_read(conversation_id, message_ids):
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    async_to_sync(channel_layer.group_send)(
        f"conversation_{conversation_id}",
        {
            "type": "messages.read",
            "data": {
                "event": "MESSAGES_READ",
                "conversation": str(conversation_id),
                "message_ids": [str(mid) for mid in message_ids],
            },
        },
    )


class ConversationListCreateView(generics.ListCreateAPIView):
    """
    GET: every conversation the current user is part of (as buyer or seller).
    POST: start (or fetch, if it already exists) a conversation about a
    listing. Only the listing's would-be buyer can initiate — the seller
    can't message themselves, and can only reply once a buyer reaches out.
    """
    serializer_class = ConversationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        return (
            Conversation.objects.filter(Q(buyer=user) | Q(seller=user))
            .select_related("listing", "buyer", "seller")
            .prefetch_related(
                Prefetch("messages", queryset=Message.objects.order_by("-created_at"), to_attr="_ordered_messages"),
                Prefetch(
                    "listing__images",
                    queryset=ListingImage.objects.order_by("-is_primary", "uploaded_at"),
                    to_attr="_ordered_images",
                ),
            )
            .annotate(
                unread_count=Count("messages", filter=Q(messages__is_read=False) & ~Q(messages__sender=user))
            )
            .order_by("-updated_at")
        )

    def create(self, request, *args, **kwargs):
        listing_id = request.data.get("listing")
        listing = get_object_or_404(Listing, pk=listing_id)

        if listing.seller_id == request.user.id:
            return Response({"detail": "You can't start a conversation about your own listing."}, status=400)
        if is_blocked_between(request.user, listing.seller):
            return Response({"detail": "You can't message this seller."}, status=403)

        conversation, _ = Conversation.objects.get_or_create(
            listing=listing, buyer=request.user, defaults={"seller": listing.seller}
        )
        serializer = self.get_serializer(conversation)
        return Response(serializer.data, status=201)


class UnreadMessageCountView(APIView):
    """Total unread messages across every conversation the user is part of
    — backs the unread badge on the Messages nav link, mirroring the
    notification bell's badge."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        count = (
            Message.objects.filter(Q(conversation__buyer=user) | Q(conversation__seller=user))
            .filter(is_read=False)
            .exclude(sender=user)
            .count()
        )
        return Response({"unread_count": count})


class MessageListCreateView(generics.ListCreateAPIView):
    """Message history + send, scoped to one conversation. 404s (not 403)
    if the requester isn't a participant, so it doesn't confirm whether a
    conversation ID exists to someone who isn't part of it.

    Pagination is deliberately disabled: messages are ordered oldest-first,
    so paginating would silently hide the *newest* messages behind a page 2
    that the frontend never requests — a real bug this project hit once a
    thread passed 20 messages. Returning the full thread is the right
    tradeoff for chat-length conversations; a very long thread would need
    proper "load older messages" pagination, which isn't built yet.
    """
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None
    PAGE_SIZE = 50

    def get_conversation(self):
        conversation = get_object_or_404(Conversation, pk=self.kwargs["conversation_id"])
        user = self.request.user
        if user.id not in (conversation.buyer_id, conversation.seller_id):
            from django.http import Http404
            raise Http404
        return conversation

    def get_queryset(self):
        conversation = self.get_conversation()
        # Mark the other participant's messages as read the moment this
        # user opens the thread, and tell them live — a read receipt that
        # only ever updates on the NEXT page load isn't actually a read
        # receipt, it's just a static label.
        unread_ids = list(
            conversation.messages.filter(is_read=False).exclude(sender=self.request.user).values_list("id", flat=True)
        )
        if unread_ids:
            conversation.messages.filter(id__in=unread_ids).update(is_read=True)
            broadcast_messages_read(conversation.id, unread_ids)
        return conversation.messages.select_related("sender")

    def list(self, request, *args, **kwargs):
        """The newest PAGE_SIZE messages, oldest first — or, with
        ?before=<message id>, the PAGE_SIZE before that one ("load older").
        has_more says whether anything older remains."""
        queryset = self.get_queryset().order_by("-created_at")
        before_id = request.query_params.get("before")
        if before_id:
            anchor = queryset.filter(pk=before_id).first()
            if anchor:
                queryset = queryset.filter(created_at__lt=anchor.created_at)
        page = list(queryset[: self.PAGE_SIZE + 1])
        has_more = len(page) > self.PAGE_SIZE
        page = page[: self.PAGE_SIZE][::-1]
        return Response({"results": MessageSerializer(page, many=True).data, "has_more": has_more})

    def get_serializer_class(self):
        return MessageCreateSerializer if self.request.method == "POST" else MessageSerializer

    def create(self, request, *args, **kwargs):
        conversation = self.get_conversation()
        recipient = conversation.other_participant(request.user)
        if is_blocked_between(request.user, recipient):
            return Response({"detail": "You can't send messages in this conversation."}, status=403)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        body = serializer.validated_data["body"]
        image = serializer.validated_data.get("image")
        if image:
            image, _ = process_listing_image(image)  # resize + strip GPS, same as listing photos
        message = Message.objects.create(
            conversation=conversation, sender=request.user, body=body, image=image,
            safety_flag=safety_flag_for(body),
        )

        conversation.save()  # bumps updated_at via auto_now, so recently-active threads sort first

        notify(
            user=recipient,
            notification_type=Notification.Type.NEW_MESSAGE,
            message=f"New message from {request.user.public_name} about '{conversation.listing.title}'."[:255],
            related_listing_id=conversation.listing_id,
        )
        broadcast_new_message(conversation.id, message)

        return Response(MessageSerializer(message).data, status=201)


class MessageImageView(APIView):
    """GET /api/messaging/messages/<id>/image/ — a chat photo, only for the
    conversation's two participants (404 for anyone else)."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        from django.http import FileResponse, Http404

        message = get_object_or_404(
            Message.objects.select_related("conversation"),
            Q(conversation__buyer=request.user) | Q(conversation__seller=request.user),
            pk=pk,
        )
        if not message.image:
            raise Http404
        return FileResponse(message.image.open("rb"), content_type="image/jpeg")
