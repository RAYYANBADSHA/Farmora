from django.urls import path

from .views import ChatHistoryView, ChatSendView

app_name = "chatbot"

urlpatterns = [
    path("messages/", ChatHistoryView.as_view(), name="history"),
    path("messages/send/", ChatSendView.as_view(), name="send"),
]
