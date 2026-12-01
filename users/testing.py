"""Test helper: every test client is signed in as an Admin by default, so existing API tests keep working.
Auth tests that need to be signed out use django.test.client.Client directly."""
from django.contrib.auth import get_user_model
from django.test.client import Client

from .models import Profile
from .tokens import make_token


def admin_header():
    user, _ = get_user_model().objects.get_or_create(username="test-admin")
    Profile.objects.get_or_create(user=user, defaults={"role": "admin"})
    return "Bearer " + make_token(user, "access")


class AuthedClient(Client):
    def request(self, **request):
        if "HTTP_AUTHORIZATION" not in request:
            request["HTTP_AUTHORIZATION"] = admin_header()
        return super().request(**request)


def patch_api_client():
    """rest_framework's APIClient (used by some tests) gets the same default sign-in."""
    from rest_framework.test import APIClient
    if getattr(APIClient, "_admin_patched", False):
        return
    original = APIClient.request

    def request(self, **kwargs):
        if "HTTP_AUTHORIZATION" not in kwargs and "HTTP_AUTHORIZATION" not in self._credentials:
            kwargs["HTTP_AUTHORIZATION"] = admin_header()
        return original(self, **kwargs)

    APIClient.request = request
    APIClient._admin_patched = True