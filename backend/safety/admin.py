from django.contrib import admin

from .models import Block, ContactMessage, Report


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ("created_at", "topic", "name", "email", "is_handled")
    list_filter = ("is_handled", "topic")
    search_fields = ("name", "email", "message")
    list_editable = ("is_handled",)
    readonly_fields = ("user", "name", "email", "topic", "message", "created_at")


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("created_at", "reason", "status", "reporter", "listing", "reported_user")
    list_filter = ("status", "reason")


admin.site.register(Block)
