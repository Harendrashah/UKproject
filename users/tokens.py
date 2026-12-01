"""Signed JWTs (HS256, PyJWT). Two kinds: a short 'access' token and a longer 'refresh' token.
The kind is inside the token, so a refresh token can never be used as an access token or the other way round."""
import time

import jwt
from django.conf import settings

ACCESS_SECONDS = 30 * 60
REFRESH_SECONDS = 7 * 24 * 3600


class TokenError(Exception):
    pass


def make_token(user, kind, seconds=None):
    now = int(time.time())
    life = seconds if seconds is not None else (ACCESS_SECONDS if kind == "access" else REFRESH_SECONDS)
    return jwt.encode({"sub": str(user.pk), "typ": kind, "iat": now, "exp": now + life},
                      settings.SECRET_KEY, algorithm="HS256")


def read_token(token, kind):
    try:
        p = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"], options={"require": ["exp", "sub", "typ"]})
    except jwt.ExpiredSignatureError:
        raise TokenError("Your session has expired. Please sign in again.")
    except jwt.PyJWTError:
        raise TokenError("Invalid token.")
    if p.get("typ") != kind:
        raise TokenError("Wrong kind of token.")
    return p