from rest_framework import serializers

from .models import PricePrediction


class PricePredictionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PricePrediction
        fields = [
            "id", "predicted_price_min", "predicted_price_max", "point_estimate",
            "features", "model_version", "is_stub_result", "created_at",
        ]
