"""
Video room provider abstraction for Vet-on-Demand consultations.

No Agora/Daily.co API keys were available at build time, so this ships
with a StubVideoRoomProvider that generates a real, working in-app video
room ID and join URL structure but doesn't connect to any external RTC
network — the ConsultationRoom frontend page can be wired up against it
today for the full booking -> confirm -> join -> prescribe flow, and
swapped to a real provider later with no changes to models, views, or the
frontend's contract (it only ever consumes `room_id` and `join_url`).

To go live with real video:
1. Add `agora-token-builder` (Agora) or the Daily REST client to requirements.txt
2. Implement AgoraVideoRoomProvider / DailyVideoRoomProvider below, matching
   VideoRoomProvider's interface
3. Set VIDEO_PROVIDER in settings/.env and swap the branch in get_video_provider()
"""

from django.conf import settings


class VideoRoomProvider:
    def create_room(self, appointment) -> dict:
        raise NotImplementedError

    def get_join_token(self, appointment, user) -> dict:
        raise NotImplementedError


class StubVideoRoomProvider(VideoRoomProvider):
    """Deterministic, no-external-calls implementation for local dev and
    for launching before a real RTC provider is contracted."""

    def create_room(self, appointment) -> dict:
        room_id = f"farmora-{appointment.id}"
        return {"room_id": room_id, "provider": "stub"}

    def get_join_token(self, appointment, user) -> dict:
        # A real provider would mint a short-lived signed token here. The
        # stub just hands back the room id — the frontend's stub video
        # component treats that as "you're in the room", which is enough
        # to exercise and demo the entire booking -> consult -> prescribe
        # flow without a live video SDK.
        return {
            "room_id": appointment.video_room_id,
            "join_url": f"/consultation/{appointment.id}/room",
            "provider": "stub",
            "token": None,
        }


def get_video_provider() -> VideoRoomProvider:
    provider = getattr(settings, "VIDEO_PROVIDER", "stub")
    if provider == "stub":
        return StubVideoRoomProvider()
    # Real providers get registered here once keys exist, e.g.:
    # if provider == "agora": return AgoraVideoRoomProvider()
    # if provider == "daily": return DailyVideoRoomProvider()
    raise NotImplementedError(f"Unknown VIDEO_PROVIDER: {provider}")
