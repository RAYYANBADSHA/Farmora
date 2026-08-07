from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import User


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])
    password_confirm = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = [
            "username", "email", "password", "password_confirm",
            "role", "phone_number", "location",
            "cnic_number", "pvmc_license_number", "specialization",
        ]

    def validate(self, attrs):
        if attrs["password"] != attrs.pop("password_confirm"):
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})

        role = attrs.get("role")
        # CNIC is no longer required at signup — a trader can start browsing,
        # listing, and bidding immediately, then verify their identity later
        # from their profile whenever they want the "Verified" trust badge
        # (same pattern as Upwork's identity verification). PVMC stays
        # required at signup for vets since that credential is what makes
        # the account a vet account at all.
        if role == User.Role.VET and not attrs.get("pvmc_license_number"):
            raise serializers.ValidationError({"pvmc_license_number": "PVMC license number is required for vet accounts."})
        return attrs

    def create(self, validated_data):
        # phone_number and cnic_number both have unique=True at the DB
        # level. Postgres allows any number of NULLs under a unique
        # constraint, but treats '' as a real, comparable value — so if two
        # users both leave a field blank, they'd collide on '' and the
        # second registration would fail with an IntegrityError. Normalize
        # blank strings to None here so "not provided" is stored the way
        # the unique constraint actually expects it.
        def blank_to_none(value):
            return value if value else None

        user = User.objects.create_user(
            username=validated_data["username"],
            email=validated_data["email"],
            password=validated_data["password"],
            role=validated_data.get("role", User.Role.TRADER),
            phone_number=blank_to_none(validated_data.get("phone_number")),
            location=validated_data.get("location", ""),
            cnic_number=blank_to_none(validated_data.get("cnic_number")),
            pvmc_license_number=validated_data.get("pvmc_license_number") or "",
            specialization=validated_data.get("specialization", ""),
        )
        return user


class UserProfileSerializer(serializers.ModelSerializer):
    # cnic_document/pvmc_document live on private storage with no public
    # URL mapping (by design — see users/storage.py). A normal FileField
    # would try to serialize `.url` on read and crash, since that storage
    # has no base_url configured. So: write-only for uploading, and a
    # separate boolean for read, telling the frontend "something's there"
    # without exposing a path. Actually viewing the file goes through the
    # authenticated, ownership-checked ServeVerificationDocument endpoint.
    cnic_document = serializers.FileField(write_only=True, required=False)
    pvmc_document = serializers.FileField(write_only=True, required=False)
    has_cnic_document = serializers.SerializerMethodField()
    has_pvmc_document = serializers.SerializerMethodField()
    trust_level = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "role", "phone_number", "phone_verified",
            "location", "profile_picture",
            "cnic_number", "cnic_verified", "cnic_document", "has_cnic_document",
            "pvmc_license_number", "pvmc_verified", "pvmc_document", "has_pvmc_document",
            "specialization", "consultation_fee", "rating_average", "rating_count", "trust_level",
            "is_staff", "created_at",
        ]
        read_only_fields = [
            "id", "role", "phone_verified", "cnic_verified", "pvmc_verified",
            "pvmc_license_number",
            "rating_average", "rating_count", "is_staff", "created_at",
        ]

    def get_has_cnic_document(self, obj):
        return bool(obj.cnic_document)

    def get_has_pvmc_document(self, obj):
        return bool(obj.pvmc_document)

    def update(self, instance, validated_data):
        # Same blank-vs-NULL unique-constraint issue as registration (see
        # RegisterSerializer.create) — now that cnic_number is editable
        # here too, an explicit "" must be normalized to None so two users
        # clearing the field don't collide on Postgres's unique constraint.
        if "cnic_number" in validated_data and not validated_data["cnic_number"]:
            validated_data["cnic_number"] = None

        # Uploading a new document invalidates any prior verification —
        # an admin approved the OLD document, not this one. Without this,
        # someone could get verified once, then swap in a different file
        # without ever being re-reviewed. Same logic applies to changing
        # the CNIC number itself, now that it's editable from the profile
        # (previously fixed at registration) — a verified badge shouldn't
        # silently carry over onto a different, unreviewed CNIC number.
        if "cnic_document" in validated_data:
            instance.cnic_verified = False
        if "cnic_number" in validated_data and validated_data["cnic_number"] != instance.cnic_number:
            instance.cnic_verified = False
        if "pvmc_document" in validated_data:
            instance.pvmc_verified = False
        return super().update(instance, validated_data)


class UserManagementSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id", "username", "email", "role", "location",
            "cnic_verified", "pvmc_verified", "is_suspended", "is_active",
            "date_joined",
        ]


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Adds role and id into the JWT payload so the frontend can route users
    to the right dashboard immediately after login without an extra API call."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role
        token["username"] = user.username
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        # Django's own auth backend already blocks is_active=False (banned)
        # accounts before we even get here — this covers the other half,
        # is_suspended, which Django doesn't know about. Without this, a
        # suspended user would still successfully log in and get tokens
        # that immediately fail on their very next request (via
        # EnforcingJWTAuthentication) — confusing instead of clear.
        if self.user.is_suspended:
            raise serializers.ValidationError("This account is currently suspended.")
        return data


class VerificationRequestSerializer(serializers.ModelSerializer):
    """Backs the admin's verification queue — deliberately doesn't expose
    the document itself (that's a separate, authenticated, streamed
    request per user via ServeVerificationDocument), just enough to
    triage the queue."""
    has_cnic_document = serializers.SerializerMethodField()
    has_pvmc_document = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "role",
            "cnic_number", "cnic_verified", "has_cnic_document",
            "pvmc_license_number", "pvmc_verified", "has_pvmc_document",
            "created_at",
        ]

    def get_has_cnic_document(self, obj):
        return bool(obj.cnic_document)

    def get_has_pvmc_document(self, obj):
        return bool(obj.pvmc_document)
