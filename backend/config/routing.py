from django.urls import re_path

from bidding.consumers import AuctionConsumer
from notifications.consumers import NotificationConsumer
from messaging.consumers import ConversationConsumer
from vet.consumers import ConsultationSignalingConsumer

websocket_urlpatterns = [
    re_path(r"^ws/auction/(?P<listing_id>[0-9a-f-]+)/$", AuctionConsumer.as_asgi()),
    re_path(r"^ws/notifications/$", NotificationConsumer.as_asgi()),
    re_path(r"^ws/conversation/(?P<conversation_id>[0-9a-f-]+)/$", ConversationConsumer.as_asgi()),
    re_path(r"^ws/consultation/(?P<appointment_id>[0-9a-f-]+)/$", ConsultationSignalingConsumer.as_asgi()),
]
