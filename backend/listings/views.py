from django.db.models import Count, Q
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import generics, permissions, filters
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Listing
from .filters import ListingFilter
from .serializers import ListingListSerializer, ListingDetailSerializer, ListingCreateSerializer


class IsOwnerOrReadOnly(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.seller == request.user


class IsAdminUser(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


class ListingListCreateView(generics.ListCreateAPIView):
    queryset = Listing.objects.filter(status=Listing.Status.ACTIVE).prefetch_related("images")
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = ListingFilter
    search_fields = ["title", "breed", "description"]
    ordering_fields = ["starting_price", "auction_deadline", "created_at", "seller__rating_average"]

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

        if user.is_authenticated:
            if user.is_staff:
                return base
            # Owners can always see/manage their own listing regardless of
            # review status; everyone else only sees listings once approved.
            return base.filter(Q(status=Listing.Status.ACTIVE) | Q(seller=user))

        return base.filter(status=Listing.Status.ACTIVE)

    def destroy(self, request, *args, **kwargs):
        listing = self.get_object()
        if not listing.can_be_modified:
            return Response(
                {"detail": "This listing can no longer be deleted — it either has bids or is no longer active."},
                status=400,
            )
        return super().destroy(request, *args, **kwargs)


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
            listing.status = Listing.Status.ACTIVE
        elif action == "reject":
            listing.status = Listing.Status.REJECTED
        else:
            return Response({"detail": "action must be 'approve' or 'reject'."}, status=400)

        listing.save(update_fields=["status"])
        return Response(ListingDetailSerializer(listing, context={"request": request}).data)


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
