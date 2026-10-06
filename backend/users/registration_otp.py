import logging
import secrets
from datetime import timedelta

from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from .sms import get_sms_provider

logger = logging.getLogger(__name__)

OTP_LENGTH = 6
OTP_VALIDITY = timedelta(minutes=10)
OTP_RESEND_COOLDOWN = timedelta(seconds=30)
# After this many wrong guesses the code is burned and a new one must be
# requested — 5 guesses out of 1,000,000 is a 0.0005% chance per code.
MAX_OTP_ATTEMPTS = 5


def _generate_code():
    # secrets, not random: random's Mersenne Twister output is predictable
    # from earlier outputs, which is the one property a login code can't have.
    return f"{secrets.randbelow(10 ** OTP_LENGTH):0{OTP_LENGTH}d}"


def _hash_code(user, code):
    # Keyed with SECRET_KEY and bound to the user, so the stored value is
    # useless without the server key and can't be replayed on another account.
    return salted_hmac("users.registration_otp", f"{user.pk}:{code}", algorithm="sha256").hexdigest()


def channel_for(user):
    """Phone if they gave one at signup (SMS feels more native for a phone
    number they just typed in), otherwise email, which is always required."""
    return "phone" if user.phone_number else "email"


def send_registration_otp(user):
    """
    Generates a fresh code, stores it (overwriting any unexpired previous
    one — only the latest code is ever valid), and sends it over whichever
    channel the account uses. Returns the channel used and a masked version
    of the destination, safe to put in an API response.
    """
    channel = channel_for(user)
    code = _generate_code()

    user.registration_otp_code = _hash_code(user, code)
    user.registration_otp_expires_at = timezone.now() + OTP_VALIDITY
    user.registration_otp_channel = channel
    user.registration_otp_attempts = 0
    user.save(update_fields=[
        "registration_otp_code", "registration_otp_expires_at", "registration_otp_channel",
        "registration_otp_attempts",
    ])

    message = f"Your Farmora verification code is {code}. It expires in 10 minutes."

    if channel == "phone":
        get_sms_provider().send(user.phone_number, message)
        destination = _mask_phone(user.phone_number)
    else:
        try:
            send_mail(
                subject="Verify your Farmora account",
                message=message,
                from_email=None,
                recipient_list=[user.email],
                fail_silently=False,
            )
        except Exception:
            # Matches notifications/signals.py's stance: log and continue
            # rather than 500 the whole registration request over SMTP
            # being unreachable. The user can still hit "resend code".
            logger.exception("Failed to send registration OTP email to %s", user.email)
        destination = _mask_email(user.email)

    return channel, destination


@transaction.atomic
def verify_registration_otp(user, code):
    """Returns True and marks the channel verified if `code` matches and
    hasn't expired; False otherwise. Clears the code on success so it
    can't be reused, and burns it after MAX_OTP_ATTEMPTS wrong guesses."""
    # Row lock: parallel guesses must each see the previous one's attempt
    # count, or the cap could be bypassed by firing them all at once.
    user = type(user).objects.select_for_update().get(pk=user.pk)

    if not user.registration_otp_code or not user.registration_otp_expires_at:
        return False
    if timezone.now() > user.registration_otp_expires_at:
        return False
    if not constant_time_compare(_hash_code(user, str(code)), user.registration_otp_code):
        user.registration_otp_attempts += 1
        if user.registration_otp_attempts >= MAX_OTP_ATTEMPTS:
            user.registration_otp_code = None
            user.registration_otp_expires_at = None
        user.save(update_fields=["registration_otp_attempts", "registration_otp_code", "registration_otp_expires_at"])
        return False

    if user.registration_otp_channel == "phone":
        user.phone_verified = True
    else:
        user.email_verified = True
    user.registration_otp_code = None
    user.registration_otp_expires_at = None
    user.save(update_fields=["phone_verified", "email_verified", "registration_otp_code", "registration_otp_expires_at"])
    return True


def _mask_email(email):
    try:
        local, domain = email.split("@", 1)
    except ValueError:
        return email
    visible = local[:2]
    return f"{visible}{'*' * max(len(local) - 2, 1)}@{domain}"


def _mask_phone(phone):
    if len(phone) <= 4:
        return phone
    return f"{'*' * (len(phone) - 4)}{phone[-4:]}"
