from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from .engine import calculate_diet_plan
from .models import DietPlan
from .serializers import DietPlanInputSerializer, DietPlanSerializer


class DietCalculateView(APIView):
    """
    POST /api/nutrition/calculate/

    Open to everyone per the "anyone can browse/use the calculator, login
    only required to save/book" rule — spec 6.9's standalone Health Center
    entry point. Anonymous callers get a result with no `id` and nothing is
    written to the DB. Authenticated callers get their plan saved
    automatically (so it shows up in their history) unless they pass
    save=false.
    """

    permission_classes = [permissions.AllowAny]

    def post(self, request):
        inputs = DietPlanInputSerializer(data=request.data)
        inputs.is_valid(raise_exception=True)
        data = inputs.validated_data

        result = calculate_diet_plan(
            animal_type=data["animal_type"],
            weight_kg=data["weight_kg"],
            purpose=data["purpose"],
            health_status=data["health_status"],
            age_months=data["age_months"],
        )

        should_save = request.user.is_authenticated and request.data.get("save", True) not in (False, "false", "0")

        if should_save:
            plan = DietPlan.objects.create(
                user=request.user,
                source=DietPlan.Source.STANDALONE,
                animal_type=data["animal_type"],
                breed=data.get("breed", ""),
                age_months=data["age_months"],
                weight_kg=data["weight_kg"],
                purpose=data["purpose"],
                health_status=data["health_status"],
                **result,
            )
            return Response(DietPlanSerializer(plan).data, status=201)

        # Anonymous / not-saved response: same shape, no `id`/`created_at`.
        payload = {
            "id": None,
            "source": DietPlan.Source.STANDALONE,
            "listing": None,
            "listing_title": None,
            "animal_type": data["animal_type"],
            "animal_type_display": dict(DietPlan.AnimalType.choices)[data["animal_type"]],
            "breed": data.get("breed", ""),
            "age_months": data["age_months"],
            "weight_kg": data["weight_kg"],
            "purpose": data["purpose"],
            "purpose_display": dict(DietPlan.Purpose.choices)[data["purpose"]],
            "health_status": data["health_status"],
            "created_at": None,
            **result,
        }
        return Response(payload, status=200)


class DietPlanHistoryView(generics.ListAPIView):
    """GET /api/nutrition/history/ — the logged-in user's saved plans,
    both standalone and auto-generated from their own listings."""

    serializer_class = DietPlanSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return DietPlan.objects.filter(user=self.request.user)


class DietPlanDetailView(generics.RetrieveAPIView):
    serializer_class = DietPlanSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return DietPlan.objects.filter(user=self.request.user)
