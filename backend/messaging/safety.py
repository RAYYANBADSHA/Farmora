"""
Scam-pattern hints on chat messages.

The common livestock-marketplace scams in Pakistan all run through chat:
"send a token/advance by JazzCash and I'll hold the animal", a fake
"verification code" request to hijack the buyer's account, or a bank
transfer before the buyer has seen the animal. A message matching one of
those patterns is delivered as normal, but carries a flag, and the
recipient sees a safety tip under it. It's a nudge, not a filter: the same
words appear in honest messages, so nothing is blocked or hidden.

Patterns cover English and the Roman Urdu people actually type.
"""

import re

ADVANCE_PAYMENT = "ADVANCE_PAYMENT"
SHARE_CODE = "SHARE_CODE"

_PATTERNS = [
    (SHARE_CODE, re.compile(
        r"\b(otp|verification code|pin code|code (bhej|send|share|bata)|code\s+(do|de\s*do|batao))\b",
        re.IGNORECASE,
    )),
    (ADVANCE_PAYMENT, re.compile(
        r"\b(advance|token money|token amount|bayana|peshgi|pehle paise|pehle payment|"
        r"jazz\s*cash|easy\s*paisa|account (no|number|#)|iban|bank transfer|send money|paise bhej)\b",
        re.IGNORECASE,
    )),
]


def safety_flag_for(body):
    """The first matching scam pattern's flag, or "" if none."""
    for flag, pattern in _PATTERNS:
        if pattern.search(body or ""):
            return flag
    return ""
