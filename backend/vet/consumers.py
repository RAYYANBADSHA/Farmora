"""
Signaling for Farmora's own video consultations (VIDEO_PROVIDER=p2p).

The call itself is browser-to-browser WebRTC; audio and video never pass
through this server. This consumer only passes the connection set-up
messages (offer, answer, network candidates) and small status updates
between the two people in one consultation:

- only the appointment's patient and vet may connect, and only while it
  is CONFIRMED, PAID and inside its video-room window (vet.video.room_window);
- one connection per person: opening the call in a second tab/device takes
  over from the first, so a room never has more than two participants;
- a message from one participant goes only to the other one.
"""

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone

from .models import Appointment
from .video import room_window

# Messages a participant may send; anything else is dropped.
RELAYED_TYPES = {"hello", "offer", "answer", "ice", "state", "bye"}
MAX_MESSAGE_CHARS = 64_000  # an SDP offer is a few KB
SLOT_TTL_SECONDS = 6 * 3600


class ConsultationSignalingConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.appointment_id = str(self.scope["url_route"]["kwargs"]["appointment_id"])
        self.role = None
        user = self.scope.get("user")

        await self.accept()
        if not user or not user.is_authenticated:
            await self._refuse("Please log in to join this consultation.")
            return
        role, problem = await self._check_access(user)
        if problem:
            await self._refuse(problem)
            return

        self.role = role
        self.group_name = f"consultation_{self.appointment_id}"
        self.slot_key = f"consultation:{self.appointment_id}:{role}"

        previous = await cache.aget(self.slot_key)
        await cache.aset(self.slot_key, self.channel_name, timeout=SLOT_TTL_SECONDS)
        if previous and previous != self.channel_name:
            await self.channel_layer.send(previous, {"type": "replaced"})

        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.send_json({"type": "welcome", "role": role})
        await self._to_other({"type": "peer-joined", "role": role})

    async def disconnect(self, code):
        if not self.role:
            return
        await self.channel_layer.group_discard(self.group_name, self.channel_name)
        if await cache.aget(self.slot_key) == self.channel_name:
            await cache.adelete(self.slot_key)
            await self._to_other({"type": "peer-left", "role": self.role})

    async def receive_json(self, content, **kwargs):
        if not self.role or not isinstance(content, dict) or content.get("type") not in RELAYED_TYPES:
            return
        if len(str(content)) > MAX_MESSAGE_CHARS:
            return
        await self._to_other({**content, "from": self.role})

    # --- channel-layer handlers ---------------------------------------

    async def relay(self, event):
        if event["sender"] != self.channel_name:
            await self.send_json(event["data"])

    async def replaced(self, event):
        # No peer-left is announced on the way out: the slot key now holds
        # the newer connection, so disconnect() sees it isn't ours.
        await self.send_json({"type": "replaced"})
        await self.close(code=4409)

    # --- helpers --------------------------------------------------------

    async def _to_other(self, data):
        await self.channel_layer.group_send(
            self.group_name, {"type": "relay", "sender": self.channel_name, "data": data},
        )

    async def _refuse(self, detail):
        await self.send_json({"type": "error", "detail": detail})
        await self.close(code=4403)

    @database_sync_to_async
    def _check_access(self, user):
        appointment = (
            Appointment.objects.select_related("slot")
            .filter(Q(patient=user) | Q(vet=user), pk=self.appointment_id)
            .first()
        )
        if appointment is None:
            return None, "You don't have access to this consultation."
        if appointment.status != Appointment.Status.CONFIRMED:
            return None, "This consultation isn't confirmed."
        if appointment.payment_status != Appointment.PaymentStatus.PAID:
            return None, "Payment is required before joining the consultation."
        opens, closes = room_window(appointment)
        now = timezone.now()
        if now < opens:
            return None, "This room isn't open yet. It opens 30 minutes before the consultation."
        if now > closes:
            return None, "This consultation's time slot has ended, so its video room is closed."
        return ("vet" if appointment.vet_id == user.id else "patient"), None
