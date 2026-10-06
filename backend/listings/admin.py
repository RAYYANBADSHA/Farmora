from django.contrib import admin

from .models import Listing, ListingImage, ListingVideo


class ListingImageInline(admin.TabularInline):
    model = ListingImage
    extra = 0


class ListingVideoInline(admin.StackedInline):
    model = ListingVideo
    extra = 0


@admin.register(Listing)
class ListingAdmin(admin.ModelAdmin):
    list_display = (
        "title", "seller", "animal_type", "listing_mode", "status",
        "starting_price", "health_status", "auction_deadline", "created_at",
    )
    list_filter = ("status", "listing_mode", "animal_type", "health_status")
    search_fields = ("title", "seller__username", "breed", "location")
    actions = ["approve_listings", "reject_listings"]
    inlines = [ListingImageInline, ListingVideoInline]

    @admin.action(description="Approve selected listings (set status to ACTIVE)")
    def approve_listings(self, request, queryset):
        # Per-row mark_live (not a bulk update) so fixed-price listings get
        # their expiry date, same as approving from the Admin Dashboard.
        updated = 0
        for listing in queryset:
            listing.mark_live()
            listing.save(update_fields=["status", "expires_at"])
            updated += 1
        self.message_user(request, f"{updated} listing(s) approved and now active.")

    @admin.action(description="Reject selected listings")
    def reject_listings(self, request, queryset):
        updated = queryset.update(status=Listing.Status.REJECTED)
        self.message_user(request, f"{updated} listing(s) rejected.")
