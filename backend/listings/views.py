from decimal import Decimal

from django.core.cache import cache
from django.db.models import Case, Count, F, IntegerField, Max, Q, Value, When
from django.db.models.functions import Now
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import generics, permissions, filters, status
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.services import record
from notifications.models import Notification
from notifications.services import notify
from .models import Listing, ListingWatch
from .filters import ListingFilter
from .serializers import (
    ListingListSerializer,
    ListingDetailSerializer,
    ListingCreateSerializer,
    MarkSoldSerializer,
)

# A viewer counts once per listing per hour — refreshing the page or
# coming back from the gallery shouldn't inflate the number.
VIEW_DEDUP_SECONDS = 60 * 60


class IsOwnerOrReadOnly(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.seller == request.user


class IsAdminUser(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


class ListingListCreateView(generics.ListCreateAPIView):
    # annotate(watch_count=Count("watches")) turns "how many people are
    # watching this listing" from an N+1 (one query per card on a grid of
    # 20+ listings) into one JOIN + GROUP BY on the same query that already
    # fetches the page. WatchMixin.get_watch_count() reads this annotation
    # when present and only falls back to a live count() when it isn't
    # (e.g. a queryset built without this annotation, like MyListingsView).
    #
    # featured_now is what a paid promotion buys: by default, listings with
    # a live featured window sort ahead of everything else. Computed against
    # the database's Now() at query time, so an expired window drops out
    # immediately even if expire_featured_placements hasn't run yet. An
    # explicit ?ordering= (sort by price, deadline...) replaces this, since
    # a buyer who asked for cheapest-first should get exactly that.
    queryset = (
        Listing.objects.filter(status=Listing.Status.ACTIVE)
        .prefetch_related("images")
        .annotate(
            watch_count=Count("watches", distinct=True),
            current_bid_amount=Max("bids__amount"),
            featured_now=Case(
                When(featured_until__gt=Now(), then=Value(1)),
                default=Value(0),
                output_field=IntegerField(),
            ),
        )
    )
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = ListingFilter
    search_fields = ["title", "breed", "description"]
    ordering_fields = ["starting_price", "auction_deadline", "created_at", "seller__rating_average"]
    ordering = ["-featured_now", "-created_at"]

    def get_serializer_class(self):
        return ListingCreateSerializer if self.request.method == "POST" else ListingListSerializer

    def get_permissions(self):
        if self.request.method == "POST":
            return [permissions.IsAuthenticated()]
        return [permissions.AllowAny()]

    def get_queryset(self):
        if self.request.method == "POST":
            return Listing.objects.all()
        return super().get_queryset()

    def create(self, request, *args, **kwargs):
        # ListingCreateSerializer only exposes the fields you submit (no id,
        # no status). Respond with the full detail representation instead so
        # the frontend has the id to redirect to.
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        listing = serializer.save()
        output = ListingDetailSerializer(listing, context=self.get_serializer_context())
        return Response(output.data, status=201)


class ListingDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = ListingDetailSerializer
    permission_classes = [IsOwnerOrReadOnly]

    def get_queryset(self):
        base = Listing.objects.all().prefetch_related("images")
        user = self.request.user

        # Live and sold listings are public (a sold listing is useful
        # history: price reference, seller track record). Pending, rejected,
        # closed and expired ones are only for the seller — and the buyer of
        # a sold one, who needs it to leave a review.
        public = Q(status__in=[Listing.Status.ACTIVE, Listing.Status.SOLD])
        if user.is_authenticated:
            if user.is_staff:
                return base
            return base.filter(public | Q(seller=user) | Q(winner=user))

        return base.filter(public)

    def retrieve(self, request, *args, **kwargs):
        listing = self.get_object()
        if listing.seller_id != getattr(request.user, "id", None):
            viewer = request.user.id if request.user.is_authenticated else request.META.get("REMOTE_ADDR")
            # cache.add only succeeds if the key is new, so it doubles as
            # the "seen in the last hour?" check.
            if cache.add(f"listing-view:{listing.pk}:{viewer}", 1, VIEW_DEDUP_SECONDS):
                Listing.objects.filter(pk=listing.pk).update(view_count=F("view_count") + 1)
                listing.view_count += 1
        return Response(self.get_serializer(listing).data)

    def destroy(self, request, *args, **kwargs):
        listing = self.get_object()
        if not listing.can_be_modified:
            return Response(
                {"detail": "This listing can no longer be deleted — it either has bids or is no longer active."},
                status=400,
            )
        return super().destroy(request, *args, **kwargs)


class ToggleWatchView(APIView):
    """
    POST /api/listings/<uuid:pk>/watch/  — toggle the current user's watch
    state on a listing. Idempotent-ish by design (a second POST un-watches),
    matching the single-button "save"/"heart" pattern buyers already know
    from eBay, Airbnb, etc. — no separate watch/unwatch endpoints to keep
    the frontend button dumb (always POST, read the response to know the
    new state).

    Returns the same {watch_count, is_watching} shape the listing
    serializers expose, so the frontend can patch its local listing object
    directly from this response without a full refetch.
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        listing = generics.get_object_or_404(Listing.objects.only("id"), pk=pk)
        watch, created = ListingWatch.objects.get_or_create(listing=listing, user=request.user)
        if not created:
            watch.delete()

        watch_count = ListingWatch.objects.filter(listing_id=pk).count()
        return Response(
            {"watch_count": watch_count, "is_watching": created},
            status=status.HTTP_200_OK,
        )


class RevealSellerPhoneView(APIView):
    """
    POST /api/listings/<uuid:pk>/reveal-phone/ — returns the seller's phone
    number for this listing.

    This is deliberately a separate, POST-gated endpoint rather than a field
    on the listing detail response: the number should never sit in the page's
    initial JSON where it'd be visible via dev tools before the buyer has
    agreed to anything. The frontend only calls this once the buyer has
    clicked through the safety-tips agreement (mirrors PakWheels' "Show
    Number" flow), so a number is only ever handed out as a deliberate,
    logged action — not baked into every page load.

    Requires login for the same reason "Contact Seller" does: an anonymous,
    unlimited-attempts endpoint would be trivial to scrape.
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        listing = generics.get_object_or_404(
            Listing.objects.select_related("seller").only("id", "seller__phone_number"), pk=pk
        )
        from safety.models import is_blocked_between
        if is_blocked_between(request.user, listing.seller):
            return Response({"detail": "This seller's number isn't available to you."}, status=status.HTTP_403_FORBIDDEN)
        if not listing.seller.phone_number:
            return Response(
                {"detail": "This seller hasn't added a phone number yet."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response({"phone_number": listing.seller.phone_number}, status=status.HTTP_200_OK)


class CloseListingView(APIView):
    """
    Owner-only "close" action — per spec 6.1, sellers can close a listing
    "at any time before a bid is placed". Closing (vs. deleting) keeps the
    record around, which matters for a real marketplace: a vanished listing
    a buyer was looking at is worse UX than one marked closed.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        try:
            listing = Listing.objects.get(pk=pk)
        except Listing.DoesNotExist:
            return Response({"detail": "Listing not found."}, status=404)

        if listing.seller_id != request.user.id:
            return Response({"detail": "Listing not found."}, status=404)

        if not listing.can_be_modified:
            return Response(
                {"detail": "This listing can no longer be closed — it either has bids or is no longer active."},
                status=400,
            )

        listing.status = Listing.Status.CLOSED
        listing.save(update_fields=["status"])
        return Response(ListingDetailSerializer(listing, context={"request": request}).data)


class ModerateListingView(APIView):
    """Staff-only approve/reject action for the Admin Dashboard, so admins
    don't have to leave the app and use raw Django admin for routine
    moderation. Django admin's bulk actions remain available as a fallback."""
    permission_classes = [IsAdminUser]

    def post(self, request, pk):
        try:
            listing = Listing.objects.get(pk=pk)
        except Listing.DoesNotExist:
            return Response({"detail": "Listing not found."}, status=404)

        action = request.data.get("action")
        if action == "approve":
            listing.mark_live()
            listing.rejection_reason = ""
            listing.save(update_fields=["status", "expires_at", "rejection_reason"])
            notify(
                user=listing.seller,
                notification_type=Notification.Type.LISTING_APPROVED,
                message=f"Your listing '{listing.title}' was approved and is now live.",
                related_listing_id=listing.id,
            )
        elif action == "reject":
            reason = (request.data.get("reason") or "").strip()[:500]
            if not reason:
                return Response({"detail": "Give the seller a reason so they can fix the listing."}, status=400)
            listing.status = Listing.Status.REJECTED
            listing.rejection_reason = reason
            listing.save(update_fields=["status", "rejection_reason"])
            notify(
                user=listing.seller,
                notification_type=Notification.Type.LISTING_REJECTED,
                message=f"Your listing '{listing.title}' wasn't approved: {reason}"[:255],
                related_listing_id=listing.id,
            )
        else:
            return Response({"detail": "action must be 'approve' or 'reject'."}, status=400)

        record(request.user, f"listing.{action}", listing, {"reason": listing.rejection_reason})
        return Response(ListingDetailSerializer(listing, context={"request": request}).data)


def _owned_listing(request, pk):
    listing = generics.get_object_or_404(Listing, pk=pk)
    if listing.seller_id != request.user.id:
        from django.http import Http404
        raise Http404
    return listing


class RenewListingView(APIView):
    """POST /api/listings/<id>/renew/ — puts an expired (or about to
    expire) fixed-price listing back up for another LISTING_LIFETIME.
    Content is unchanged, so it doesn't go back through review."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        listing = _owned_listing(request, pk)
        if not listing.can_renew:
            return Response(
                {"detail": "Only fixed-price listings that have expired or expire within 3 days can be renewed."},
                status=400,
            )
        listing.mark_live()
        listing.save(update_fields=["status", "expires_at"])
        return Response(ListingDetailSerializer(listing, context={"request": request}).data)


class BuyerCandidatesView(APIView):
    """GET /api/listings/<id>/buyer-candidates/ — people who messaged the
    seller about this listing: the choices for "who bought it?" when
    marking it sold."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        listing = _owned_listing(request, pk)
        buyers = (
            listing.conversations.select_related("buyer")
            .filter(buyer__is_active=True)
            .order_by("-updated_at")
        )
        return Response([{"id": str(c.buyer_id), "name": c.buyer.public_name} for c in buyers])


class MarkSoldView(APIView):
    """POST /api/listings/<id>/mark-sold/ {buyer?, sold_price?} — the seller
    records that a fixed-price animal sold (payment and handover happen
    offline, as at a mandi). Naming the buyer lets both sides review each
    other; leaving it blank just takes the listing down as sold."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        listing = _owned_listing(request, pk)
        serializer = MarkSoldSerializer(data=request.data, context={"listing": listing})
        serializer.is_valid(raise_exception=True)

        buyer = serializer.validated_data.get("buyer")
        listing.status = Listing.Status.SOLD
        listing.winner = buyer
        listing.sold_price = serializer.validated_data.get("sold_price")
        listing.sold_at = timezone.now()
        listing.save(update_fields=["status", "winner", "sold_price", "sold_at"])

        if buyer:
            notify(
                user=buyer,
                notification_type=Notification.Type.LISTING_SOLD_TO_YOU,
                message=f"{listing.seller.public_name} marked '{listing.title}' as sold to you. Leave a review!"[:255],
                related_listing_id=listing.id,
            )
        return Response(ListingDetailSerializer(listing, context={"request": request}).data)


class SimilarListingsView(generics.ListAPIView):
    """GET /api/listings/<id>/similar/ — up to 6 live listings of the same
    animal, nearest in price, same city first. Keeps a buyer browsing when
    the animal they opened isn't quite right."""
    serializer_class = ListingListSerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None

    def get_queryset(self):
        listing = generics.get_object_or_404(Listing, pk=self.kwargs["pk"])
        price = listing.starting_price
        return (
            Listing.objects.filter(status=Listing.Status.ACTIVE, animal_type=listing.animal_type)
            .exclude(pk=listing.pk)
            .filter(starting_price__gte=price * Decimal("0.6"), starting_price__lte=price * Decimal("1.4"))
            .prefetch_related("images")
            .annotate(
                current_bid_amount=Max("bids__amount"),
                same_city=Case(When(city=listing.city or "-", then=Value(1)), default=Value(0), output_field=IntegerField()),
            )
            .order_by("-same_city", "-created_at")[:6]
        )


class MyListingsView(generics.ListAPIView):
    """
    A seller's own listings, in every status (draft, pending, active, sold,
    rejected) — unlike the public list view, which only ever shows ACTIVE.
    Backs the Seller Dashboard.
    """
    serializer_class = ListingListSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ["created_at", "status"]
    ordering = ["-created_at"]

    def get_queryset(self):
        return (
            Listing.objects.filter(seller=self.request.user)
            .prefetch_related("images")
            .select_related("winner")
        )


class AdminListingStatsView(APIView):
    """
    Counts of listings by status, for the Admin Dashboard's overview cards
    and the "needs review" queue. Staff-only.
    """
    permission_classes = [IsAdminUser]

    def get(self, request):
        from datetime import timedelta
        from django.utils import timezone

        counts = Listing.objects.aggregate(
            total=Count("id"),
            pending_review=Count("id", filter=Q(status=Listing.Status.PENDING_REVIEW)),
            active=Count("id", filter=Q(status=Listing.Status.ACTIVE)),
            sold=Count("id", filter=Q(status=Listing.Status.SOLD)),
            closed=Count("id", filter=Q(status=Listing.Status.CLOSED)),
            rejected=Count("id", filter=Q(status=Listing.Status.REJECTED)),
        )
        pending_listings = ListingListSerializer(
            Listing.objects.filter(status=Listing.Status.PENDING_REVIEW)
            .prefetch_related("images")
            .order_by("-created_at")[:20],
            many=True,
            context={"request": request},
        ).data

        # Real trend, computed from actual creation timestamps — matches
        # the "number + trend indicator" pattern real dashboards (Stripe,
        # Shopify) use, rather than a bare static count with no context
        # for whether things are improving or not.
        now = timezone.now()
        week_ago = now - timedelta(days=7)
        two_weeks_ago = now - timedelta(days=14)
        this_week = Listing.objects.filter(created_at__gte=week_ago).count()
        last_week = Listing.objects.filter(created_at__gte=two_weeks_ago, created_at__lt=week_ago).count()

        if last_week > 0:
            change_percent = round(((this_week - last_week) / last_week) * 100, 1)
        elif this_week > 0:
            change_percent = 100.0
        else:
            change_percent = 0.0

        return Response({
            "counts": counts,
            "pending_listings": pending_listings,
            "trend": {
                "new_listings_this_week": this_week,
                "new_listings_last_week": last_week,
                "change_percent": change_percent,
            },
        })


class CityListView(APIView):
    """GET /api/listings/cities/ — the city picker's options, by province."""
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        from .locations import CITIES_BY_PROVINCE, OTHER
        return Response({"provinces": CITIES_BY_PROVINCE, "other": OTHER})


class PublicStatsView(APIView):
    """GET /api/listings/stats/ — live marketplace numbers for the homepage.
    Real counts only; nothing here is a marketing figure. Cached briefly,
    since every homepage visit asks."""
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        from users.models import User

        stats = cache.get("public-stats")
        if stats is None:
            stats = {
                "active_listings": Listing.objects.filter(status=Listing.Status.ACTIVE).count(),
                "verified_sellers": User.objects.filter(cnic_verified=True, is_active=True).count(),
                "animals_sold": Listing.objects.filter(status=Listing.Status.SOLD).count(),
                "verified_vets": User.objects.filter(
                    role=User.Role.VET, pvmc_verified=True, is_active=True, is_suspended=False
                ).count(),
            }
            cache.set("public-stats", stats, 60)
        return Response(stats)
