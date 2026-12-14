from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import User
from .utils import unique_username_from_email
from .validators import (
    clean_cnic, clean_consultation_fee, clean_display_name, clean_person_name, clean_pk_phone,
    clean_pvmc_license, clean_short_text,
)


class RegisterSerializer(serializers.ModelSerializer):
    """
    Deliberately minimal — just what's needed to create the account: email,
    a display name, and a password. Everything else (phone number,
    location, becoming a vet, CNIC verification) is something the person
    fills in later from their own profile, on their own time, rather than
    a wall of fields blocking signup. See UserProfileSerializer for where
    those live.

    There's no username field here — one is generated automatically from
    the email (see utils.unique_username_from_email), same as the Google
    sign-in path already does. The account still has a username under the
    hood (Django's auth system expects one), the person just never has to
    pick one.
    """
    full_name = serializers.CharField(write_only=True, max_length=150)
    password = serializers.CharField(write_only=True, validators=[validate_password])
    password_confirm = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ["email", "full_name", "password", "password_confirm"]

    def validate_email(self, email):
        # Django's AbstractUser doesn't make email unique, but email is the
        # login identifier here (and Google sign-in matches on it), so two
        # accounts sharing one would make "which account did I log into?"
        # ambiguous. Case-insensitive, since inboxes are.
        taken = User.objects.filter(email__iexact=email).exclude(User.pending_registration_filter())
        if taken.exists():
            raise serializers.ValidationError("An account with this email already exists. Try logging in instead.")
        return email

    def validate_full_name(self, value):
        return clean_person_name(value)

    def validate(self, attrs):
        if attrs["password"] != attrs.pop("password_confirm"):
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})
        return attrs

    def create(self, validated_data):
        # Someone signed up with this email before but never entered the
        # code. Until a code is confirmed the account isn't really
        # registered, so this signup takes it over: new name, new password,
        # and RegisterView sends a fresh code.
        pending = list(
            User.objects.filter(User.pending_registration_filter(), email__iexact=validated_data["email"])
            .order_by("-date_joined")
        )
        if pending:
            user, extras = pending[0], pending[1:]
            for extra in extras:
                extra.delete()
            user.email = validated_data["email"]
            user.first_name = validated_data["full_name"][:150]
            user.set_password(validated_data["password"])
            user.save(update_fields=["email", "first_name", "password"])
            return user

        user = User.objects.create_user(
            username=unique_username_from_email(User, validated_data["email"]),
            email=validated_data["email"],
            password=validated_data["password"],
            first_name=validated_data["full_name"][:150],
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
    public_name = serializers.CharField(read_only=True)
    has_password = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "role", "phone_number", "phone_verified", "email_verified",
            "display_name", "public_name", "has_password", "first_name", "last_name",
            "location", "profile_picture",
            "cnic_number", "cnic_verified", "cnic_document", "has_cnic_document",
            "pvmc_license_number", "pvmc_verified", "pvmc_document", "has_pvmc_document",
            "specialization", "consultation_fee", "rating_average", "rating_count", "trust_level",
            "is_staff", "created_at",
        ]
        # email is read-only: changing it needs its own verify-the-new-inbox
        # flow, and an editable field would let anyone claim another
        # person's address (the UI already shows it as "contact support").
        read_only_fields = [
            "id", "email", "role", "phone_verified", "email_verified", "cnic_verified", "pvmc_verified",
            "pvmc_license_number",
            "rating_average", "rating_count", "is_staff", "created_at",
        ]

    def get_has_cnic_document(self, obj):
        return bool(obj.cnic_document)

    def validate_phone_number(self, value):
        phone = clean_pk_phone(value)
        if phone and User.objects.filter(phone_number=phone).exclude(pk=self.instance.pk if self.instance else None).exists():
            raise serializers.ValidationError("This phone number is already used by another account.")
        return phone

    def validate_cnic_number(self, value):
        cnic = clean_cnic(value)
        if cnic and User.objects.filter(cnic_number=cnic).exclude(pk=self.instance.pk if self.instance else None).exists():
            raise serializers.ValidationError("This CNIC is already registered to another account.")
        return cnic

    def validate_display_name(self, value):
        return clean_display_name(value)

    def validate_first_name(self, value):
        return clean_person_name(value) if (value or "").strip() else ""

    def validate_last_name(self, value):
        return clean_person_name(value) if (value or "").strip() else ""

    def validate_location(self, value):
        return clean_short_text(value, "Location", required=False)

    def validate_specialization(self, value):
        return clean_short_text(value, "Specialization", min_length=3, required=False)

    def validate_consultation_fee(self, value):
        return clean_consultation_fee(value)

    def get_has_pvmc_document(self, obj):
        return bool(obj.pvmc_document)

    def get_has_password(self, obj):
        # Google-created accounts have none yet — the UI offers "set a
        # password" instead of "change password".
        return obj.has_usable_password()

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


class PublicUserProfileSerializer(serializers.ModelSerializer):
    """
    Used whenever one user looks up another — clicking a seller's name from
    a listing or a conversation. Deliberately a much narrower field list
    than UserProfileSerializer (the "my own account" one): no email, no
    phone number, no document upload state — nothing here that the profile
    owner didn't already choose to make identifiable by listing under it.
    """
    trust_level = serializers.CharField(read_only=True)
    public_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        # No username: it's derived from the email address (see
        # User.display_name).
        fields = [
            "id", "public_name", "role", "location", "profile_picture",
            "cnic_verified", "pvmc_verified", "specialization",
            "rating_average", "rating_count", "trust_level", "created_at",
        ]


class UserManagementSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id", "username", "email", "role", "location",
            "cnic_verified", "pvmc_verified", "is_suspended", "is_active",
            "date_joined",
        ]


class AdminUserDetailSerializer(serializers.ModelSerializer):
    """
    Everything about one account, for the admin's "click a user, see
    everything" view — the full picture UserManagementSerializer's list-row
    summary deliberately leaves out. Read-only: moderation actions
    (suspend/ban/verify) go through their own dedicated endpoints, which
    already log/gate those state changes properly, rather than opening a
    generic PATCH surface here that could bypass that.
    """
    has_cnic_document = serializers.SerializerMethodField()
    has_pvmc_document = serializers.SerializerMethodField()
    trust_level = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "email_verified", "role",
            "phone_number", "phone_verified", "location", "profile_picture",
            "cnic_number", "cnic_verified", "has_cnic_document",
            "pvmc_license_number", "pvmc_verified", "has_pvmc_document",
            "specialization", "consultation_fee",
            "rating_average", "rating_count", "trust_level",
            "is_staff", "is_active", "is_suspended", "date_joined", "created_at",
        ]

    def get_has_cnic_document(self, obj):
        return bool(obj.cnic_document)

    def get_has_pvmc_document(self, obj):
        return bool(obj.pvmc_document)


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
        # The login field accepts an email or a username. An email is
        # resolved to the account it belongs to. Accounts created before
        # emails were made unique can share one, so every account with that
        # email is tried and the one whose password matches wins — picking
        # just the first could lock the real owner out of their account.
        identifier = attrs.get(self.username_field, "")
        if "@" in identifier:
            candidates = list(
                User.objects.filter(email__iexact=identifier).order_by("-is_active", "-email_verified", "date_joined")
            )
            password = attrs.get("password", "")
            matched = next((u for u in candidates if u.check_password(password)), candidates[0] if candidates else None)
            if matched:
                attrs[self.username_field] = matched.username

        data = super().validate(attrs)
        # Django's own auth backend already blocks is_active=False (banned)
        # accounts before we even get here — this covers the other half,
        # is_suspended, which Django doesn't know about. Without this, a
        # suspended user would still successfully log in and get tokens
        # that immediately fail on their very next request (via
        # EnforcingJWTAuthentication) — confusing instead of clear.
        if self.user.is_suspended:
            raise serializers.ValidationError("This account is currently suspended.")
        # Registration OTP gate — staff/superuser accounts are created via
        # the CLI (createsuperuser), never go through RegisterView, and so
        # are exempt rather than permanently locked out.
        if not self.user.is_staff and not self.user.is_registration_verified:
            # Password was right — LoginView sends a fresh code and the login
            # page asks for it, instead of a dead end for someone who closed
            # the tab before entering their signup code.
            raise UnverifiedAccount(self.user)
        return data


class UnverifiedAccount(Exception):
    """Correct password, but the signup code was never confirmed."""

    def __init__(self, user):
        super().__init__("Account not verified")
        self.user = user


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


class PasswordForgotSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    password = serializers.CharField(write_only=True)
    password_confirm = serializers.CharField(write_only=True)

    def validate(self, attrs):
        from django.contrib.auth.tokens import default_token_generator
        from django.utils.encoding import force_str
        from django.utils.http import urlsafe_base64_decode

        invalid = serializers.ValidationError(
            {"token": "This reset link is invalid or has already been used. Request a new one."}
        )
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(attrs["uid"])), is_active=True)
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            raise invalid
        if not default_token_generator.check_token(user, attrs["token"]):
            raise invalid
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})
        validate_password(attrs["password"], user)
        attrs["user"] = user
        return attrs


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    new_password = serializers.CharField(write_only=True)
    new_password_confirm = serializers.CharField(write_only=True)

    def validate(self, attrs):
        user = self.context["request"].user
        # Accounts created through Google have no password to confirm.
        if user.has_usable_password() and not user.check_password(attrs.get("current_password", "")):
            raise serializers.ValidationError({"current_password": "That's not your current password."})
        if attrs["new_password"] != attrs["new_password_confirm"]:
            raise serializers.ValidationError({"new_password_confirm": "Passwords do not match."})
        validate_password(attrs["new_password"], user)
        return attrs


class AccountDeleteSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)

    def validate(self, attrs):
        from .deletion import deletion_blockers

        user = self.context["request"].user
        if user.is_staff:
            raise serializers.ValidationError("Admin accounts can't be deleted from here.")
        if user.has_usable_password() and not user.check_password(attrs.get("password", "")):
            raise serializers.ValidationError({"password": "That's not your password."})
        blockers = deletion_blockers(user)
        if blockers:
            raise serializers.ValidationError({"detail": blockers})
        return attrs


class VetApplicationSerializer(serializers.Serializer):
    pvmc_license_number = serializers.CharField(max_length=50)
    pvmc_document = serializers.FileField()
    specialization = serializers.CharField(max_length=255)
    consultation_fee = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)

    def validate_pvmc_license_number(self, value):
        return clean_pvmc_license(value)

    def validate_specialization(self, value):
        return clean_short_text(value, "Specialization", min_length=3)

    def validate_consultation_fee(self, value):
        return clean_consultation_fee(value)

    def validate(self, attrs):
        user = self.context["request"].user
        if user.role == User.Role.VET:
            raise serializers.ValidationError("You're already registered as a vet.")
        if user.role != User.Role.TRADER:
            raise serializers.ValidationError("Only trader accounts can apply.")
        return attrs
