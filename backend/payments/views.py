from decimal import Decimal

from django.conf import settings
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.html import escape
from django.views.decorators.csrf import csrf_exempt
from rest_framework import generics, permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import FeaturedPlacement, Payment
from .providers import get_payment_provider
from .serializers import (
    ConsultationPaymentCreateSerializer,
    FeaturedPaymentCreateSerializer,
    FeaturedTierSerializer,
    PaymentSerializer,
    VetEarningsSerializer,
)
from audit.services import record
from notifications.models import Notification
from notifications.services import notify
from .models import VetPayout
from .serializers import AdminPaymentSerializer, VetPayoutSerializer
from .services import (
    mark_refunded,
    vet_balance,
    settle_payment,
    start_consultation_payment,
    start_featured_payment,
)


def _return_url(request):
    return request.build_absolute_uri(reverse("payments:gateway-callback"))


def _checkout_response(payment, request):
    provider = get_payment_provider()
    instruction = provider.build_checkout(payment, _return_url(request))

    payment.status = Payment.Status.PENDING
    payment.save(update_fields=["status"])

    return Response(
        {"payment": PaymentSerializer(payment).data, "checkout": instruction},
        status=status.HTTP_201_CREATED,
    )


class FeaturedTierListView(APIView):
    """Public price card. Unauthenticated so the promotion upsell can be
    shown on a listing page before the seller commits to anything."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        tiers = [
            {
                "tier": tier,
                "label": FeaturedPlacement.Tier(tier).label,
                "price": config["price"],
                "days": config["days"],
            }
            for tier, config in FeaturedPlacement.TIERS.items()
        ]
        return Response(FeaturedTierSerializer(tiers, many=True).data)


class FeaturedCheckoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "payment"

    def post(self, request):
        serializer = FeaturedPaymentCreateSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)

        payment = start_featured_payment(
            user=request.user,
            listing=serializer.validated_data["listing"],
            tier=serializer.validated_data["tier"],
            provider_name=get_payment_provider().name,
        )
        return _checkout_response(payment, request)


class ConsultationCheckoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "payment"

    def post(self, request):
        serializer = ConsultationPaymentCreateSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)

        payment = start_consultation_payment(
            user=request.user,
            appointment=serializer.validated_data["appointment"],
            provider_name=get_payment_provider().name,
            commission_rate=Decimal(str(settings.VET_PLATFORM_COMMISSION_RATE)),
        )
        return _checkout_response(payment, request)


class PaymentHistoryView(generics.ListAPIView):
    """Every payment this user has made. Backs the 'Billing' tab on the
    account dashboard — a real product has a place to go and see what it
    charged you, and an FYP panel will look for exactly that."""

    serializer_class = PaymentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Payment.objects.filter(payer=self.request.user).select_related("listing")


class VetEarningsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        if getattr(request.user, "role", None) != "VET":
            return Response({"detail": "Only veterinarians have an earnings summary."}, status=403)

        aggregate = Payment.objects.filter(
            payee=request.user, status=Payment.Status.SUCCEEDED
        ).aggregate(
            consultations_paid=Count("id"),
            gross=Sum("amount"),
            platform_fees=Sum("platform_fee"),
            net_earned=Sum("payee_amount"),
        )
        zero = Decimal("0.00")
        _, paid_out, owed = vet_balance(request.user)
        return Response(
            VetEarningsSerializer(
                {
                    "consultations_paid": aggregate["consultations_paid"] or 0,
                    "gross": aggregate["gross"] or zero,
                    "platform_fees": aggregate["platform_fees"] or zero,
                    "net_earned": aggregate["net_earned"] or zero,
                    "paid_out": paid_out,
                    "balance_owed": owed,
                }
            ).data
        )


class IsAdminUser(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


class AdminPaymentListView(generics.ListAPIView):
    """GET /api/payments/admin/payments/?status=REFUND_PENDING&purpose=... —
    every payment on the platform, newest first."""
    serializer_class = AdminPaymentSerializer
    permission_classes = [IsAdminUser]

    def get_queryset(self):
        queryset = Payment.objects.select_related("payer", "listing")
        for field in ("status", "purpose"):
            value = self.request.query_params.get(field)
            if value:
                queryset = queryset.filter(**{field: value})
        return queryset


class AdminMarkRefundedView(APIView):
    """POST /api/payments/admin/payments/<id>/refunded/ {reference} — after
    sending the money back through the gateway's merchant portal."""
    permission_classes = [IsAdminUser]

    def post(self, request, pk):
        payment = get_object_or_404(Payment, pk=pk)
        reference = (request.data.get("reference") or "").strip()
        if not reference:
            return Response({"detail": "Enter the gateway's refund transaction ID."}, status=400)
        try:
            payment = mark_refunded(payment, reference=reference)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)
        record(request.user, "payment.refund", payment, {"reference": reference, "amount": str(payment.amount)})
        return Response(AdminPaymentSerializer(payment).data)


