from rest_framework import generics, permissions, serializers

from .models import AuditLog


class IsAdminUser(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


class AuditLogSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(source="actor.username", read_only=True, default=None)

    class Meta:
        model = AuditLog
        fields = ["id", "actor", "actor_username", "action", "target_type", "target_id", "target_label", "details", "created_at"]
        read_only_fields = fields


class AuditLogListView(generics.ListAPIView):
    """GET /api/audit/?action=user.ban&target_id=<uuid> — newest first. Read-only:
    the log has no write endpoint by design."""
    serializer_class = AuditLogSerializer
    permission_classes = [IsAdminUser]

    def get_queryset(self):
        queryset = AuditLog.objects.select_related("actor")
        action = self.request.query_params.get("action")
        if action:
            queryset = queryset.filter(action__startswith=action)
        target_id = self.request.query_params.get("target_id")
        if target_id:
            queryset = queryset.filter(target_id=target_id)
        return queryset
