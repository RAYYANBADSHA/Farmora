from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.middleware import BaseMiddleware
from django.contrib.auth.models import AnonymousUser
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import AccessToken

from config.jwt_enforcement import token_predates_revocation


@database_sync_to_async
def get_user_from_token(token):
    from users.models import User

    try:
        validated = AccessToken(token)
        user = User.objects.get(id=validated["user_id"])
        # Same enforcement as EnforcingJWTAuthentication for the REST API —
        # a suspended/banned user shouldn't be able to bid or message live
        # over an existing WebSocket connection either.
        if not user.is_active or user.is_suspended or token_predates_revocation(user, validated):
            return AnonymousUser()
        return user
    except (InvalidToken, TokenError, User.DoesNotExist, KeyError):
        return AnonymousUser()


class JWTAuthMiddleware(BaseMiddleware):
    """
    Reads ?token=<access_token> from the WebSocket connection URL and
    authenticates the user for the duration of that connection.
    Frontend usage: new WebSocket(`ws://host/ws/auction/<id>/?token=${accessToken}`)
    """

    async def __call__(self, scope, receive, send):
        query_string = scope.get("query_string", b"").decode()
        token = parse_qs(query_string).get("token", [None])[0]
        scope["user"] = await get_user_from_token(token) if token else AnonymousUser()
        return await super().__call__(scope, receive, send)
