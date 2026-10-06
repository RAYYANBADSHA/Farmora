from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from listings.models import Listing
from vet.models import Appointment
from .models import Review
from .serializers import ReviewCreateSerializer, ReviewReplySerializer, ReviewSerializer


def recompute_seller_rating(user):
    """
    Recomputes from the actual review rows every time, rather than
    incrementing/averaging in place — a few extra reviews per user is
    nowhere near enough volume for this to be a real performance concern,
    and recomputing from source avoids any possibility of the cached
    rating_average/rating_count ever drifting from what the review rows
    actually say.
    """
    stats = Review.objects.filter(reviewee=user).aggregate(avg=Avg("rating"), count=Count("id"))
    user.rating_average = round(stats["avg"] or 0, 2)
    user.rating_count = stats["count"] or 0
    user.save(update_fields=["rating_average", "rating_count"])


class ReviewCreateView(generics.CreateAPIView):
    """POST {listing | appointment, rating, comment}"""
    serializer_class = ReviewCreateSerializer
    permission_classes = [permissions.IsAuthenticated]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        review = serializer.save()
        recompute_seller_rating(review.reviewee)
        return Response(ReviewSerializer(review).data, status=201)


class ReviewReplyView(APIView):
    """POST /api/reviews/<id>/reply/ {reply} — the reviewed person answers,
    once."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        review = get_object_or_404(Review, pk=pk, reviewee=request.user)
        if review.reply:
            return Response({"detail": "You've already replied to this review."}, status=400)
        serializer = ReviewReplySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        review.reply = serializer.validated_data["reply"]
        review.replied_at = timezone.now()
        review.save(update_fields=["reply", "replied_at"])
        return Response(ReviewSerializer(review).data)


class SellerReviewsView(generics.ListAPIView):
    """Public — every review a user has received (as seller, buyer or vet),
    matching spec 6.12's "display seller ratings prominently on their
    profile and listings". ?role=SELLER|BUYER|VET narrows it."""
    serializer_class = ReviewSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        queryset = Review.objects.filter(reviewee_id=self.kwargs["seller_id"]).select_related("reviewer", "listing")
        role = self.request.query_params.get("role")
        if role:
            queryset = queryset.filter(reviewee_role=role)
        return queryset


class PendingReviewsView(APIView):
    """Completed transactions the current user hasn't reviewed yet — sales
    they bought or sold, and consultations they had. Backs the "Leave a
    review" prompts on the account dashboard."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        reviewed_listings = Review.objects.filter(reviewer=user, listing__isnull=False).values_list("listing_id", flat=True)
        reviewed_appointments = Review.objects.filter(reviewer=user, appointment__isnull=False).values_list(
            "appointment_id", flat=True
        )

        sales = (
            Listing.objects.filter(status=Listing.Status.SOLD, winner__isnull=False)
            .filter(Q(winner=user) | Q(seller=user))
            .exclude(id__in=reviewed_listings)
            .select_related("seller", "winner")
        )
        consultations = (
            Appointment.objects.filter(patient=user, status=Appointment.Status.COMPLETED)
            .exclude(id__in=reviewed_appointments)
            .select_related("vet")
        )

        data = []
        for listing in sales:
            bought = listing.winner_id == user.id
            counterpart = listing.seller if bought else listing.winner
            data.append({
                "kind": "listing",
                "listing_id": str(listing.id),
                "listing_title": listing.title,
                "counterpart_id": str(counterpart.id),
                "counterpart_name": counterpart.public_name,
                "reviewee_role": "SELLER" if bought else "BUYER",
            })
        for appointment in consultations:
            data.append({
                "kind": "appointment",
                "appointment_id": str(appointment.id),
                "listing_title": f"Consultation on {appointment.slot.date:%d %b %Y}",
                "counterpart_id": str(appointment.vet_id),
                "counterpart_name": appointment.vet.public_name,
                "reviewee_role": "VET",
            })
        return Response(data)


class RecentReviewsView(generics.ListAPIView):
    """GET /api/reviews/recent/ — the latest well-rated, written reviews of
    sellers, for the homepage. These are real reviews from completed sales
    (see Review); none are curated or invented."""
    serializer_class = ReviewSerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None

    def get_queryset(self):
        return (
            Review.objects.filter(rating__gte=4, reviewee_role=Review.RevieweeRole.SELLER, reviewee__is_active=True)
            .exclude(comment="")
            .select_related("reviewer", "reviewee", "listing")[:6]
        )
