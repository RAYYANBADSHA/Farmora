from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication


class EnforcingJWTAuthentication(JWTAuthentication):
    """
    Standard JWTAuthentication only checks the token's own validity — it
    doesn't re-check the user's current account state. That means a user
    suspended or banned mid-session would keep working with their existing
    access token until it naturally expires (up to ACCESS_TOKEN_LIFETIME).
    This subclass re-checks is_active/is_suspended on every authenticated
    request, so a suspension or ban takes effect immediately, not just on
    the next login attempt.
    """

    def get_user(self, validated_token):
        user = super().get_user(validated_token)

        if not user.is_active:
            raise AuthenticationFailed("This account has been banned.", code="account_banned")

        if user.is_suspended:
            raise AuthenticationFailed("This account is currently suspended.", code="account_suspended")

        return user
