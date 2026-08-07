from django.contrib import admin

from .models import DietPlan


@admin.register(DietPlan)
class DietPlanAdmin(admin.ModelAdmin):
    list_display = ("user", "animal_type", "purpose", "weight_kg", "source", "listing", "created_at")
    list_filter = ("animal_type", "purpose", "source", "health_status")
    search_fields = ("user__username", "listing__title")
    readonly_fields = [f.name for f in DietPlan._meta.fields]
