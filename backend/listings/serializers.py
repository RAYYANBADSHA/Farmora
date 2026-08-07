from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers

from .models import Listing, ListingImage, ListingVideo


class ListingImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ListingImage
        fields = ["id", "image", "is_primary", "uploaded_at"]


class ListingVideoSerializer(serializers.ModelSerializer):
    class Meta:
        model = ListingVideo
        fields = ["id", "file", "uploaded_at"]


class ListingListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for browse/search result grids."""
    primary_image = serializers.SerializerMethodField()
    seller_username = serializers.CharField(source="seller.username", read_only=True)
    seller_rating = serializers.DecimalField(source="seller.rating_average", max_digits=3, decimal_places=2, read_only=True)
    seller_rating_count = serializers.IntegerField(source="seller.rating_count", read_only=True)
    seller_trust_level = serializers.CharField(source="seller.trust_level", read_only=True)
    seller_cnic_verified = serializers.BooleanField(source="seller.cnic_verified", read_only=True)

    class Meta:
        model = Listing
        fields = [
            "id", "title", "animal_type", "breed", "purpose", "listing_mode",
            "starting_price", "auction_deadline", "location", "status",
            "health_status", "predicted_price_min", "predicted_price_max",
            "primary_image", "seller_username", "seller_rating", "seller_rating_count",
            "seller_trust_level", "seller_cnic_verified", "created_at",
        ]

    def get_primary_image(self, obj):
        # obj.images.all() reads from the prefetch cache set up by the view's
        # prefetch_related("images") — filtering with .filter()/.first() here
        # instead would issue a fresh query per listing and defeat that
        # prefetch entirely (N+1).
        images = list(obj.images.all())
        if not images:
            return None
        primary = next((img for img in images if img.is_primary), images[0])
        request = self.context.get("request")
        url = primary.image.url
        return request.build_absolute_uri(url) if request else url


class ListingDetailSerializer(serializers.ModelSerializer):
    images = ListingImageSerializer(many=True, read_only=True)
    video = ListingVideoSerializer(read_only=True)
    seller_username = serializers.CharField(source="seller.username", read_only=True)
    seller_rating = serializers.DecimalField(source="seller.rating_average", max_digits=3, decimal_places=2, read_only=True)
    seller_rating_count = serializers.IntegerField(source="seller.rating_count", read_only=True)
    seller_trust_level = serializers.CharField(source="seller.trust_level", read_only=True)
    seller_cnic_verified = serializers.BooleanField(source="seller.cnic_verified", read_only=True)
    can_be_modified = serializers.BooleanField(read_only=True)
    has_bids = serializers.BooleanField(read_only=True)

    class Meta:
        model = Listing
        fields = "__all__"
        read_only_fields = [
            "id", "seller", "status", "health_status", "health_confidence_score",
            "predicted_price_min", "predicted_price_max", "created_at", "updated_at",
        ]

    def validate(self, attrs):
        # This check applies to updates (PATCH/PUT) only — creation has no
        # instance yet, so self.instance is None on create and this is skipped.
        if self.instance and not self.instance.can_be_modified:
            raise serializers.ValidationError(
                "This listing can no longer be edited — it either has bids "
                "already placed on it or is no longer active."
            )
        return attrs

    def update(self, instance, validated_data):
        was_active = instance.status == Listing.Status.ACTIVE
        instance = super().update(instance, validated_data)
        # Editing a live, approved listing changes what buyers were shown and
        # bid against (had there been bids — but can_be_modified already
        # blocks edits once bids exist, so this only affects zero-bid active
        # listings). Still, re-queue for review rather than silently letting
        # an edited listing stay live unreviewed.
        if was_active:
            instance.status = Listing.Status.PENDING_REVIEW
            instance.save(update_fields=["status"])
        return instance


class ListingCreateSerializer(serializers.ModelSerializer):
    uploaded_images = serializers.ListField(
        child=serializers.ImageField(), write_only=True, required=True
    )
    uploaded_video = serializers.FileField(write_only=True, required=False)

    class Meta:
        model = Listing
        fields = [
            "title", "description", "animal_type", "breed", "age_months", "weight_kg",
            "purpose", "listing_mode", "starting_price", "auction_deadline", "location",
            "uploaded_images", "uploaded_video",
        ]

    def validate(self, attrs):
        if attrs.get("listing_mode") == Listing.ListingMode.AUCTION and not attrs.get("auction_deadline"):
            raise serializers.ValidationError({"auction_deadline": "Auction deadline is required for auction listings."})
        return attrs

    def create(self, validated_data):
        images = validated_data.pop("uploaded_images")
        video = validated_data.pop("uploaded_video", None)
        seller = self.context["request"].user

        with transaction.atomic():
            # Spec 6.13: "configure automatic approval for trusted sellers".
            # A verified CNIC (reviewed by an admin, see users app) is the
            # trust signal — anyone can claim to be trustworthy, but only a
            # CNIC that's actually been reviewed and approved counts here.
            initial_status = (
                Listing.Status.ACTIVE if seller.cnic_verified else Listing.Status.PENDING_REVIEW
            )
            listing = Listing.objects.create(seller=seller, status=initial_status, **validated_data)

            for i, image in enumerate(images):
                ListingImage.objects.create(listing=listing, image=image, is_primary=(i == 0))

            if video:
                # Model-level validators (file type/size) run automatically on
                # full_clean() — call it explicitly since ListingVideo is
                # created directly here, not through a ModelSerializer.
                # Wrapping the whole thing in transaction.atomic() means an
                # invalid video rolls back the listing + images too, rather
                # than leaving an orphaned, video-less listing behind.
                listing_video = ListingVideo(listing=listing, file=video)
                try:
                    listing_video.full_clean()
                except DjangoValidationError as e:
                    raise serializers.ValidationError({"uploaded_video": e.messages})
                listing_video.save()

        # NOTE: Phase 2 will hook AI Disease Detection, Diet Recommendation,
        # and Price Prediction here via async tasks (Celery) triggered on creation.
        return listing
