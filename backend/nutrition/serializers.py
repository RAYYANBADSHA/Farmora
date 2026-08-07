from rest_framework import serializers

from .models import DietPlan


class DietPlanInputSerializer(serializers.Serializer):
    """Validates the raw inputs for a calculation — used for both the
    anonymous "just calculate" path and the saved-plan path."""

    animal_type = serializers.ChoiceField(choices=DietPlan.AnimalType.choices)
    breed = serializers.CharField(max_length=100, required=False, allow_blank=True)
    age_months = serializers.IntegerField(min_value=0, max_value=360)
    weight_kg = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=1)
    purpose = serializers.ChoiceField(choices=DietPlan.Purpose.choices)
    health_status = serializers.ChoiceField(choices=DietPlan.HealthStatus.choices, default=DietPlan.HealthStatus.HEALTHY)


class DietPlanSerializer(serializers.ModelSerializer):
    animal_type_display = serializers.CharField(source="get_animal_type_display", read_only=True)
    purpose_display = serializers.CharField(source="get_purpose_display", read_only=True)
    listing_title = serializers.CharField(source="listing.title", read_only=True, default=None)

    class Meta:
        model = DietPlan
        fields = [
            "id", "source", "listing", "listing_title",
            "animal_type", "animal_type_display", "breed", "age_months", "weight_kg",
            "purpose", "purpose_display", "health_status",
            "dry_matter_intake_kg", "green_fodder_kg", "dry_fodder_kg", "concentrate_kg",
            "water_liters", "expected_weight_gain_kg_per_month", "notes", "created_at",
        ]
        read_only_fields = fields
