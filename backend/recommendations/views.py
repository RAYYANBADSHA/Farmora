from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from listings.models import Listing
from .models import BuyerPreference, ListingView
from .recommender import get_recommendations
from .serializers import BuyerPreferenceSerializer, RecommendationSerializer


class RecommendationListView(APIView):
    """GET /api/recommendations/  — top-N personalized listings for the
    homepage/dashboard, per scope 6.5 and 6.2 ("Display AI-recommended
    listings prominently on the homepage")."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        limit = int(request.query_params.get("limit", 10))
        recommendations = get_recommendations(request.user, limit=limit)
        serializer = RecommendationSerializer(recommendations, many=True, context={"request": request})
        return Response(serializer.data)


class BuyerPreferenceView(APIView):
    """GET/PUT /api/recommendations/preferences/ — the onboarding
    preference form scope 6.5 names as the cold-start solution."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        prefs, _ = BuyerPreference.objects.get_or_create(user=request.user)
        return Response(BuyerPreferenceSerializer(prefs).data)

    def put(self, request):
        prefs, _ = BuyerPreference.objects.get_or_create(user=request.user)
        serializer = BuyerPreferenceSerializer(prefs, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class TrackListingViewView(APIView):
    """POST /api/recommendations/track-view/<uuid:listing_id>/ — called
    once from the frontend when a buyer opens a listing detail page,
    feeding the "browsing history" signal content-based filtering uses.
    Silently no-ops for a seller viewing their own listing (not a
    meaningful buyer-interest signal) and is intentionally fire-and-
    forget from the frontend's perspective — never blocks or errors
    the page load if it fails."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, listing_id):
        listing = generics.get_object_or_404(Listing.objects.only("id", "seller_id"), pk=listing_id)
        if listing.seller_id == request.user.id:
            return Response(status=status.HTTP_204_NO_CONTENT)

        ListingView.objects.update_or_create(user=request.user, listing_id=listing_id)
        return Response(status=status.HTTP_204_NO_CONTENT)
