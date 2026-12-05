"""Private clients: only an Admin can see or open a client marked private. Staff get 404, as if it did not exist."""
from rest_framework.exceptions import NotFound
from rest_framework.permissions import BasePermission

from users.models import role_of


def is_admin(user):
    return bool(user and user.is_authenticated and role_of(user) == "admin")


def visible(queryset, request):
    """Admins see everything. Everyone else does not see private clients."""
    return queryset if is_admin(request.user) else queryset.exclude(privacy="private")


class PrivateClientAccess(BasePermission):
    """Applies to every route that names a company, period, taxpayer or tax year."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated or is_admin(request.user):
            return True
        from personal.models import TaxYear, Taxpayer
        from .models import Company, Period
        kw = getattr(view, "kwargs", {}) or {}
        owner = None
        if "company_id" in kw:
            owner = Company.objects.filter(pk=kw["company_id"]).first()
        elif "period_id" in kw:
            p = Period.objects.select_related("company").filter(pk=kw["period_id"]).first()
            owner = p.company if p else None
        elif "taxpayer_id" in kw:
            owner = Taxpayer.objects.filter(pk=kw["taxpayer_id"]).first()
        elif "tax_year_id" in kw:
            t = TaxYear.objects.select_related("taxpayer").filter(pk=kw["tax_year_id"]).first()
            owner = t.taxpayer if t else None
        if owner is not None and owner.privacy == "private":
            raise NotFound()
        return True