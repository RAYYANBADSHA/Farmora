"""
Second login factor for staff accounts — an emailed 6-digit code.

Staff accounts can approve identities, ban users and see payments, so a
leaked admin password alone must not be enough to get in. The password
step (LoginView) returns a signed, short-lived challenge instead of tokens;
the code sent to the admin's email completes it (VerifyTwoFactorView).

Same code rules as registration (users/registration_otp.py): generated
with `secrets`, stored as a keyed hash, burned after MAX_OTP_ATTEMPTS
wrong guesses.

Note: this protects the app's API login, which is what the Admin
Dashboard uses. Django's own /admin/ site has a separate session login.
"""

import logging

from django.core import signing
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from .registration_otp import MAX_OTP_ATTEMPTS, OTP_VALIDITY, _generate_code, _mask_email

logger = logging.getLogger(__name__)

CHALLENGE_SALT = "users.two_factor.challenge"


def _hash(user, code):
    return salted_hmac("users.two_factor", f"{user.pk}:{code}", algorithm="sha256").hexdigest()


def requires_two_factor(user):
    return user.is_staff


def start_challenge(user):
    """Sends a code and returns (challenge, masked_destination). The
    challenge is a signed reference to the user — it carries no secret,
    it only stops the second step being attempted for arbitrary users."""
    code = _generate_code()
    user.two_factor_code = _hash(user, code)
    user.two_factor_expires_at = timezone.now() + OTP_VALIDITY
    user.two_factor_attempts = 0
    user.save(update_fields=["two_factor_code", "two_factor_expires_at", "two_factor_attempts"])

    try:
        send_mail(
            subject="Your Farmora admin login code",
            message=f"Your Farmora admin login code is {code}. It expires in 10 minutes. "
                    f"If you didn't try to log in, change your password now.",
            from_email=None,
            recipient_list=[user.email],
            fail_silently=False,
        )
    except Exception:
        logger.exception("Failed to send staff login code to %s", user.email)

    challenge = signing.dumps({"uid": str(user.pk)}, salt=CHALLENGE_SALT)
    return challenge, _mask_email(user.email)


def user_id_from_challenge(challenge):
    try:
        data = signing.loads(challenge, salt=CHALLENGE_SALT, max_age=OTP_VALIDITY.total_seconds())
    except signing.BadSignature:
        return None
    return data.get("uid")


@transaction.atomic
def verify_code(user, code):
    user = type(user).objects.select_for_update().get(pk=user.pk)
    if not user.two_factor_code or not user.two_factor_expires_at:
        return False
    if timezone.now() > user.two_factor_expires_at:
        return False
    if not constant_time_compare(_hash(user, str(code)), user.two_factor_code):
        user.two_factor_attempts += 1
        if user.two_factor_attempts >= MAX_OTP_ATTEMPTS:
            user.two_factor_code = None
            user.two_factor_expires_at = None
        user.save(update_fields=["two_factor_attempts", "two_factor_code", "two_factor_expires_at"])
        return False

    user.two_factor_code = None
    user.two_factor_expires_at = None
    user.save(update_fields=["two_factor_code", "two_factor_expires_at"])
    return True
