from django.apps import AppConfig


class PricingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "pricing"

    def ready(self):
        # Registers the post_save hook that auto-generates a price
        # prediction when a new Listing is created — same signal pattern
        # nutrition/apps.py already established, and exactly where
        # docs/NEW_MODULES.md flagged this module would plug in.
        from . import signals  # noqa: F401
