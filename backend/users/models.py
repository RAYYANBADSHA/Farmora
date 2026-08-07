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
    def is_verified_trader(self):
        return self.role == self.Role.TRADER and self.cnic_verified

    @property
    def is_verified_vet(self):
        return self.role == self.Role.VET and self.pvmc_verified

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
