from django.urls import path

from .views import ConversationListCreateView, MessageListCreateView, UnreadMessageCountView, MessageImageView

app_name = "messaging"

urlpatterns = [
    path("conversations/", ConversationListCreateView.as_view(), name="conversation-list-create"),
    path("conversations/<uuid:conversation_id>/messages/", MessageListCreateView.as_view(), name="message-list-create"),
    path("unread-count/", UnreadMessageCountView.as_view(), name="unread-count"),
    path("messages/<uuid:pk>/image/", MessageImageView.as_view(), name="message-image"),
]
