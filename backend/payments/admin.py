from django.contrib import admin

from .models import FeaturedPlacement, Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("reference", "payer", "purpose", "amount", "status", "provider", "created_at")
    list_filter = ("status", "purpose", "provider")
    search_fields = ("reference", "payer__username", "payer__email")
    # Every field is read-only on purpose. A payment row is a financial
    # record; if an admin can hand-edit an amount or flip a status to
    # SUCCEEDED, the ledger stops being evidence of anything. Corrections
    # happen by issuing a new row, never by rewriting an old one.
    readonly_fields = [field.name for field in Payment._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(FeaturedPlacement)
class FeaturedPlacementAdmin(admin.ModelAdmin):
    list_display = ("listing", "tier", "starts_at", "ends_at", "is_expired")
    list_filter = ("tier", "is_expired")
    search_fields = ("listing__title",)
