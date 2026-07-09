from rest_framework import serializers

from .models import Listing, ListingImage


class ListingImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ListingImage
        fields = ["id", "image", "is_primary", "uploaded_at"]


class ListingListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for browse/search result grids."""
    primary_image = serializers.SerializerMethodField()
    seller_username = serializers.CharField(source="seller.username", read_only=True)
    seller_rating = serializers.DecimalField(source="seller.rating_average", max_digits=3, decimal_places=2, read_only=True)

    class Meta:
        model = Listing
        fields = [
            "id", "title", "animal_type", "breed", "purpose", "listing_mode",
            "starting_price", "auction_deadline", "location", "status",
            "health_status", "predicted_price_min", "predicted_price_max",
            "primary_image", "seller_username", "seller_rating", "created_at",
        ]

    def get_primary_image(self, obj):
        primary = obj.images.filter(is_primary=True).first() or obj.images.first()
        if primary:
            request = self.context.get("request")
            url = primary.image.url
            return request.build_absolute_uri(url) if request else url
        return None


class ListingDetailSerializer(serializers.ModelSerializer):
    images = ListingImageSerializer(many=True, read_only=True)
    seller_username = serializers.CharField(source="seller.username", read_only=True)

    class Meta:
        model = Listing
        fields = "__all__"
        read_only_fields = [
            "id", "seller", "status", "health_status", "health_confidence_score",
            "predicted_price_min", "predicted_price_max", "created_at", "updated_at",
        ]


class ListingCreateSerializer(serializers.ModelSerializer):
    uploaded_images = serializers.ListField(
        child=serializers.ImageField(), write_only=True, required=True
    )

    class Meta:
        model = Listing
        fields = [
            "title", "description", "animal_type", "breed", "age_months", "weight_kg",
            "purpose", "listing_mode", "starting_price", "auction_deadline", "location",
            "uploaded_images",
        ]

    def validate(self, attrs):
        if attrs.get("listing_mode") == Listing.ListingMode.AUCTION and not attrs.get("auction_deadline"):
            raise serializers.ValidationError({"auction_deadline": "Auction deadline is required for auction listings."})
        return attrs

    def create(self, validated_data):
        images = validated_data.pop("uploaded_images")
        seller = self.context["request"].user
        listing = Listing.objects.create(seller=seller, status=Listing.Status.PENDING_REVIEW, **validated_data)

        for i, image in enumerate(images):
            ListingImage.objects.create(listing=listing, image=image, is_primary=(i == 0))

        # NOTE: Phase 2 will hook AI Disease Detection, Diet Recommendation,
        # and Price Prediction here via async tasks (Celery) triggered on creation.
        return listing