class AdminVetBalancesView(APIView):
    """GET /api/payments/admin/payouts/balances/ — what each vet has earned,
    been paid, and is still owed."""
    permission_classes = [IsAdminUser]

    def get(self, request):
        from users.models import User

        vets = User.objects.filter(role="VET", payouts_owed__status=Payment.Status.SUCCEEDED).distinct()
        rows = []
        for vet in vets:
            earned, paid_out, owed = vet_balance(vet)
            rows.append({
                "vet": str(vet.id), "vet_name": vet.public_name, "email": vet.email,
                "earned": str(earned), "paid_out": str(paid_out), "owed": str(owed),
            })
        rows.sort(key=lambda r: Decimal(r["owed"]), reverse=True)
        return Response(rows)


class AdminPayoutListCreateView(generics.ListCreateAPIView):
    """GET: payout history. POST {vet, amount, reference, note}: record a
    transfer made to a vet."""
    serializer_class = VetPayoutSerializer
    permission_classes = [IsAdminUser]

    def get_queryset(self):
        return VetPayout.objects.select_related("vet")

    def perform_create(self, serializer):
        payout = serializer.save(recorded_by=self.request.user)
        record(self.request.user, "payout.create", payout, {"amount": str(payout.amount), "reference": payout.reference})
        notify(
            user=payout.vet,
            notification_type=Notification.Type.PAYMENT_RECEIVED,
            message=f"Farmora sent you Rs. {payout.amount:,.0f} (ref {payout.reference}).",
        )


@csrf_exempt
@api_view(["POST", "GET"])
@permission_classes([permissions.AllowAny])
def gateway_callback(request):
    """
    Where the gateway sends the customer back, carrying the result.

    AllowAny and csrf_exempt are not an oversight: this request originates
    from JazzCash's servers/redirect, not from our frontend, so it carries
    neither our session nor our CSRF token. Authenticity comes from the
    signature check inside the provider — which is why parse_callback must
    return succeeded=False on any verification failure rather than raising
    and leaving the payment in limbo.
    """
    data = request.data if request.method == "POST" else request.query_params
    payload = {key: value for key, value in data.items()}

    provider = get_payment_provider()
    reference, succeeded, reason = provider.parse_callback(payload)

    payment = Payment.objects.filter(reference=reference).first()
    if payment is None:
        # An unknown reference means either a forged callback or a gateway
        # misconfiguration. Neither is something to leak detail about.
        return Response({"detail": "Unknown payment reference."}, status=404)

    settle_payment(
        payment, succeeded=succeeded, raw_response=payload, failure_reason=reason
    )

    # The customer's browser is what is being redirected here, so send it
    # somewhere human rather than returning JSON to a person.
    target = f"{settings.FRONTEND_URL}/billing/result?ref={payment.reference}&status={payment.status}"
    return Response(status=302, headers={"Location": target})


