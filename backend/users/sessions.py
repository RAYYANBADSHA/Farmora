"""Issuing and revoking login sessions (JWT pairs)."""

from django.db.models import F
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken


def issue_tokens(user):
    """The {refresh, access} pair every login path returns, with the role
    and username claims the frontend routes on, and the session version
    (copied onto every access token minted from this refresh token)."""
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role
    refresh["username"] = user.username
    refresh["ver"] = user.session_version
    return {"refresh": str(refresh), "access": str(refresh.access_token)}


def revoke_all_sessions(user):
    """Log out everywhere: blacklist every refresh token this user holds and
    bump session_version so already-issued access tokens are rejected too
    (see config/jwt_enforcement.py)."""
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)
    type(user).objects.filter(pk=user.pk).update(session_version=F("session_version") + 1)
    user.refresh_from_db(fields=["session_version"])
