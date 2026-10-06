from rest_framework import serializers

from listings.serializers import ListingListSerializer
from .models import BuyerPreference


class BuyerPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = BuyerPreference
        fields = ["budget_min", "budget_max", "family_size", "purpose", "preferred_animal_type", "preferred_location", "updated_at"]
        read_only_fields = ["updated_at"]


class RecommendationSerializer(serializers.Serializer):
    """Wraps a listing (reusing the existing list serializer so search-
    results and recommendation cards render identically on the frontend)
    with the recommendation-specific score/reason/transparency fields."""

    listing = serializers.SerializerMethodField()
    score = serializers.FloatField()
    reason = serializers.CharField(allow_null=True)
    is_collaborative_active = serializers.BooleanField()

    def get_listing(self, obj):
        return ListingListSerializer(obj["listing"], context=self.context).data