@csrf_exempt
def mock_checkout(request, reference):
    """
    Development-only stand-in for the gateway's hosted page.

    Renders two buttons. This is intentionally a plain Django view with
    inline HTML and not a React route — it represents a page on someone
    else's domain, and building it into the SPA would make the flow look
    more integrated than it really is and hide the redirect boundary that
    the real gateway introduces.
    """
    if not settings.DEBUG:
        return HttpResponse("Mock checkout is disabled.", status=403)

    payment = get_object_or_404(Payment, reference=reference)

    if request.method == "POST":
        approved = request.POST.get("decision") == "APPROVE"
        settle_payment(
            payment,
            succeeded=approved,
            raw_response={"provider": "MOCK", "decision": request.POST.get("decision")},
            failure_reason="" if approved else "Declined in mock checkout",
        )
        payment.refresh_from_db()
        target = (
            f"{settings.FRONTEND_URL}/billing/result"
            f"?ref={payment.reference}&status={payment.status}"
        )
        return HttpResponse(status=302, headers={"Location": target})

    return HttpResponse(f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Mock Gateway</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
 body{{font-family:system-ui,sans-serif;background:#F1EDE1;color:#1F3A3D;
      display:grid;place-items:center;min-height:100vh;margin:0}}
 .card{{background:#FAF8F2;border:1px solid #DAD3C0;border-radius:8px;
        padding:32px;max-width:420px;width:90%}}
 h1{{font-size:18px;margin:0 0 4px}} p{{margin:4px 0;font-size:14px}}
 .amt{{font-size:32px;font-weight:600;margin:16px 0}}
 button{{padding:10px 18px;border-radius:6px;border:1px solid #DAD3C0;
         font-size:14px;cursor:pointer;margin-right:8px}}
 .go{{background:#C98A2B;color:#fff;border-color:#C98A2B}}
 .warn{{margin-top:20px;font-size:12px;color:#A63D30}}
</style></head><body>
<div class="card">
  <h1>Mock Payment Gateway</h1>
  <p>{escape(payment.get_purpose_display())}</p>
  <div class="amt">Rs. {payment.amount:,.0f}</div>
  <p>Ref: {escape(payment.reference)}</p>
  <form method="post" style="margin-top:20px">
    <button class="go" name="decision" value="APPROVE" type="submit">Approve payment</button>
    <button name="decision" value="DECLINE" type="submit">Decline</button>
  </form>
  <p class="warn">Development only. Set PAYMENT_PROVIDER=JAZZCASH to use the real gateway.</p>
</div></body></html>""")


class AdminRevenueView(APIView):
    """GET /api/payments/admin/revenue/ — what the platform has earned.

    Platform revenue = featured-listing payments (all of it is ours) +
    the commission share of consultation fees. Refunded consultations
    earn nothing. Also: money owed out (pending refunds, vet balances),
    and a 6-month breakdown for the trend chart."""
    permission_classes = [IsAdminUser]

    def get(self, request):
        from datetime import timedelta

        from django.db.models.functions import TruncMonth
        from django.utils import timezone

        settled = Payment.objects.filter(status=Payment.Status.SUCCEEDED)
        zero = Decimal("0.00")

        def total(queryset, field="platform_fee"):
            return queryset.aggregate(t=Sum(field))["t"] or zero

        featured = settled.filter(purpose=Payment.Purpose.FEATURED_LISTING)
        consultations = settled.filter(purpose=Payment.Purpose.VET_CONSULTATION)
        pending_refunds = Payment.objects.filter(status=Payment.Status.REFUND_PENDING)

        since = (timezone.now() - timedelta(days=183)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        monthly = (
            settled.filter(paid_at__gte=since)
            .annotate(month=TruncMonth("paid_at"))
            .values("month", "purpose")
            .annotate(revenue=Sum("platform_fee"), count=Count("id"))
            .order_by("month")
        )
        months = {}
        for row in monthly:
            key = row["month"].strftime("%Y-%m")
            entry = months.setdefault(key, {"month": key, "featured": "0.00", "commission": "0.00", "payments": 0})
            bucket = "featured" if row["purpose"] == Payment.Purpose.FEATURED_LISTING else "commission"
            entry[bucket] = str(row["revenue"] or zero)
            entry["payments"] += row["count"]

        from .models import VetPayout
        vet_earned = total(consultations, "payee_amount")
        vet_paid = VetPayout.objects.aggregate(t=Sum("amount"))["t"] or zero

        return Response({
            "platform_revenue": str(total(featured) + total(consultations)),
            "featured_revenue": str(total(featured)),
            "featured_count": featured.count(),
            "consultation_commission": str(total(consultations)),
            "consultation_count": consultations.count(),
            "consultation_gross": str(total(consultations, "amount")),
            "pending_refunds_count": pending_refunds.count(),
            "pending_refunds_amount": str(total(pending_refunds, "amount")),
            "vet_balances_owed": str(vet_earned - vet_paid),
            "monthly": list(months.values()),
        })
