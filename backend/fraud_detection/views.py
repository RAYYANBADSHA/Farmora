from django.db.models import Count
from django.utils import timezone
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from listings.views import IsAdminUser  # same admin-check convention as listings.AdminListingStatsView
from audit.services import record
from .models import FraudAlert
from .serializers import FraudAlertSerializer, FraudAlertReviewSerializer


class FraudAlertListView(generics.ListAPIView):
    """
    GET /api/fraud-detection/alerts/  — admin-only queue, defaults to
    pending alerts (?status=CONFIRMED / ?status=DISMISSED to see
    resolved ones). This is the "alert the admin panel" destination
    scope 6.6 and 6.13 both describe.
    """

    serializer_class = FraudAlertSerializer
    permission_classes = [IsAdminUser]

    def get_queryset(self):
        qs = FraudAlert.objects.select_related("bid__bidder", "bid__listing").all()
        status_param = self.request.query_params.get("status", FraudAlert.Status.PENDING)
        if status_param and status_param.upper() != "ALL":
            qs = qs.filter(status=status_param.upper())
        return qs


class FraudAlertReviewView(APIView):
    """POST /api/fraud-detection/alerts/<uuid:pk>/review/  {status: CONFIRMED|DISMISSED}"""

    permission_classes = [IsAdminUser]

    def post(self, request, pk):
        alert = generics.get_object_or_404(FraudAlert, pk=pk)
        serializer = FraudAlertReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        alert.status = serializer.validated_data["status"]
        alert.reviewed_by = request.user
        alert.reviewed_at = timezone.now()
        alert.save(update_fields=["status", "reviewed_by", "reviewed_at"])
        record(request.user, f"fraud_alert.{alert.status.lower()}", alert, {"bid": str(alert.bid_id)})

        return Response(FraudAlertSerializer(alert).data)


class FraudAlertStatsView(APIView):
    """GET /api/fraud-detection/stats/ — counts for the admin dashboard's
    fraud-alert summary tile, same shape as AdminListingStatsView."""

    permission_classes = [IsAdminUser]

    def get(self, request):
        counts = FraudAlert.objects.values("status").annotate(count=Count("id"))
        by_status = {row["status"]: row["count"] for row in counts}
        return Response({
            "pending": by_status.get(FraudAlert.Status.PENDING, 0),
            "confirmed": by_status.get(FraudAlert.Status.CONFIRMED, 0),
            "dismissed": by_status.get(FraudAlert.Status.DISMISSED, 0),
            "total": sum(by_status.values()),
        })
