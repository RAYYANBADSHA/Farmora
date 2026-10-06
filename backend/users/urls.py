from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    RegisterView,
    VerifyRegistrationOTPView,
    ResendRegistrationOTPView,
    GoogleLoginView,
    LoginView,
    VerifyTwoFactorView,
    LogoutView,
    PasswordForgotView,
    PasswordResetView,
    PasswordChangeView,
    AccountDeleteView,
    VetApplicationView,
    ProfileView,
    PublicUserProfileView,
    ServeVerificationDocument,
    VerificationRequestsView,
    VerifyUserView,
    UserManagementListView,
    AdminUserDetailView,
    UserModerationView,
)

app_name = "users"

urlpatterns = [
    path("register/", RegisterView.as_view(), name="register"),
    path("register/verify/", VerifyRegistrationOTPView.as_view(), name="register-verify"),
    path("register/resend/", ResendRegistrationOTPView.as_view(), name="register-resend"),
    path("social/google/", GoogleLoginView.as_view(), name="google-login"),
    path("login/", LoginView.as_view(), name="login"),
    path("login/verify/", VerifyTwoFactorView.as_view(), name="login-verify"),
    path("login/refresh/", TokenRefreshView.as_view(), name="login_refresh"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("password/forgot/", PasswordForgotView.as_view(), name="password-forgot"),
    path("password/reset/", PasswordResetView.as_view(), name="password-reset"),
    path("password/change/", PasswordChangeView.as_view(), name="password-change"),
    path("account/delete/", AccountDeleteView.as_view(), name="account-delete"),
    path("vet-application/", VetApplicationView.as_view(), name="vet-application"),
    path("profile/", ProfileView.as_view(), name="profile"),
    path("<uuid:pk>/public-profile/", PublicUserProfileView.as_view(), name="public-profile"),
    path(
        "documents/<str:doc_type>/<uuid:user_id>/",
        ServeVerificationDocument.as_view(),
        name="serve-verification-document",
    ),
    path("admin/verification-requests/", VerificationRequestsView.as_view(), name="verification-requests"),
    path("admin/verify/<uuid:user_id>/", VerifyUserView.as_view(), name="verify-user"),
    path("admin/users/", UserManagementListView.as_view(), name="admin-users"),
    path("admin/users/<uuid:pk>/", AdminUserDetailView.as_view(), name="admin-user-detail"),
    path("admin/users/<uuid:user_id>/moderate/", UserModerationView.as_view(), name="admin-user-moderate"),
]
