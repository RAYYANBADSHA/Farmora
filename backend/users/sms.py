"""
SMS provider abstraction — same pattern as chatbot/provider.py and
payments/providers.py: a real implementation behind an interface, with a
stub used automatically when no credentials are configured, so the app
degrades gracefully instead of crashing when SMS isn't set up yet.

To go live with real SMS delivery via Twilio:
1. Get a Twilio account SID, auth token, and a Twilio phone number:
   https://www.twilio.com/
2. Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER in
   backend/.env
3. get_sms_provider() below picks them up automatically — no code changes.

Uses `requests` directly against Twilio's REST API rather than adding the
twilio SDK as a new dependency (same call as chatbot/provider.py makes
against Gemini's REST endpoint) — one HTTP POST doesn't need an SDK.

Until those are set, StubSmsProvider logs the message instead of sending
it — visible via `docker compose logs backend` — so registration and
local testing still work end-to-end without a paid SMS account.
"""

import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

TWILIO_SEND_URL = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"


class SmsProvider:
    def send(self, phone_number, message):
        raise NotImplementedError


class StubSmsProvider(SmsProvider):
    def send(self, phone_number, message):
        logger.info("[SMS STUB — no Twilio credentials configured] To %s: %s", phone_number, message)
        return True


class TwilioSmsProvider(SmsProvider):
    def __init__(self, account_sid, auth_token, from_number):
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.from_number = from_number

    def send(self, phone_number, message):
        try:
            response = requests.post(
                TWILIO_SEND_URL.format(sid=self.account_sid),
                auth=(self.account_sid, self.auth_token),
                data={"To": phone_number, "From": self.from_number, "Body": message},
                timeout=10,
            )
            response.raise_for_status()
            return True
        except requests.RequestException:
            logger.exception("Twilio SMS send failed for %s", phone_number)
            return False


def get_sms_provider():
    sid = getattr(settings, "TWILIO_ACCOUNT_SID", "")
    token = getattr(settings, "TWILIO_AUTH_TOKEN", "")
    from_number = getattr(settings, "TWILIO_FROM_NUMBER", "")
    if not (sid and token and from_number):
        return StubSmsProvider()
    return TwilioSmsProvider(sid, token, from_number)
