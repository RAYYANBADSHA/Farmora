import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """
    Custom user model for Farmora.
    Extends Django's AbstractUser so we keep built-in auth (password hashing,
    permissions, is_staff/is_superuser for admin) while adding our own fields.
    """

    class Role(models.TextChoices):
        BUYER = "BUYER", "Buyer"
        SELLER = "SELLER", "Seller/Farmer"
        VET = "VET", "Veterinarian"
        ADMIN = "ADMIN", "Admin"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.BUYER)

    phone_number = models.CharField(max_length=20, unique=True, null=True, blank=True)
    phone_verified = models.BooleanField(default=False)

    location = models.CharField(max_length=255, blank=True)
    profile_picture = models.ImageField(upload_to="profile_pics/", null=True, blank=True)

    # Seller-specific verification
    cnic_number = models.CharField(max_length=15, blank=True, null=True, unique=True)
    cnic_verified = models.BooleanField(default=False)
    cnic_document = models.FileField(upload_to="verification/cnic/", null=True, blank=True)

    # Vet-specific verification
    pvmc_license_number = models.CharField(max_length=50, blank=True, null=True)
    pvmc_verified = models.BooleanField(default=False)
    pvmc_document = models.FileField(upload_to="verification/pvmc/", null=True, blank=True)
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
    def is_verified_seller(self):
        return self.role == self.Role.SELLER and self.cnic_verified

    @property
    def is_verified_vet(self):
        return self.role == self.Role.VET and self.pvmc_verified
