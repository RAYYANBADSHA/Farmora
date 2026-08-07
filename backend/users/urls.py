from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    RegisterView,
    LoginView,
    ProfileView,
    ServeVerificationDocument,
    VerificationRequestsView,
    VerifyUserView,
    UserManagementListView,
    UserModerationView,
)

app_name = "users"

urlpatterns = [
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("login/refresh/", TokenRefreshView.as_view(), name="login_refresh"),
    path("profile/", ProfileView.as_view(), name="profile"),
    path(
        "documents/<str:doc_type>/<uuid:user_id>/",
        ServeVerificationDocument.as_view(),
        name="serve-verification-document",
    ),
    path("admin/verification-requests/", VerificationRequestsView.as_view(), name="verification-requests"),
    path("admin/verify/<uuid:user_id>/", VerifyUserView.as_view(), name="verify-user"),
    path("admin/users/", UserManagementListView.as_view(), name="admin-users"),
    path("admin/users/<uuid:user_id>/moderate/", UserModerationView.as_view(), name="admin-user-moderate"),
]
