from django.db.models import Avg, Count
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from listings.models import Listing
from .models import Review
from .serializers import ReviewSerializer, ReviewCreateSerializer


def recompute_seller_rating(seller):
    """
    Recomputes from the actual review rows every time, rather than
    incrementing/averaging in place — a few extra reviews per seller is
    nowhere near enough volume for this to be a real performance concern,
    and recomputing from source avoids any possibility of the cached
    rating_average/rating_count ever drifting from what the review rows
    actually say.
    """
    stats = Review.objects.filter(reviewee=seller).aggregate(avg=Avg("rating"), count=Count("id"))
    seller.rating_average = round(stats["avg"] or 0, 2)
    seller.rating_count = stats["count"] or 0
    seller.save(update_fields=["rating_average", "rating_count"])


class ReviewCreateView(generics.CreateAPIView):
    serializer_class = ReviewCreateSerializer
    permission_classes = [permissions.IsAuthenticated]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        review = serializer.save()
        recompute_seller_rating(review.reviewee)
        return Response(ReviewSerializer(review).data, status=201)


class SellerReviewsView(generics.ListAPIView):
    """Public — anyone can see a seller's reviews, matching spec 6.12's
    "display seller ratings prominently on their profile and listings"."""
    serializer_class = ReviewSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        return Review.objects.filter(reviewee_id=self.kwargs["seller_id"]).select_related("reviewer")


class PendingReviewsView(APIView):
    """Won auctions the current user hasn't reviewed yet — backs a
    "Leave a Review" prompt on the Buyer Dashboard."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        reviewed_listing_ids = Review.objects.filter(reviewer=request.user).values_list("listing_id", flat=True)
        pending = Listing.objects.filter(
            winner=request.user, status=Listing.Status.SOLD
        ).exclude(id__in=reviewed_listing_ids).select_related("seller")

        data = [
            {
                "listing_id": str(listing.id),
                "listing_title": listing.title,
                "seller_id": str(listing.seller_id),
                "seller_username": listing.seller.username,
            }
            for listing in pending
        ]
        return Response(data)
