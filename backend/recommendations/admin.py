from django.contrib import admin

from .models import BuyerPreference, ListingView


@admin.register(BuyerPreference)
class BuyerPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "preferred_animal_type", "purpose", "budget_min", "budget_max", "preferred_location")
    search_fields = ("user__username",)


@admin.register(ListingView)
class ListingViewAdmin(admin.ModelAdmin):
    list_display = ("user", "listing", "viewed_at")
    search_fields = ("user__username", "listing__title")
