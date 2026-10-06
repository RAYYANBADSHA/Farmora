"""
Creating and fulfilling payments.

Everything that mutates a Payment lives here rather than in views, for
one reason: the callback endpoint and the mock endpoint and (later) a
reconciliation job all need identical behaviour, and the moment that
logic sits in a view it exists in only one of those three places.
"""

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from notifications.models import Notification
from notifications.services import notify

from .models import FeaturedPlacement, Payment


def start_featured_payment(*, user, listing, tier, provider_name):
    """
    Seller pays to promote their own listing. Price comes from the tier
    table, never from the request — a client-supplied amount is a client
    -supplied discount.
    """
    config = FeaturedPlacement.TIERS[tier]
    amount = config["price"]

    return Payment.objects.create(
        payer=user,
        purpose=Payment.Purpose.FEATURED_LISTING,
        amount=amount,
        # Promotion revenue is entirely the platform's; nobody is owed a payout.
        platform_fee=amount,
        payee_amount=Decimal("0.00"),
        payee=None,
        provider=provider_name,
        reference=Payment.new_reference(),
        listing=listing,
        metadata={"tier": tier},
    )


def start_consultation_payment(*, user, appointment, provider_name, commission_rate):
    """
    Patient pays the vet's consultation fee. The platform keeps a
    commission and the remainder is recorded as owed to the vet — the
    marketplace model Vetster uses, where the platform takes a cut from
    each consultation and the vet receives the rest after fees.

    Recording the split at payment time (not at payout time) matters: the
    commission rate can change, and a vet's earnings statement must
    reflect the rate that applied on the day they were consulted.
    """
    fee = appointment.consultation_fee
    platform_fee = (fee * commission_rate).quantize(Decimal("0.01"))

    return Payment.objects.create(
        payer=user,
        purpose=Payment.Purpose.VET_CONSULTATION,
        amount=fee,
        platform_fee=platform_fee,
        payee_amount=fee - platform_fee,
        payee=appointment.vet,
        provider=provider_name,
        reference=Payment.new_reference(),
        appointment=appointment,
    )


@transaction.atomic
def settle_payment(payment, *, succeeded, raw_response, failure_reason=""):
    """
    Apply a gateway result. Idempotent by design.

    Gateways retry callbacks, users refresh the return page, and a browser
    can deliver the same POST twice on a flaky connection. If this were
    not idempotent, a seller could get two featured windows for one
    payment — so the first thing it does is refuse to re-settle a payment
    that already reached a terminal state.

    Returns True if this call is the one that settled it.
    """
    locked = Payment.objects.select_for_update().get(pk=payment.pk)

    if locked.status in (Payment.Status.SUCCEEDED, Payment.Status.FAILED):
        return False

    locked.provider_response = raw_response

    if not succeeded:
        locked.status = Payment.Status.FAILED
        locked.failure_reason = failure_reason[:255]
        locked.save(update_fields=["status", "failure_reason", "provider_response"])
        return True

    locked.status = Payment.Status.SUCCEEDED
    locked.paid_at = timezone.now()
    locked.save(update_fields=["status", "paid_at", "provider_response"])

    _fulfil(locked)
    return True


def _fulfil(payment):
    """The one place that knows what each purpose actually buys."""
    if payment.purpose == Payment.Purpose.FEATURED_LISTING:
        _fulfil_featured(payment)
    elif payment.purpose == Payment.Purpose.VET_CONSULTATION:
        _fulfil_consultation(payment)


def _fulfil_featured(payment):
    tier = payment.metadata.get("tier") or _tier_for_amount(payment.amount)
    config = FeaturedPlacement.TIERS[tier]

    listing = payment.listing
    now = timezone.now()

    # Stacking rule: if the listing is already featured, a new purchase
    # extends the existing window rather than overwriting it. Overwriting
    # would silently delete time the seller already paid for, which is the
    # kind of bug that costs a marketplace its sellers.
    start = listing.featured_until if (listing.featured_until and listing.featured_until > now) else now
    ends = start + timedelta(days=config["days"])

    FeaturedPlacement.objects.create(
        listing=listing,
        payment=payment,
        tier=tier,
        starts_at=start,
        ends_at=ends,
    )

    listing.featured_until = ends
    listing.save(update_fields=["featured_until"])

    notify(
        user=payment.payer,
        notification_type=Notification.Type.LISTING_FEATURED,
        message=f"'{listing.title}' is now featured until {ends:%d %b %Y}.",
        related_listing_id=listing.id,
    )


