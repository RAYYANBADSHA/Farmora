from django.conf import settings
from django.db.models import Q
from django.http import FileResponse, Http404
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
import requests
from rest_framework import generics, permissions, filters, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from audit.services import record
from notifications.models import Notification
from notifications.services import notify
from . import two_factor
from .models import User
from .registration_otp import send_registration_otp, verify_registration_otp, OTP_VALIDITY, OTP_RESEND_COOLDOWN
from .sessions import issue_tokens, revoke_all_sessions
from .utils import unique_username_from_email
from .serializers import (
    RegisterSerializer,
    UserProfileSerializer,
    PublicUserProfileSerializer,
    CustomTokenObtainPairSerializer,
    VerificationRequestSerializer,
    UserManagementSerializer,
    AdminUserDetailSerializer,
    PasswordForgotSerializer,
    PasswordResetSerializer,
    PasswordChangeSerializer,
    AccountDeleteSerializer,
    VetApplicationSerializer,
    UnverifiedAccount,
)


class IsAdminUser(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


class RegisterView(generics.CreateAPIView):
    """
    Registration is now two steps: this creates the account and sends a
    one-time code to whichever contact channel the signup used (phone if
    given, else email — see registration_otp.channel_for), but does NOT
    log the user in. Response tells the frontend where the code went
    (masked) so it can show the right "we sent a code to ***@..." message
    and route to the code-entry screen. VerifyRegistrationOTPView is what
    actually issues login tokens, once the code checks out.
    """
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        channel, destination = send_registration_otp(user)
        return Response(
            {"username": user.username, "otp_channel": channel, "otp_destination": destination},
            status=status.HTTP_201_CREATED,
        )


class VerifyRegistrationOTPView(APIView):
    """
    POST {username, code} — confirms the code sent at registration and, on
    success, logs the account straight in (same token shape LoginView
    returns) so the frontend doesn't need a second round trip.
    """
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    def post(self, request):
        username = request.data.get("username")
        code = request.data.get("code")
        if not username or not code:
            return Response({"detail": "username and code are required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist:
            # Same message as a wrong code — don't reveal whether the
            # username exists.
            return Response({"detail": "That code is incorrect or has expired."}, status=status.HTTP_400_BAD_REQUEST)

        if not verify_registration_otp(user, code):
            return Response({"detail": "That code is incorrect or has expired."}, status=status.HTTP_400_BAD_REQUEST)

        return Response(issue_tokens(user), status=status.HTTP_200_OK)


def _login_response(user):
    """Tokens for a normal account; for staff, the second-factor challenge
    instead (see users/two_factor.py). Every login path ends here, so no
    path (password, Google) can skip the staff code."""
    if two_factor.requires_two_factor(user):
        if not user.email:
            return Response(
                {"detail": "This admin account has no email address for its login code. Add one in Django admin."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        challenge, destination = two_factor.start_challenge(user)
        return Response(
            {"two_factor_required": True, "challenge": challenge, "otp_destination": destination},
            status=status.HTTP_200_OK,
        )
    return Response(issue_tokens(user), status=status.HTTP_200_OK)


class GoogleLoginView(APIView):
    """
    POST {credential} — credential is the ID token Google Identity
    Services hands back to the frontend after a successful Google sign-in.

    Verified via a plain GET to Google's tokeninfo endpoint (requests only,
    no google-auth SDK — same "no new dependency for one HTTP call" choice
    as chatbot/provider.py and users/sms.py) rather than trusting the
    frontend's claim about who signed in.

    Finds an existing account by email, or creates one — Google has
    already verified the email, so the new account starts fully verified
    (skips the OTP step entirely, same as any Google-login user would
    expect).
    """
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        if not settings.GOOGLE_CLIENT_ID:
            return Response(
                {"detail": "Google sign-in isn't set up on this site yet."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        credential = request.data.get("credential")
        if not credential:
            return Response({"detail": "Missing Google credential."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            resp = requests.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"id_token": credential},
                timeout=10,
            )
        except requests.RequestException:
            return Response(
                {"detail": "Couldn't reach Google to verify that sign-in. Try again."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        if resp.status_code != 200:
            return Response({"detail": "That Google sign-in couldn't be verified."}, status=status.HTTP_400_BAD_REQUEST)

        payload = resp.json()
        if payload.get("aud") != settings.GOOGLE_CLIENT_ID:
            return Response({"detail": "That Google sign-in couldn't be verified."}, status=status.HTTP_400_BAD_REQUEST)

        email = payload.get("email")
        if not email or payload.get("email_verified") not in ("true", True):
            return Response({"detail": "That Google account has no verified email."}, status=status.HTTP_400_BAD_REQUEST)

        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            user = User.objects.create_user(
                username=unique_username_from_email(User, email),
                email=email,
                password=None,
                first_name=payload.get("given_name", "")[:150],
                last_name=payload.get("family_name", "")[:150],
            )

        if not user.is_active:
            return Response({"detail": "This account has been banned."}, status=status.HTTP_403_FORBIDDEN)
        if user.is_suspended:
            return Response({"detail": "This account is currently suspended."}, status=status.HTTP_403_FORBIDDEN)

        if not user.email_verified:
            # Pre-account-takeover guard. An unverified account with this
            # email may have been registered by someone else, who chose its
            # password without ever proving they own the inbox. Google has
            # now proven the real owner is signing in, so whatever password
            # was set before that proof is discarded — otherwise this login
            # would "verify" the account and hand the squatter a working
            # password into it. The owner keeps access through Google.
            user.email_verified = True
            user.set_unusable_password()
            user.registration_otp_code = None
            user.registration_otp_expires_at = None
            user.save(update_fields=["email_verified", "password", "registration_otp_code", "registration_otp_expires_at"])

        return _login_response(user)


class ResendRegistrationOTPView(APIView):
    """POST {username} — sends a fresh code, replacing any unexpired one.
    Rate-limited by a short cooldown so the resend button can't be used to
    spam an inbox or a phone."""
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    def post(self, request):
        username = request.data.get("username")
        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist:
            return Response({"detail": "Invalid request."}, status=status.HTTP_400_BAD_REQUEST)

        if user.is_registration_verified:
            return Response({"detail": "This account is already verified — log in instead."}, status=status.HTTP_400_BAD_REQUEST)

        if user.registration_otp_expires_at:
            sent_at = user.registration_otp_expires_at - OTP_VALIDITY
            if timezone.now() < sent_at + OTP_RESEND_COOLDOWN:
                return Response(
                    {"detail": "Please wait a few seconds before requesting another code."},
                    status=status.HTTP_429_TOO_MANY_REQUESTS,
                )

        channel, destination = send_registration_otp(user)
        return Response({"otp_channel": channel, "otp_destination": destination}, status=status.HTTP_200_OK)


class LoginView(APIView):
    """POST {username, password} — username may also be the email. Returns
    tokens, or for staff a second-factor challenge (see _login_response)."""
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        serializer = CustomTokenObtainPairSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except UnverifiedAccount as unverified:
            user = unverified.user
            # Respect the resend cooldown so repeated login clicks don't
            # flood the inbox; the previous code is still valid then.
            recently_sent = (
                user.registration_otp_expires_at
                and timezone.now() < user.registration_otp_expires_at - OTP_VALIDITY + OTP_RESEND_COOLDOWN
            )
            if recently_sent:
                from .registration_otp import _mask_email, _mask_phone
                channel = user.registration_otp_channel or "email"
                destination = _mask_phone(user.phone_number) if channel == "phone" else _mask_email(user.email)
            else:
                channel, destination = send_registration_otp(user)
            return Response(
                {
                    "detail": "Please verify your account. We've sent you a new code.",
                    "code": "account_unverified",
                    "username": user.username,
                    "otp_channel": channel,
                    "otp_destination": destination,
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        return _login_response(serializer.user)


class VerifyTwoFactorView(APIView):
    """POST {challenge, code} — second step of a staff login."""
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        invalid = Response({"detail": "That code is incorrect or has expired."}, status=status.HTTP_400_BAD_REQUEST)
        user_id = two_factor.user_id_from_challenge(request.data.get("challenge", ""))
        if not user_id:
            return invalid
        user = User.objects.filter(pk=user_id, is_active=True, is_suspended=False).first()
        if user is None or not two_factor.verify_code(user, request.data.get("code", "")):
            return invalid
        return Response(issue_tokens(user), status=status.HTTP_200_OK)


class LogoutView(APIView):
    """POST {refresh} — blacklists the refresh token, so logging out ends
    the session on the server, not just in this browser's storage. The
    short-lived access token simply expires."""
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        try:
            RefreshToken(request.data.get("refresh", "")).blacklist()
        except TokenError:
            pass  # already invalid/expired — the outcome the caller wanted
        return Response(status=status.HTTP_204_NO_CONTENT)


class PasswordForgotView(APIView):
    """POST {email} — emails a reset link. Always answers the same way,
    whether or not the email has an account, so it can't be used to find
    out who is registered."""
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        from django.contrib.auth.tokens import default_token_generator
        from django.core.mail import send_mail
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode

        serializer = PasswordForgotSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(email__iexact=serializer.validated_data["email"], is_active=True).first()
        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            link = f"{settings.FRONTEND_URL}/reset-password?uid={uid}&token={token}"
            try:
                send_mail(
                    subject="Reset your Farmora password",
                    message=(
                        f"Someone asked to reset the password for your Farmora account.\n\n"
                        f"Open this link to choose a new password:\n{link}\n\n"
                        f"The link stops working once it's used or your password changes. "
                        f"If this wasn't you, you can ignore this email."
                    ),
                    from_email=None,
                    recipient_list=[user.email],
                    fail_silently=False,
                )
            except Exception:
                import logging
                logging.getLogger(__name__).exception("Failed to send password reset email to %s", user.email)
        return Response({"detail": "If that email has an account, a reset link is on its way."})


class PasswordResetView(APIView):
    """POST {uid, token, password, password_confirm} — completes a reset.
    Logs out every existing session: if the reset was needed because
    someone else got in, they must not stay in."""
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        user.set_password(serializer.validated_data["password"])
        # Following the emailed link proves the inbox, same as the
        # registration code would have.
        user.email_verified = True
        user.save(update_fields=["password", "email_verified"])
        revoke_all_sessions(user)
        return Response({"detail": "Password updated. You can log in now."})


class PasswordChangeView(APIView):
    """POST {current_password, new_password, new_password_confirm}. An
    account created through Google has no password yet; it can set one
    here without a current one. Other sessions are logged out; this one
    gets fresh tokens."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])
        revoke_all_sessions(user)
        return Response(issue_tokens(user))


class AccountDeleteView(APIView):
    """POST {password} — permanently deletes the account's personal data.

    The row itself is anonymised rather than removed: payments (financial
    records the platform must keep), reviews and the other side's message
    history all point at it. What goes: name, email, phone, CNIC, licence,
    documents, photo, location, and the ability to log in."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = AccountDeleteSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        from .deletion import delete_account
        delete_account(request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class VetApplicationView(APIView):
    """POST (multipart) {pvmc_license_number, pvmc_document, specialization,
    consultation_fee} — a trader applies to practise as a vet. The account
    becomes a VET awaiting PVMC verification and joins the admin's existing
    verification queue; it's listed in the vet directory only once an admin
    approves the licence."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = VetApplicationSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = request.user
        for field, value in serializer.validated_data.items():
            setattr(user, field, value)
        user.role = User.Role.VET
        user.pvmc_verified = False
        user.save()
        return Response(UserProfileSerializer(user, context={"request": request}).data)


class ProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = UserProfileSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user


class PublicUserProfileView(generics.RetrieveAPIView):
    """GET /api/users/<uuid:pk>/public-profile/ — anyone (logged in or not)
    can look up a seller/vet's public profile, e.g. by clicking their name
    from a listing or a conversation. See PublicUserProfileSerializer for
    exactly which fields that exposes."""
    queryset = User.objects.all()
    serializer_class = PublicUserProfileSerializer
    permission_classes = [permissions.AllowAny]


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
        record(request.user, f"verification.{action}", user, {"field": field})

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
        # Signups that never entered their code aren't accounts yet.
        return User.objects.filter(is_staff=False).exclude(User.pending_registration_filter()).order_by("-date_joined")


class AdminUserDetailView(generics.RetrieveAPIView):
    """GET /api/auth/admin/users/<uuid:pk>/ — the full detail view behind
    clicking a user in the admin Users list. See AdminUserDetailSerializer
    for exactly what that includes."""
    queryset = User.objects.all()
    serializer_class = AdminUserDetailSerializer
    permission_classes = [IsAdminUser]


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
        record(request.user, f"user.{action}", user, {"reason": (request.data.get("reason") or "")[:500]})

        notify(user=user, notification_type=notif_type, message=message)

        return Response(UserManagementSerializer(user).data)
