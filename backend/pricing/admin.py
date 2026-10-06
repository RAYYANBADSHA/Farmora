from django.contrib import admin

from .models import PricePrediction


@admin.register(PricePrediction)
class PricePredictionAdmin(admin.ModelAdmin):
    list_display = (
        "listing", "predicted_price_min", "predicted_price_max",
        "point_estimate", "model_version", "is_stub_result", "created_at",
    )
    list_filter = ("is_stub_result", "model_version")
    search_fields = ("listing__title",)
    readonly_fields = ("features",)
