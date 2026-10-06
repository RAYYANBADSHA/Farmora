from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import Block, Report
from .serializers import (
    BlockSerializer, ContactMessageSerializer, ReportAdminSerializer, ReportCreateSerializer, ReportResolveSerializer,
)


class IsAdminUser(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


class ReportCreateView(generics.CreateAPIView):
    """POST /api/safety/reports/ {listing | reported_user, reason, details}"""
    serializer_class = ReportCreateSerializer
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "report"

    def perform_create(self, serializer):
        serializer.save(reporter=self.request.user)


class AdminReportListView(generics.ListAPIView):
    """GET /api/safety/admin/reports/?status=OPEN — the moderation queue."""
    serializer_class = ReportAdminSerializer
    permission_classes = [IsAdminUser]

    def get_queryset(self):
        queryset = Report.objects.select_related("reporter", "listing", "reported_user")
        report_status = self.request.query_params.get("status")
        if report_status:
            queryset = queryset.filter(status=report_status)
        return queryset


class AdminReportResolveView(APIView):
    """POST /api/safety/admin/reports/<id>/resolve/ {status, note} — closes a
    report. The action itself (suspend the user, reject the listing) is
    taken with the existing moderation tools; this records the outcome."""
    permission_classes = [IsAdminUser]

    def post(self, request, pk):
        report = get_object_or_404(Report, pk=pk)
        serializer = ReportResolveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report.status = serializer.validated_data["status"]
        report.resolution_note = serializer.validated_data.get("note", "")
        report.resolved_by = request.user
        report.resolved_at = timezone.now()
        report.save(update_fields=["status", "resolution_note", "resolved_by", "resolved_at"])

        from audit.services import record
        record(request.user, "report.resolve", report, {"status": report.status, "note": report.resolution_note})
        return Response(ReportAdminSerializer(report).data)


class BlockListCreateView(generics.ListCreateAPIView):
    """GET: people I've blocked. POST {blocked}: block someone (idempotent)."""
    serializer_class = BlockSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        return Block.objects.filter(blocker=self.request.user).select_related("blocked")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        block, _ = Block.objects.get_or_create(blocker=request.user, blocked=serializer.validated_data["blocked"])
        return Response(BlockSerializer(block).data, status=status.HTTP_201_CREATED)


class UnblockView(APIView):
    """DELETE /api/safety/blocks/<user_id>/"""
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, user_id):
        Block.objects.filter(blocker=request.user, blocked_id=user_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ContactMessageView(generics.CreateAPIView):
    """POST /api/safety/contact/ {name, email, topic, message} — the public
    Contact page. No login needed; rate-limited like reports."""
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "report"

    serializer_class = ContactMessageSerializer

    def perform_create(self, serializer):
        from notifications.emails import deliver
        from users.models import User

        user = self.request.user if self.request.user.is_authenticated else None
        message = serializer.save(user=user)
        body = (
            f"From: {message.name} <{message.email}>\n"
            f"Topic: {message.get_topic_display()}\n"
            f"Account: {user.username if user else 'not logged in'}\n\n{message.message}"
        )
        for email in User.objects.filter(is_staff=True, is_active=True).exclude(email="").values_list("email", flat=True):
            deliver(f"[Farmora contact] {message.get_topic_display()}", body, email)
