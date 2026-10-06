from django.contrib import admin

from .models import FraudAlert


@admin.register(FraudAlert)
class FraudAlertAdmin(admin.ModelAdmin):
    list_display = ("bid", "anomaly_score", "status", "model_version", "is_stub_result", "created_at")
    list_filter = ("status", "is_stub_result", "model_version")
    readonly_fields = ("features", "reasons")
    search_fields = ("bid__bidder__username", "bid__listing__title")
