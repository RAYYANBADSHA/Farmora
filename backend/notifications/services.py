from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from .models import Notification


def notify(user, notification_type, message, related_listing_id=None):
    """
    Creates a persisted Notification row AND pushes it live over the user's
    personal WebSocket channel (group name: user_<id>) if they're connected.
    Falls back gracefully to just the DB row if they're offline — the
    frontend will pick it up on next poll/login via GET /api/notifications/.
    """
    notification = Notification.objects.create(
        user=user,
        notification_type=notification_type,
        message=message,
        related_listing_id=related_listing_id,
    )

    channel_layer = get_channel_layer()
    if channel_layer is not None:
        async_to_sync(channel_layer.group_send)(
            f"user_{user.id}",
            {
                "type": "notification.push",
                "data": {
                    "id": str(notification.id),
                    "notification_type": notification.notification_type,
                    "message": notification.message,
                    "related_listing_id": str(notification.related_listing_id) if notification.related_listing_id else None,
                    "created_at": notification.created_at.isoformat(),
                },
            },
        )
    return notification
