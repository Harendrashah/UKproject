from django.contrib.auth import get_user_model
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from .tokens import TokenError, read_token


def user_from_header(header):
    """Returns the active user for 'Bearer <access token>', None if no header. Raises TokenError if bad."""
    if not header:
        return None
    parts = header.split()
    if len(parts) != 2 or parts[0] != "Bearer":
        raise TokenError("Bad Authorization header.")
    p = read_token(parts[1], "access")
    user = get_user_model().objects.filter(pk=p["sub"], is_active=True).first()
    if user is None:
        raise TokenError("User not found or disabled.")
    return user


class JWTAuthentication(BaseAuthentication):
    def authenticate(self, request):
        try:
            user = user_from_header(request.META.get("HTTP_AUTHORIZATION", ""))
        except TokenError as e:
            raise AuthenticationFailed(str(e))
        return None if user is None else (user, None)

    def authenticate_header(self, request):
        return "Bearer"