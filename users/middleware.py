from .authentication import user_from_header
from .models import AuditLog
from .tokens import TokenError

SAFE = {"GET", "HEAD", "OPTIONS"}


class AuditMiddleware:
    """Logs every request that can change data (and every refused one) under /api/. Never breaks a response."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        try:
            p = request.path
            if p.startswith("/api/") and request.method not in SAFE and not p.endswith("/auth/login"):
                try:
                    user = user_from_header(request.META.get("HTTP_AUTHORIZATION", ""))
                except TokenError:
                    user = None
                AuditLog.objects.create(
                    user=user, username=user.get_username() if user else "", method=request.method, path=p[:300],
                    status=response.status_code, ip=request.META.get("REMOTE_ADDR") or None)
        except Exception:
            pass
        return response