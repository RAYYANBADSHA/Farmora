from django.urls import path

from .views import (
    NotificationListView, MarkNotificationReadView, MarkAllNotificationsReadView, NotificationPreferenceView, UnsubscribeView,
)

app_name = "notifications"

urlpatterns = [
    path("", NotificationListView.as_view(), name="list"),
    path("<uuid:pk>/read/", MarkNotificationReadView.as_view(), name="mark-read"),
    path("mark-all-read/", MarkAllNotificationsReadView.as_view(), name="mark-all-read"),
    path("preferences/", NotificationPreferenceView.as_view(), name="preferences"),
    path("unsubscribe/", UnsubscribeView.as_view(), name="unsubscribe"),
]
