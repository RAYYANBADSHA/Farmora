import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models

from .storage import verification_document_storage


class User(AbstractUser):
    """
    Custom user model for Farmora.
    Extends Django's AbstractUser so we keep built-in auth (password hashing,
    permissions, is_staff/is_superuser for admin) while adding our own fields.
    """

    class Role(models.TextChoices):
        # Buyer and Seller used to be separate roles, each locked into its own
        # dashboard and onboarding flow. Real marketplaces (OLX, Daraz, eBay)
        # don't split this — one account both buys and sells, same as anyone
        # can browse Farmora without an account at all. TRADER replaces both;
        # CNIC verification is now something a trader opts into (from their
        # profile) whenever they want the trust badge, not a signup gate.
        TRADER = "TRADER", "Trader (Buy & Sell)"
        VET = "VET", "Veterinarian"
        ADMIN = "ADMIN", "Admin"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.TRADER)

    phone_number = models.CharField(max_length=20, unique=True, null=True, blank=True)
    phone_verified = models.BooleanField(default=False)
    email_verified = models.BooleanField(default=False)

    # Registration OTP — a 6-digit code sent to whichever contact channel
    # was provided at signup (phone if given, else email; see
    # users/registration_otp.py). Login is blocked until the code is
    # confirmed (see CustomTokenObtainPairSerializer), so an account can't
    # be used with a contact detail nobody actually owns.
    # Holds a keyed hash of the code, never the code itself (see
    # registration_otp.py) — a leaked DB row must not be a working code.
    registration_otp_code = models.CharField(max_length=128, blank=True, null=True)
    registration_otp_expires_at = models.DateTimeField(null=True, blank=True)
    registration_otp_channel = models.CharField(max_length=10, blank=True, null=True)
    # Wrong guesses against the current code. Capped (MAX_OTP_ATTEMPTS) so
    # a 6-digit code can't be brute-forced from many IPs, which the
    # per-IP throttle alone doesn't stop.
    registration_otp_attempts = models.PositiveSmallIntegerField(default=0)

    # Staff login second factor — an emailed 6-digit code, same hashing and
    # attempt cap as the registration code (see users/two_factor.py).
    two_factor_code = models.CharField(max_length=128, blank=True, null=True)
    two_factor_expires_at = models.DateTimeField(null=True, blank=True)
    two_factor_attempts = models.PositiveSmallIntegerField(default=0)

    # Every JWT carries the version current when it was issued ("ver");
    # tokens with any other version are rejected (config/jwt_enforcement.py).
    # Bumped on password change/reset and account deletion, so "log out
    # everywhere" covers already-issued access tokens too, exactly — no
    # same-second window the way a timestamp comparison would have.
    session_version = models.PositiveIntegerField(default=0)

    # What other people see. The username is generated from the email's
    # local part (users/utils.py), so showing it publicly would leak half of
    # everyone's email address — public surfaces use public_name instead.
    display_name = models.CharField(max_length=60, blank=True)

    location = models.CharField(max_length=255, blank=True)
    profile_picture = models.ImageField(upload_to="profile_pics/", null=True, blank=True)

    # CNIC identity verification — available to any trader, not role-gated.
    cnic_number = models.CharField(max_length=15, blank=True, null=True, unique=True)
    cnic_verified = models.BooleanField(default=False)
    cnic_document = models.FileField(
        upload_to="cnic/", storage=verification_document_storage, null=True, blank=True
    )

    # Vet-specific verification
    pvmc_license_number = models.CharField(max_length=50, blank=True, null=True)
    pvmc_verified = models.BooleanField(default=False)
    pvmc_document = models.FileField(
        upload_to="pvmc/", storage=verification_document_storage, null=True, blank=True
    )
    specialization = models.CharField(max_length=255, blank=True)
    consultation_fee = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    # Trust score, built up from Reviews module later
    rating_average = models.DecimalField(max_digits=3, decimal_places=2, default=0)
    rating_count = models.PositiveIntegerField(default=0)

    is_suspended = models.BooleanField(default=False)
    # Auctions won but not paid for, as reported by the seller (see
    # bidding.NonPaymentReport). At MAX_UNPAID_STRIKES bidding is paused —
    # a winner who never pays costs the seller the whole auction.
    unpaid_auction_strikes = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["role"]),
            models.Index(fields=["phone_number"]),
        ]

    def __str__(self):
        return f"{self.username} ({self.role})"

    @property
    def public_name(self):
        """The only name shown to other users. Never falls back to the
        username (see display_name)."""
        return self.display_name or self.get_full_name() or "Farmora member"

    @property
    def masked_name(self):
        """'Rayyan Badshah' -> 'R***h'. Used in public bid history, where
        bidders are shown masked (the eBay convention) so a seller can't
        pick out and approach bidders off-platform."""
        name = self.public_name.replace(" ", "")
        if len(name) <= 2:
            return f"{name[:1]}***"
        return f"{name[0]}***{name[-1]}"

    @property
    def is_verified_trader(self):
        return self.role == self.Role.TRADER and self.cnic_verified

    @property
    def is_verified_vet(self):
        return self.role == self.Role.VET and self.pvmc_verified

    @classmethod
    def pending_registration_filter(cls):
        """Accounts whose signup code was never confirmed. They can't log in,
        don't hold their email, and are deleted after a day (see
        delete_unverified_accounts). Staff are created from the CLI and
        never go through the code step."""
        return models.Q(email_verified=False, phone_verified=False, is_staff=False)

    @property
    def is_registration_verified(self):
        """Has this account confirmed the OTP sent to it at signup?
        Existing accounts created before OTP verification shipped are
        grandfathered in as verified (see migration 0005)."""
        return self.email_verified or self.phone_verified

    @property
    def trust_level(self):
        """
        Per spec 6.12: "Assign seller trust levels based on cumulative
        ratings and number of completed transactions." rating_count here
        counts real completed-transaction reviews (see reviews app) — it's
        not a self-reported number, so it can't be gamed by just claiming
        transactions happened.
        """
        if self.rating_count == 0:
            return "New Seller"
        if self.rating_count >= 10 and self.rating_average >= 4.5:
            return "Top Rated Seller"
        if self.rating_count >= 3 and self.rating_average >= 4.0:
            return "Trusted Seller"
        return "Seller"
