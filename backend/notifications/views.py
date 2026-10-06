from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from .emails import read_unsubscribe_token
from .models import Notification, NotificationPreference
from .serializers import NotificationSerializer


class NotificationListView(generics.ListAPIView):
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)


class MarkNotificationReadView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        updated = Notification.objects.filter(pk=pk, user=request.user).update(is_read=True)
        if not updated:
            return Response({"detail": "Not found."}, status=404)
        return Response({"detail": "Marked as read."})


class MarkAllNotificationsReadView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        updated = Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        return Response({"marked_read": updated})


class NotificationPreferenceView(APIView):
    """GET / PATCH {email_bidding, email_messages, email_listings, email_vet}"""
    permission_classes = [permissions.IsAuthenticated]
    FIELDS = ["email_bidding", "email_messages", "email_listings", "email_vet"]

    def _data(self, preference):
        return {field: getattr(preference, field) for field in self.FIELDS}

    def get(self, request):
        preference, _ = NotificationPreference.objects.get_or_create(user=request.user)
        return Response(self._data(preference))

    def patch(self, request):
        preference, _ = NotificationPreference.objects.get_or_create(user=request.user)
        changed = [f for f in self.FIELDS if f in request.data]
        for field in changed:
            setattr(preference, field, str(request.data[field]).lower() in ("true", "1"))
        preference.save(update_fields=changed or None)
        return Response(self._data(preference))


class UnsubscribeView(APIView):
    """POST {token} — the one-click link at the bottom of notification
    emails. No login needed: the signed token names the user and the
    category, and can only ever turn emails off."""
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        parsed = read_unsubscribe_token(request.data.get("token", ""))
        if parsed is None:
            return Response({"detail": "This unsubscribe link isn't valid."}, status=400)
        user_id, category = parsed
        preference, _ = NotificationPreference.objects.get_or_create(user_id=user_id)
        setattr(preference, f"email_{category}", False)
        preference.save(update_fields=[f"email_{category}"])
        label = NotificationPreference.Category(category).label
        return Response({"detail": f"You won't get emails about {label.lower()} any more.", "category": category})
