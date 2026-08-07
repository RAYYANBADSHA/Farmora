from django.apps import AppConfig


class NutritionConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "nutrition"

    def ready(self):
        # Registers the post_save hook that auto-generates a diet plan
        # when a new Listing is created (spec 6.1: "AI Diet Recommendation
        # ... automatically triggered when a new listing is created").
        from . import signals  # noqa: F401
