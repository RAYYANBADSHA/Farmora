"""
Notification emails: whether to send, what to say, and sending them
without holding up the request that triggered them.

- Preferences: each user chooses which categories reach their inbox
  (NotificationPreference); account/security/payment emails always go.
- Batching: chat emails go out at most once per MESSAGE_EMAIL_INTERVAL per
  user — the in-app badge already covers the rest.
- Unsubscribe: every optional email carries a one-click link that turns
  that category off, no login needed (a signed token, not a guessable id).
- Delivery: SMTP takes 0.5-3 s; sending inline made placing a bid or
  sending a message wait for it. Emails are queued for the Celery worker
  once the database transaction commits, and retried if SMTP fails.
"""

from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.utils import timezone

from .models import EMAIL_CATEGORY, Notification, NotificationPreference


MESSAGE_EMAIL_INTERVAL = timedelta(minutes=15)
UNSUBSCRIBE_SALT = "notifications.unsubscribe"


def unsubscribe_token(user, category):
    return signing.dumps({"u": str(user.pk), "c": category}, salt=UNSUBSCRIBE_SALT)


def read_unsubscribe_token(token):
    """(user_id, category) or None if the token is invalid."""
    try:
        data = signing.loads(token, salt=UNSUBSCRIBE_SALT)
    except signing.BadSignature:
        return None
    if data.get("c") not in NotificationPreference.Category.values:
        return None
    return data["u"], data["c"]


def should_email(notification):
    """Applies the user's preferences and the chat-email batching. Records
    the send time for chat emails as a side effect, so call it once."""
    user = notification.user
    if not user.email or not user.is_active:
        return False
    category = EMAIL_CATEGORY.get(notification.notification_type)
    if category is None:
        return True  # account/security/payment — always sent

    preference, _ = NotificationPreference.objects.get_or_create(user=user)
    if not preference.wants(category):
        return False

    if notification.notification_type == Notification.Type.NEW_MESSAGE:
        now = timezone.now()
        if preference.last_message_email_at and now - preference.last_message_email_at < MESSAGE_EMAIL_INTERVAL:
            return False
        preference.last_message_email_at = now
        preference.save(update_fields=["last_message_email_at"])
    return True


def compose(notification, subject):
    lines = [notification.message, ""]
    if notification.related_listing_id:
        lines.append(f"View it: {settings.FRONTEND_URL}/listings/{notification.related_listing_id}")
    elif notification.notification_type == Notification.Type.NEW_MESSAGE:
        lines.append(f"Open your messages: {settings.FRONTEND_URL}/messages")
    lines += ["", "—", "Farmora"]

    category = EMAIL_CATEGORY.get(notification.notification_type)
    if category:
        label = NotificationPreference.Category(category).label.lower()
        token = unsubscribe_token(notification.user, category)
        lines += [
            f"Don't want emails about {label}? Unsubscribe: "
            f"{settings.FRONTEND_URL}/notifications/unsubscribe?token={token}",
            f"Manage all email settings: {settings.FRONTEND_URL}/profile",
        ]
    return "\n".join(lines)


def deliver(subject, body, recipient):
    """Queues the email for the Celery worker once the surrounding
    transaction commits (so a rolled-back action never emails anyone).
    The worker retries SMTP failures — see notifications.tasks.send_email."""
    from .tasks import send_email

    transaction.on_commit(lambda: send_email.delay(subject, body, recipient))
