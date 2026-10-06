from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "role", "cnic_verified", "pvmc_verified", "is_suspended", "created_at")
    list_filter = ("role", "cnic_verified", "pvmc_verified", "is_suspended")
    search_fields = ("username", "email", "phone_number", "cnic_number")

    fieldsets = BaseUserAdmin.fieldsets + (
        ("Farmora Profile", {
            "fields": (
                "role", "phone_number", "phone_verified", "email_verified", "location", "profile_picture",
                "cnic_number", "cnic_verified", "cnic_document",
                "pvmc_license_number", "pvmc_verified", "pvmc_document",
                "specialization", "consultation_fee",
                "rating_average", "rating_count", "is_suspended",
            )
        }),
    )
