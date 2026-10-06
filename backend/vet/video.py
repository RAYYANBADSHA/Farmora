"""
Video room provider abstraction for Vet-on-Demand consultations.

DailyVideoRoomProvider (VIDEO_PROVIDER=daily + DAILY_API_KEY) — the call
runs inside the Farmora page. Each consultation gets a *private* Daily
room: nobody can enter without a meeting token, and tokens are only minted
by VideoRoomView for the appointment's patient and vet, once it's
confirmed and paid. Rooms and tokens expire shortly after the slot ends.
Daily's free plan covers a generous number of minutes per month.

JitsiVideoRoomProvider (the default, and the automatic fallback when no
Daily key is set) — free with no account. On the public meet.jit.si
server, the first person in a room is asked to sign in, and embedding is
limited, so the call opens in a new tab there.

StubVideoRoomProvider (VIDEO_PROVIDER=stub) — no real video, for offline
demos and tests.
"""

import logging
import secrets
from datetime import timedelta

import requests
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


class VideoProviderError(Exception):
    """The video service couldn't be reached or refused the request."""


class VideoRoomProvider:
    name = None

    def create_room(self, appointment) -> dict:
        raise NotImplementedError

    def get_join_token(self, appointment, user) -> dict:
        raise NotImplementedError

    def owns_room(self, room_id) -> bool:
        """Whether room_id was issued by this provider (rooms created before
        a provider switch get re-provisioned on first join)."""
        raise NotImplementedError


def _display_name(appointment, user):
    return f"Dr. {user.public_name}" if user.id == appointment.vet_id else user.public_name


class DailyVideoRoomProvider(VideoRoomProvider):
    name = "daily"
    API = "https://api.daily.co/v1"
    # Rooms stay usable this long after the slot's end time (consultations
    # overrun), and open this long before its start (joining a bit early).
    GRACE_AFTER = timedelta(hours=1)
    OPEN_BEFORE = timedelta(minutes=30)

    def __init__(self, api_key):
        self.api_key = api_key

    def _post(self, path, payload):
        try:
            response = requests.post(
                f"{self.API}{path}",
                json=payload,
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=10,
            )
        except requests.RequestException as exc:
            raise VideoProviderError(f"Daily unreachable: {exc}") from exc
        if response.status_code >= 400:
            logger.error("Daily API %s failed: %s %s", path, response.status_code, response.text[:300])
            raise VideoProviderError(f"Daily API error {response.status_code}")
        return response.json()

    def _window(self, appointment):
        from datetime import datetime

        start = appointment.starts_at
        end = timezone.make_aware(datetime.combine(appointment.slot.date, appointment.slot.end_time))
        if end <= start:  # slot crossing midnight
            end += timedelta(days=1)
        return start - self.OPEN_BEFORE, end + self.GRACE_AFTER

    def create_room(self, appointment) -> dict:
        _, closes = self._window(appointment)
        room = self._post("/rooms", {
            # Unguessable, though privacy="private" is what actually keeps
            # strangers out: entry needs a token from get_join_token.
            "name": f"farmora-{secrets.token_hex(8)}",
            "privacy": "private",
            "properties": {
                "exp": int(closes.timestamp()),
                "eject_at_room_exp": True,
                "max_participants": 2,
                "enable_prejoin_ui": True,
                "enable_chat": True,
                "enable_screenshare": True,
                "lang": "en",
            },
        })
        # The full room URL (e.g. https://farmora.daily.co/farmora-…) —
        # carries the account's Daily subdomain, so no extra setting needed.
        return {"room_id": room["url"], "provider": self.name}

    def owns_room(self, room_id) -> bool:
        return bool(room_id) and room_id.startswith("https://") and ".daily.co/" in room_id

    def get_join_token(self, appointment, user) -> dict:
        opens, closes = self._window(appointment)
        room_name = appointment.video_room_id.rstrip("/").rsplit("/", 1)[-1]
        token = self._post("/meeting-tokens", {
            "properties": {
                "room_name": room_name,
                "user_name": _display_name(appointment, user),
                "user_id": str(user.id),
                # The vet runs the room (can remove a participant, end it).
                "is_owner": user.id == appointment.vet_id,
                "nbf": int(opens.timestamp()),
                "exp": int(closes.timestamp()),
            },
        })["token"]
        return {
            "room_id": appointment.video_room_id,
            "join_url": f"{appointment.video_room_id}?t={token}",
            "provider": self.name,
            "embeddable": True,
            "display_name": _display_name(appointment, user),
            "opens_at": opens.isoformat(),
            "token": None,  # already in join_url
        }


class JitsiVideoRoomProvider(VideoRoomProvider):
    name = "jitsi"
    PREFIX = "Farmora-"

    def __init__(self, domain):
        self.domain = domain

    def create_room(self, appointment) -> dict:
        # The room name is the only thing keeping strangers out of a public
        # Jitsi server, so it must be unguessable — 128 random bits.
        return {"room_id": f"{self.PREFIX}{secrets.token_urlsafe(16)}", "provider": self.name}

    def owns_room(self, room_id) -> bool:
        return bool(room_id) and room_id.startswith(self.PREFIX) and len(room_id) > len(self.PREFIX) + 16

    def get_join_token(self, appointment, user) -> dict:
        return {
            "room_id": appointment.video_room_id,
            "join_url": f"https://{self.domain}/{appointment.video_room_id}",
            "provider": self.name,
            "domain": self.domain,
            # Embedding meet.jit.si cuts calls off after a few minutes; a
            # self-hosted server has no such limit.
            "embeddable": self.domain != "meet.jit.si",
            "display_name": _display_name(appointment, user),
            "token": None,
        }


class StubVideoRoomProvider(VideoRoomProvider):
    """Deterministic, no-external-calls implementation for offline demos
    and tests."""

    name = "stub"

    def create_room(self, appointment) -> dict:
        return {"room_id": f"farmora-{appointment.id}", "provider": self.name}

    def owns_room(self, room_id) -> bool:
        return bool(room_id)

    def get_join_token(self, appointment, user) -> dict:
        return {
            "room_id": appointment.video_room_id,
            "join_url": f"/consultation/{appointment.id}/room",
            "provider": self.name,
            "token": None,
        }


def get_video_provider() -> VideoRoomProvider:
    provider = getattr(settings, "VIDEO_PROVIDER", "jitsi")
    if provider == "daily":
        api_key = getattr(settings, "DAILY_API_KEY", "")
        if api_key:
            return DailyVideoRoomProvider(api_key)
        logger.warning("VIDEO_PROVIDER=daily but DAILY_API_KEY is empty — using Jitsi instead.")
        provider = "jitsi"
    if provider == "jitsi":
        return JitsiVideoRoomProvider(getattr(settings, "JITSI_DOMAIN", "meet.jit.si"))
    if provider == "stub":
        return StubVideoRoomProvider()
    raise NotImplementedError(f"Unknown VIDEO_PROVIDER: {provider}")
