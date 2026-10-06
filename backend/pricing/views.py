from rest_framework import generics, permissions
from rest_framework.exceptions import NotFound

from .models import PricePrediction
from .serializers import PricePredictionSerializer


class ListingPricePredictionView(generics.RetrieveAPIView):
    """
    GET /api/pricing/listings/<uuid:pk>/  — the latest price prediction
    for a listing, with the feature snapshot that produced it. Public
    (AllowAny) for the same reason the listing detail page itself is
    public: the predicted range is buyer-facing information, same as any
    other field on the listing.
    """

    serializer_class = PricePredictionSerializer
    permission_classes = [permissions.AllowAny]
    lookup_url_kwarg = "listing_id"

    def get_object(self):
        prediction = (
            PricePrediction.objects.filter(listing_id=self.kwargs["listing_id"])
            .order_by("-created_at")
            .first()
        )
        if prediction is None:
            raise NotFound("No price prediction exists for this listing yet.")
        return prediction
