from rest_framework.permissions import BasePermission

from .models import role_of


class IsAdminRole(BasePermission):
    message = "Only an Admin can do this."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and role_of(request.user) == "admin")