def _fulfil_consultation(payment):
    appointment = payment.appointment
    appointment.payment_status = appointment.PaymentStatus.PAID
    appointment.save(update_fields=["payment_status"])

    notify(
        user=appointment.vet,
        notification_type=Notification.Type.PAYMENT_RECEIVED,
        message=(
            f"Consultation fee paid for your appointment with "
            f"{appointment.patient.public_name} on {appointment.slot.date:%d %b}."
        ),
    )
    notify(
        user=payment.payer,
        notification_type=Notification.Type.PAYMENT_RECEIVED,
        message=f"Payment received. Your consultation is confirmed for {appointment.scheduled_at}.",
    )


def _tier_for_amount(amount):
    """
    Fallback used only when a callback arrives without the tier we stashed
    on the payment (shouldn't happen, but a gateway that drops a custom
    field should not lose a seller their promotion). Prices are distinct
    per tier, so the amount identifies it unambiguously.
    """
    for tier, config in FeaturedPlacement.TIERS.items():
        if config["price"] == amount:
            return tier
    return FeaturedPlacement.Tier.BASIC


# ---------------------------------------------------------------------------
# Refunds and vet payouts
# ---------------------------------------------------------------------------

def request_consultation_refund(appointment, reason):
    """Marks a paid consultation's payment as owed back to the patient.
    Returns the payment, or None if nothing was paid. The money itself is
    returned through the gateway's merchant portal (hosted checkout has
    no refund API to call), after which an admin calls mark_refunded."""
    payment = (
        Payment.objects.select_for_update()
        .filter(appointment=appointment, purpose=Payment.Purpose.VET_CONSULTATION, status=Payment.Status.SUCCEEDED)
        .first()
    )
    if payment is None:
        return None
    payment.status = Payment.Status.REFUND_PENDING
    payment.refund_reason = reason[:255]
    payment.save(update_fields=["status", "refund_reason"])

    appointment.payment_status = appointment.PaymentStatus.REFUND_PENDING
    appointment.save(update_fields=["payment_status"])
    notify(
        user=payment.payer,
        notification_type=Notification.Type.PAYMENT_RECEIVED,
        message=f"A refund of Rs. {payment.amount:,.0f} for your cancelled consultation is being processed.",
    )
    return payment


@transaction.atomic
def mark_refunded(payment, *, reference):
    locked = Payment.objects.select_for_update().get(pk=payment.pk)
    if locked.status != Payment.Status.REFUND_PENDING:
        raise ValueError("Only a payment with a pending refund can be marked refunded.")
    locked.status = Payment.Status.REFUNDED
    locked.refund_reference = reference[:64]
    locked.refunded_at = timezone.now()
    locked.save(update_fields=["status", "refund_reference", "refunded_at"])

    if locked.appointment_id:
        appointment = locked.appointment
        appointment.payment_status = appointment.PaymentStatus.REFUNDED
        appointment.save(update_fields=["payment_status"])
    notify(
        user=locked.payer,
        notification_type=Notification.Type.PAYMENT_RECEIVED,
        message=f"Your refund of Rs. {locked.amount:,.0f} has been sent (ref {locked.refund_reference}).",
    )
    return locked


def vet_balance(vet):
    """(earned, paid_out, owed) for a vet. Earned counts only settled
    consultation payments — a refunded consultation earns nothing."""
    from django.db.models import Sum

    from .models import VetPayout

    zero = Decimal("0.00")
    earned = Payment.objects.filter(payee=vet, status=Payment.Status.SUCCEEDED).aggregate(
        total=Sum("payee_amount")
    )["total"] or zero
    paid_out = VetPayout.objects.filter(vet=vet).aggregate(total=Sum("amount"))["total"] or zero
    return earned, paid_out, earned - paid_out
