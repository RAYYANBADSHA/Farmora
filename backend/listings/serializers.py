from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from .images import MAX_IMAGES, MAX_UPLOAD_MB, process_listing_image

from .models import Listing, ListingImage, ListingVideo, ListingWatch


class WatchMixin:
    """
    Shared by both list and detail serializers so 'watch count' and 'am I
    watching' behave identically everywhere a listing is rendered — the
    eBay pattern is only a trust signal if it's consistent, not just present
    on one page and missing on another.

    `watch_count` reads from `.watch_count` when the view has already
    annotated it (avoids N+1 on browse grids); falls back to a live count
    otherwise so this serializer also works standalone (e.g. in tests).
    `is_watching` is per-request-user and always requires one lookup — kept
    cheap via `.only('id')` and skipped entirely for anonymous requests.
    """

    def get_watch_count(self, obj):
        annotated = getattr(obj, "watch_count", None)
        return annotated if annotated is not None else obj.watches.count()

    def get_is_watching(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return False
        return obj.watches.filter(user_id=user.id).only("id").exists()


class ListingValidationMixin:
    """Sanity limits shared by create and edit. Wide enough for any real
    animal, tight enough to stop a mistyped extra zero or a negative price
    from reaching buyers."""

    MIN_PRICE = Decimal("500")
    MAX_PRICE = Decimal("100000000")
    MIN_AUCTION_LEAD = timedelta(hours=1)
    MAX_AUCTION_LENGTH = timedelta(days=30)

    def validate_title(self, value):
        if len(value.strip()) < 5:
            raise serializers.ValidationError("Give the listing a title of at least 5 characters.")
        return value.strip()

    def validate_description(self, value):
        value = (value or "").strip()
        if len(value) > 2000:
            raise serializers.ValidationError("Description must be 2,000 characters or less.")
        return value

    def validate_breed(self, value):
        value = " ".join((value or "").split())
        if value and (len(value) < 2 or not any(c.isalpha() for c in value)):
            raise serializers.ValidationError("Enter a real breed name, or leave it blank.")
        return value

    def validate_location(self, value):
        value = " ".join((value or "").split())
        if len(value) < 2 or not any(c.isalpha() for c in value):
            raise serializers.ValidationError("Enter the area or village where the animal is.")
        return value

    def validate_starting_price(self, value):
        if not self.MIN_PRICE <= value <= self.MAX_PRICE:
            raise serializers.ValidationError(
                f"Price must be between Rs. {self.MIN_PRICE:,.0f} and Rs. {self.MAX_PRICE:,.0f}."
            )
        return value

    def validate_age_months(self, value):
        if value > 360:
            raise serializers.ValidationError("Age must be 360 months (30 years) or less.")
        return value

    def validate_weight_kg(self, value):
        if not Decimal("1") <= value <= Decimal("2000"):
            raise serializers.ValidationError("Weight must be between 1 and 2,000 kg.")
        return value

    def validate_auction_deadline(self, value):
        if value is None:
            return value
        unchanged = self.instance is not None and self.instance.auction_deadline == value
        if unchanged:
            return value
        now = timezone.now()
        if value < now + self.MIN_AUCTION_LEAD:
            raise serializers.ValidationError("The auction must end at least 1 hour from now.")
        if value > now + self.MAX_AUCTION_LENGTH:
            raise serializers.ValidationError("Auctions can run for at most 30 days.")
        return value


def _current_bid(obj):
    """Highest bid — from the view's annotation when present (no extra
    query per card), else a live lookup."""
    if obj.listing_mode != Listing.ListingMode.AUCTION:
        return None
    if hasattr(obj, "current_bid_amount"):
        return obj.current_bid_amount
    top = obj.bids.order_by("-amount").first()
    return top.amount if top else None


class ReserveMixin:
    """Buyers see whether an auction has a reserve and whether bidding has
    reached it — never the amount itself (see Listing.reserve_price)."""

    def get_has_reserve(self, obj):
        return obj.listing_mode == Listing.ListingMode.AUCTION and obj.reserve_price is not None

    def get_reserve_met(self, obj):
        if not self.get_has_reserve(obj):
            return None
        current = _current_bid(obj)
        return current is not None and current >= obj.reserve_price


class ListingImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ListingImage
        fields = ["id", "image", "thumbnail", "is_primary", "uploaded_at"]


class ListingVideoSerializer(serializers.ModelSerializer):
    class Meta:
        model = ListingVideo
        fields = ["id", "file", "uploaded_at"]


class ListingListSerializer(ReserveMixin, WatchMixin, serializers.ModelSerializer):
    """Lightweight serializer for browse/search result grids."""
    primary_image = serializers.SerializerMethodField()
    seller_name = serializers.CharField(source="seller.public_name", read_only=True)
    seller_rating = serializers.DecimalField(source="seller.rating_average", max_digits=3, decimal_places=2, read_only=True)
    seller_rating_count = serializers.IntegerField(source="seller.rating_count", read_only=True)
    seller_trust_level = serializers.CharField(source="seller.trust_level", read_only=True)
    seller_cnic_verified = serializers.BooleanField(source="seller.cnic_verified", read_only=True)
    watch_count = serializers.SerializerMethodField()
    is_watching = serializers.SerializerMethodField()
    is_featured = serializers.BooleanField(read_only=True)
    current_bid = serializers.SerializerMethodField()
    has_reserve = serializers.SerializerMethodField()
    reserve_met = serializers.SerializerMethodField()

    class Meta:
        model = Listing
        fields = [
            "id", "title", "animal_type", "breed", "purpose", "listing_mode",
            "starting_price", "current_bid", "auction_deadline", "city", "location", "status",
            "health_status", "predicted_price_min", "predicted_price_max",
            "primary_image", "seller", "seller_name", "seller_rating", "seller_rating_count",
            "seller_trust_level", "seller_cnic_verified", "created_at",
            "watch_count", "is_watching", "is_featured", "view_count", "expires_at",
            "has_reserve", "reserve_met",
        ]

    def get_current_bid(self, obj):
        return _current_bid(obj)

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
        url = (primary.thumbnail or primary.image).url
        return request.build_absolute_uri(url) if request else url


class ListingDetailSerializer(ListingValidationMixin, ReserveMixin, WatchMixin, serializers.ModelSerializer):
    images = ListingImageSerializer(many=True, read_only=True)
    video = ListingVideoSerializer(read_only=True)
    seller_name = serializers.CharField(source="seller.public_name", read_only=True)
    seller_rating = serializers.DecimalField(source="seller.rating_average", max_digits=3, decimal_places=2, read_only=True)
    seller_rating_count = serializers.IntegerField(source="seller.rating_count", read_only=True)
    seller_trust_level = serializers.CharField(source="seller.trust_level", read_only=True)
    seller_cnic_verified = serializers.BooleanField(source="seller.cnic_verified", read_only=True)
    seller_phone_verified = serializers.BooleanField(source="seller.phone_verified", read_only=True)
    seller_member_since = serializers.DateTimeField(source="seller.created_at", read_only=True)
    seller_profile_picture = serializers.ImageField(source="seller.profile_picture", read_only=True)
    can_be_modified = serializers.BooleanField(read_only=True)
    has_bids = serializers.BooleanField(read_only=True)
    is_featured = serializers.BooleanField(read_only=True)
    can_renew = serializers.BooleanField(read_only=True)
    current_bid = serializers.SerializerMethodField()
    has_reserve = serializers.SerializerMethodField()
    reserve_met = serializers.SerializerMethodField()
    # True when the current buyer got the animal through a second-chance
    # offer after the original winner didn't pay (bidding/second_chance.py).
    is_second_chance = serializers.SerializerMethodField()
    watch_count = serializers.SerializerMethodField()
    is_watching = serializers.SerializerMethodField()

    class Meta:
        model = Listing
        fields = "__all__"
        # featured_until is only ever written by a settled payment
        # (payments.services._fulfil_featured) and winner only by the
        # auction-closing job — both writable here would let a seller grant
        # themselves a free promotion or pick an auction "winner".
        read_only_fields = [
            "id", "seller", "winner", "status", "health_status", "health_confidence_score",
            "predicted_price_min", "predicted_price_max", "featured_until", "created_at", "updated_at",
            "expires_at", "view_count", "sold_price", "sold_at", "rejection_reason", "expiry_warning_sent_for",
        ]
        # Note: fields = "__all__" covers model fields; watch_count/is_watching/
        # can_be_modified/has_bids above are explicitly declared SerializerMethodFields
        # and BooleanFields, which DRF includes automatically alongside "__all__".

    def get_current_bid(self, obj):
        return _current_bid(obj)

    def get_is_second_chance(self, obj):
        return obj.status == Listing.Status.SOLD and obj.non_payment_reports.exists()

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        viewer_id = getattr(getattr(request, "user", None), "id", None)
        if viewer_id != instance.seller_id:
            data.pop("reserve_price", None)
        return data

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


def _first_photo_is_not_cattle(images):
    """Runs the disease module's own cattle gate (disease_detection/
    species_gate.py — the same check the Health Center uses) on a cow
    listing's first photo, the one its health badge is screened from.
    True only when the gate positively says "not cattle": if the gate is
    switched off or can't run, the listing is allowed (fail open), exactly
    as the gate itself behaves."""
    if not images:
        return False
    import tempfile

    from disease_detection.species_gate import species_issues

    photo = images[0]
    with tempfile.NamedTemporaryFile(suffix=".jpg") as tmp:
        for chunk in photo.chunks():
            tmp.write(chunk)
        tmp.flush()
        photo.seek(0)  # the photo is read again when the listing is saved
        blocking, _ = species_issues(tmp.name)
    return "not_cattle" in blocking


class ListingCreateSerializer(ListingValidationMixin, serializers.ModelSerializer):
    uploaded_images = serializers.ListField(
        child=serializers.ImageField(), write_only=True, required=True, allow_empty=False
    )
    uploaded_video = serializers.FileField(write_only=True, required=False)

    class Meta:
        model = Listing
        fields = [
            "title", "description", "animal_type", "breed", "age_months", "weight_kg",
            "purpose", "listing_mode", "starting_price", "reserve_price", "auction_deadline", "city", "location",
            "uploaded_images", "uploaded_video",
        ]
        extra_kwargs = {"city": {"required": True, "allow_blank": False}}

    def validate_uploaded_images(self, images):
        if len(images) > MAX_IMAGES:
            raise serializers.ValidationError(f"Add at most {MAX_IMAGES} photos.")
        for image in images:
            if image.size > MAX_UPLOAD_MB * 1024 * 1024:
                raise serializers.ValidationError(f"'{image.name}' is over {MAX_UPLOAD_MB} MB.")
        return images

    def validate(self, attrs):
        if attrs.get("listing_mode") == Listing.ListingMode.AUCTION and not attrs.get("auction_deadline"):
            raise serializers.ValidationError({"auction_deadline": "Auction deadline is required for auction listings."})
        reserve = attrs.get("reserve_price")
        if reserve is not None:
            if attrs.get("listing_mode") != Listing.ListingMode.AUCTION:
                raise serializers.ValidationError({"reserve_price": "Only auctions can have a reserve price."})
            if reserve < attrs.get("starting_price", 0):
                raise serializers.ValidationError({"reserve_price": "The reserve can't be lower than the starting price."})
        if attrs.get("animal_type") == Listing.AnimalType.COW and _first_photo_is_not_cattle(attrs.get("uploaded_images")):
            raise serializers.ValidationError({
                "uploaded_images": "Your first photo doesn't look like a cow. Please upload a clear photo "
                                   "of the animal you're selling as the first photo."
            })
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
            listing = Listing(seller=seller, status=Listing.Status.PENDING_REVIEW, **validated_data)
            if seller.cnic_verified:
                listing.mark_live()
            listing.save()

            for i, image in enumerate(images):
                full, thumb = process_listing_image(image)
                ListingImage.objects.create(listing=listing, image=full, thumbnail=thumb, is_primary=(i == 0))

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

        # Disease Detection now runs here, synchronously — see
        # listings/health_screening.py for why sync-not-Celery and how the
        # species-scope guard works. Screening uses the listing's own
        # primary photo, just saved above; there is no separate upload
        # step and no way to attach a different photo's result to this
        # listing. A screening failure must never fail listing creation
        # itself (a seller doesn't lose their listing because the AI
        # pipeline had a bad moment) — the function below owns its own
        # error handling internally, but this call is deliberately outside
        # the `with transaction.atomic()` block above so a screening
        # failure can't roll back the listing/images that already
        # committed successfully.
        from .health_screening import run_automatic_health_screening
        try:
            run_automatic_health_screening(listing)
        except Exception:
            import logging
            logging.getLogger(__name__).exception(
                "Automatic health screening raised unexpectedly for listing %s", listing.id
            )

        # NOTE: Phase 2 will hook AI Diet Recommendation and Price
        # Prediction here too, likely via async tasks (Celery) once this
        # project has a task queue — see health_screening.py's own note
        # on why Disease Detection runs inline for now.
        return listing


class MarkSoldSerializer(serializers.Serializer):
    buyer = serializers.UUIDField(required=False, allow_null=True)
    sold_price = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True, min_value=0)

    def validate(self, attrs):
        listing = self.context["listing"]
        if listing.listing_mode != Listing.ListingMode.FIXED:
            raise serializers.ValidationError("Auctions are marked sold automatically when they close.")
        if listing.status != Listing.Status.ACTIVE:
            raise serializers.ValidationError("Only an active listing can be marked as sold.")

        buyer_id = attrs.get("buyer")
        attrs["buyer"] = None
        if buyer_id:
            # Only someone who actually talked to the seller about this
            # animal can be named — otherwise "sold to" could be used to
            # hand out review rights to friends.
            conversation = listing.conversations.select_related("buyer").filter(buyer_id=buyer_id).first()
            if conversation is None:
                raise serializers.ValidationError({"buyer": "Pick someone who messaged you about this listing."})
            attrs["buyer"] = conversation.buyer
        return attrs
