"""
Payment provider abstraction — same shape as vet/video.py and
disease_detection/classifier.py, for the same reason: the thing behind
the interface is an external service we do not control, and every part
of the app above this file should be able to ignore which one is wired.

Two providers ship:

  MockProvider     — default. No credentials, no network. Renders a local
                     confirmation page that lets you approve or decline
                     the payment by hand. This exists so the whole
                     payment flow is demonstrable on a laptop with no
                     internet, which is the situation you will actually
                     be in during an FYP demo. It is refused outright
                     when DEBUG is False.

  JazzCashProvider — real hosted checkout. JazzCash lets merchants
                     self-register for free sandbox credentials, so this
                     can be tested end to end before any company exists.

Easypaisa follows the same hosted-redirect shape and slots in as a third
class implementing this interface; it is not written here because writing
an untested signature routine for a gateway you have no credentials for
produces code that looks finished and silently is not.

IMPORTANT — verify the field list against the live sandbox docs before
you go to production. Gateway specs change and this was written against
the published hosted-checkout contract, not against a live account. The
signing routine below is the part to check first.
"""

import hashlib
import hmac
from datetime import timedelta

from django.conf import settings
from django.urls import reverse
from django.utils import timezone


class PaymentProvider:
    name = None

    def build_checkout(self, payment, return_url):
        """
        Returns the instruction the browser needs to reach the gateway:

            {"method": "POST"|"REDIRECT", "url": str, "fields": {...}}

        The frontend auto-submits a hidden form for POST, or does a plain
        location assignment for REDIRECT. Never returns HTML — keeping
        markup out of the backend is what lets the same endpoint serve a
        web app and, later, a mobile app.
        """
        raise NotImplementedError

    def parse_callback(self, data):
        """
        Returns (reference, succeeded: bool, failure_reason: str).

        Must verify the payload's signature and return succeeded=False on
        any verification failure. A callback that cannot be verified is
        indistinguishable from a forged one, and a forged callback here
        means free featured listings.
        """
        raise NotImplementedError


class MockProvider(PaymentProvider):
    name = "MOCK"

    def build_checkout(self, payment, return_url):
        if not settings.DEBUG:
            raise RuntimeError(
                "MockProvider refused: DEBUG is False. Set PAYMENT_PROVIDER to a "
                "real gateway before running with DEBUG=False."
            )
        return {
            "method": "REDIRECT",
            "url": reverse("payments:mock-checkout", args=[payment.reference]),
            "fields": {},
            "is_mock": True,
        }

    def parse_callback(self, data):
        reference = data.get("reference", "")
        if not settings.DEBUG:
            # Mock callbacks carry no signature — outside development, an
            # unsigned "APPROVE" is indistinguishable from a forged one.
            return reference, False, "Mock payments are disabled"
        approved = str(data.get("decision", "")).upper() == "APPROVE"
        return reference, approved, "" if approved else "Declined in mock checkout"


class JazzCashProvider(PaymentProvider):
    """
    Hosted checkout: we POST a signed field set to JazzCash, the customer
    completes wallet PIN / OTP on their page, and JazzCash POSTs the result
    back to our return URL.

    We never see card or wallet credentials, which is the entire point of
    choosing hosted checkout over direct integration for a student project
    that will not pass a PCI audit.
    """

    name = "JAZZCASH"

    # JazzCash signs with HMAC-SHA256 over every non-empty pp_* / ppmpf_*
    # field, sorted by key, joined with "&", prefixed by the integrity salt.
    # Both directions use the same routine, which is why verification below
    # can reuse it rather than reimplementing a near-copy that drifts.
    SIGNED_PREFIXES = ("pp_", "ppmpf_")

    def _config(self):
        missing = [
            key for key in ("JAZZCASH_MERCHANT_ID", "JAZZCASH_PASSWORD", "JAZZCASH_HASH_KEY")
            if not getattr(settings, key, "")
        ]
        if missing:
            raise RuntimeError(
                f"JazzCash is selected as PAYMENT_PROVIDER but {', '.join(missing)} "
                f"is unset. Register for free sandbox credentials at "
                f"sandbox.jazzcash.com.pk and put them in backend/.env."
            )
        return (
            settings.JAZZCASH_MERCHANT_ID,
            settings.JAZZCASH_PASSWORD,
            settings.JAZZCASH_HASH_KEY,
        )

    def _sign(self, fields, hash_key):
        payload = "&".join(
            str(fields[key])
            for key in sorted(fields)
            if key.startswith(self.SIGNED_PREFIXES) and key != "pp_SecureHash" and str(fields[key]) != ""
        )
        message = f"{hash_key}&{payload}"
        return hmac.new(
            hash_key.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
        ).hexdigest().upper()

    def build_checkout(self, payment, return_url):
        merchant_id, password, hash_key = self._config()
        now = timezone.localtime()
        expiry = now + timedelta(hours=settings.JAZZCASH_TXN_EXPIRY_HOURS)

        fields = {
            "pp_Version": "1.1",
            "pp_TxnType": "MWALLET",
            "pp_Language": "EN",
            "pp_MerchantID": merchant_id,
            "pp_SubMerchantID": "",
            "pp_Password": password,
            "pp_BankID": "",
            "pp_ProductID": "",
            "pp_TxnRefNo": payment.reference,
            # Amount is sent in the minor unit (paisa) with no separator.
            # Sending rupees here is the single most common integration bug
            # with this gateway and it fails silently as a 100x undercharge.
            "pp_Amount": str(int(payment.amount * 100)),
            "pp_TxnCurrency": "PKR",
            "pp_TxnDateTime": now.strftime("%Y%m%d%H%M%S"),
            "pp_BillReference": payment.purpose[:20],
            "pp_Description": f"Farmora {payment.get_purpose_display()}"[:100],
            "pp_TxnExpiryDateTime": expiry.strftime("%Y%m%d%H%M%S"),
            "pp_ReturnURL": return_url,
            "ppmpf_1": str(payment.id),
        }
        fields["pp_SecureHash"] = self._sign(fields, hash_key)

        return {
            "method": "POST",
            "url": settings.JAZZCASH_CHECKOUT_URL,
            "fields": fields,
            "is_mock": False,
        }

    def parse_callback(self, data):
        _, _, hash_key = self._config()
        received = str(data.get("pp_SecureHash", "")).upper()
        expected = self._sign(data, hash_key)

        # Constant-time compare: a timing-leaky comparison on a signature
        # is a textbook forgery vector, and the fix costs nothing.
        if not received or not hmac.compare_digest(received, expected):
            return str(data.get("pp_TxnRefNo", "")), False, "Signature verification failed"

        reference = str(data.get("pp_TxnRefNo", ""))
        code = str(data.get("pp_ResponseCode", ""))
        if code == "000":
            return reference, True, ""
        return reference, False, str(data.get("pp_ResponseMessage", f"Gateway code {code}"))[:255]


_PROVIDERS = {
    "MOCK": MockProvider,
    "JAZZCASH": JazzCashProvider,
}


def get_payment_provider():
    key = getattr(settings, "PAYMENT_PROVIDER", "MOCK").upper()
    try:
        return _PROVIDERS[key]()
    except KeyError:
        raise RuntimeError(
            f"Unknown PAYMENT_PROVIDER '{key}'. Available: {', '.join(_PROVIDERS)}"
        )
