from django.db.models import Q
from django.http import FileResponse, Http404
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import generics, permissions, filters
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from notifications.models import Notification
from notifications.services import notify
from .models import User
from .serializers import (
    RegisterSerializer,
    UserProfileSerializer,
    CustomTokenObtainPairSerializer,
    VerificationRequestSerializer,
    UserManagementSerializer,
)


class IsAdminUser(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"


class LoginView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class ProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = UserProfileSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user


class ServeVerificationDocument(APIView):
    """
    Serves a user's CNIC or PVMC verification document, but only to that
    user themself or to staff (admins reviewing verification requests).
    Anyone else — including other authenticated users — gets a 404, not a
    403, so the endpoint doesn't even confirm whether a document exists.
    """
    permission_classes = [permissions.IsAuthenticated]

    DOC_FIELDS = {"cnic": "cnic_document", "pvmc": "pvmc_document"}

    def get(self, request, doc_type, user_id):
        field_name = self.DOC_FIELDS.get(doc_type)
        if field_name is None:
            raise Http404

        if not (request.user.is_staff or str(request.user.id) == str(user_id)):
            raise Http404

        try:
            owner = User.objects.get(id=user_id)
        except (User.DoesNotExist, ValueError):
            raise Http404

        file_field = getattr(owner, field_name)
        if not file_field:
            raise Http404

        return FileResponse(file_field.open("rb"), filename=file_field.name.split("/")[-1])


class VerificationRequestsView(generics.ListAPIView):
    """
    The admin verification queue — traders awaiting CNIC approval and vets
    awaiting PVMC approval, filtered to only those who've actually
    uploaded a document (no point queuing someone who hasn't submitted
    anything yet).
    """
    serializer_class = VerificationRequestSerializer
    permission_classes = [IsAdminUser]

    def get_queryset(self):
        return User.objects.filter(
            (Q(role=User.Role.TRADER, cnic_verified=False) & ~Q(cnic_document=""))
            | (Q(role=User.Role.VET, pvmc_verified=False) & ~Q(pvmc_document=""))
        ).order_by("-created_at")


class VerifyUserView(APIView):
    """Staff-only approve/reject action for a specific user's CNIC or PVMC
    verification. Notifies the user either way, so a rejection isn't a
    silent dead end — they know to re-upload."""
    permission_classes = [IsAdminUser]

    FIELD_MAP = {
        "cnic": ("cnic_verified", "CNIC"),
        "pvmc": ("pvmc_verified", "PVMC license"),
    }

    def post(self, request, user_id):
        field = request.data.get("field")
        action = request.data.get("action")

        if field not in self.FIELD_MAP or action not in ("approve", "reject"):
            return Response({"detail": "field must be 'cnic' or 'pvmc'; action must be 'approve' or 'reject'."}, status=400)

        try:
            user = User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return Response({"detail": "User not found."}, status=404)

        verified_field, label = self.FIELD_MAP[field]
        approved = action == "approve"
        setattr(user, verified_field, approved)
        user.save(update_fields=[verified_field])

        notify(
            user=user,
            notification_type=Notification.Type.VERIFICATION_APPROVED if approved else Notification.Type.VERIFICATION_REJECTED,
            message=(
                f"Your {label} verification was approved."
                if approved
                else f"Your {label} verification was rejected. Please re-upload a valid document from your profile."
            ),
        )

        return Response(VerificationRequestSerializer(user).data)


class UserManagementListView(generics.ListAPIView):
    """Admin's user list — search/filter, backs the Admin Dashboard's Users
    page. Doesn't include staff accounts in results by default (an admin
    moderating other admins is a different, more sensitive workflow this
    doesn't attempt to build)."""
    serializer_class = UserManagementSerializer
    permission_classes = [IsAdminUser]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ["role", "is_suspended", "is_active"]
    search_fields = ["username", "email"]

    def get_queryset(self):
        return User.objects.filter(is_staff=False).order_by("-date_joined")


class UserModerationView(APIView):
    """Staff-only suspend/unsuspend/ban/unban action.

    Suspend vs. ban, deliberately distinct: suspend (is_suspended) is meant
    as a reversible, "cool off" action; ban (is_active=False) is Django's
    own standard mechanism for permanently blocking an account, and
    doubles as blocking login at the auth-backend level for free. Both are
    enforced immediately on already-issued tokens via
    EnforcingJWTAuthentication, not just on the next login attempt.
    """
    permission_classes = [IsAdminUser]

    ACTIONS = {
        "suspend": ("is_suspended", True, Notification.Type.ACCOUNT_SUSPENDED, "Your account has been suspended by an administrator."),
        "unsuspend": ("is_suspended", False, Notification.Type.ACCOUNT_REINSTATED, "Your account suspension has been lifted."),
        "ban": ("is_active", False, Notification.Type.ACCOUNT_BANNED, "Your account has been permanently banned."),
        "unban": ("is_active", True, Notification.Type.ACCOUNT_REINSTATED, "Your account ban has been lifted."),
    }

    def post(self, request, user_id):
        action = request.data.get("action")
        if action not in self.ACTIONS:
            return Response({"detail": "action must be one of: suspend, unsuspend, ban, unban."}, status=400)

        try:
            user = User.objects.get(pk=user_id, is_staff=False)
        except User.DoesNotExist:
            return Response({"detail": "User not found."}, status=404)

        field, value, notif_type, message = self.ACTIONS[action]
        setattr(user, field, value)
        user.save(update_fields=[field])

        notify(user=user, notification_type=notif_type, message=message)

        return Response(UserManagementSerializer(user).data)
