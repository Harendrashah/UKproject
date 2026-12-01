from django.conf import settings
from django.db import models


class Profile(models.Model):
    """Only two roles exist: admin and staff."""
    ROLES = [("admin", "Admin"), ("staff", "Staff")]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=10, choices=ROLES, default="staff")


class AuditLog(models.Model):
    """Who did what, and when. Request bodies are never stored (they can hold tax and personal data)."""
    at = models.DateTimeField(auto_now_add=True, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    username = models.CharField(max_length=150, blank=True, db_index=True)
    event = models.CharField(max_length=20, blank=True)        # login_ok | login_failed | "" for ordinary requests
    method = models.CharField(max_length=10, blank=True)
    path = models.CharField(max_length=300, blank=True)
    status = models.PositiveSmallIntegerField(null=True, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]


def role_of(user):
    p = getattr(user, "profile", None)
    if p is not None:
        return p.role
    return "admin" if user.is_superuser else "staff"