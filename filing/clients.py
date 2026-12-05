"""Client list, client dashboard and home dashboard. Read-only except for a few contact fields."""
from collections import Counter

from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.response import Response

from personal.models import TaxYear, Taxpayer
from .access import is_admin, visible
from .models import Company, Period

PAGE_SIZES = (15, 25, 50, 100)
STATUSES = ("client", "prospect", "former")
NOTE_KEYS = ("average_employees", "no_advances_to_directors", "no_off_balance_sheet",
             "audit_exemption_claimed", "directors_acknowledge", "micro_regime_applied",
             "approved_on", "signing_director")


def _iso(d):
    return d.isoformat() if d else None


def _company_row(c):
    return {"kind": "company", "id": c.id, "code": c.client_code, "privacy": c.privacy, "name": c.name,
            "status": c.client_status, "client_type": "Business", "business_type": "Limited company",
            "email": c.email, "phone": c.phone, "created": _iso(c.created_at.date())}


def _person_row(t):
    return {"kind": "person", "id": t.id, "code": t.client_code, "privacy": t.privacy, "name": t.name,
            "status": t.client_status, "client_type": "Person", "business_type": "",
            "email": t.email, "phone": t.phone, "created": _iso(t.created_at.date())}


@api_view(["GET"])
def clients(request):
    """Companies and people in one list. ?q= searches name, code, email. ?status= client|prospect|former|all."""
    q = (request.GET.get("q") or "").strip().lower()
    status = request.GET.get("status") or "active"
    try:
        size = int(request.GET.get("page_size") or 15)
        page = max(1, int(request.GET.get("page") or 1))
    except ValueError:
        return Response({"detail": "page and page_size must be whole numbers."}, status=400)
    if size not in PAGE_SIZES:
        return Response({"detail": f"page_size must be one of {list(PAGE_SIZES)}."}, status=400)
    if status not in ("active", "all") + STATUSES:
        return Response({"detail": "Unknown status filter."}, status=400)

    rows = [_company_row(c) for c in visible(Company.objects.all(), request)] + [_person_row(t) for t in visible(Taxpayer.objects.all(), request)]
    if status == "active":
        rows = [r for r in rows if r["status"] != "former"]
    elif status != "all":
        rows = [r for r in rows if r["status"] == status]
    if q:
        rows = [r for r in rows if q in r["name"].lower() or q in r["code"].lower() or q in r["email"].lower()]
    rows.sort(key=lambda r: (r["name"].lower(), r["code"]))
    total = len(rows)
    start = (page - 1) * size
    return Response({"count": total, "page": page, "page_size": size,
                     "pages": max(1, -(-total // size)), "results": rows[start:start + size]})


def _period_stage(p):
    """Honest stage labels: nothing here claims anything was filed, because submission is not built yet."""
    tb = p.trial_balances.order_by("-version").first()
    declared = p.declarations.filter(voided_at__isnull=True).exists()
    comp = getattr(p, "saved_computation", None) if hasattr(p, "saved_computation") else None
    notes = getattr(p, "accounts_notes", None) if hasattr(p, "accounts_notes") else None
    notes_done = bool(notes) and all(getattr(notes, k, None) not in (None, "") for k in NOTE_KEYS)
    tax = "Not started"
    if comp is not None and tb is not None and comp.trial_balance_version == tb.version:
        tax = "Computed"
    elif comp is not None:
        tax = "Out of date"
    acc = "Not started"
    if tb is not None:
        acc = "Draft"
        if declared and notes_done:
            acc = "Ready for review"
    return {"has_trial_balance": tb is not None, "declared": declared, "tax_stage": tax,
            "tax_total": str(comp.total_tax) if comp is not None and tax == "Computed" else None,
            "accounts_stage": acc}


@api_view(["GET", "PATCH"])
def company_detail(request, company_id):
    c = get_object_or_404(Company, pk=company_id)
    if request.method == "PATCH":
        data = request.data
        if "client_status" in data:
            if data["client_status"] not in STATUSES:
                return Response({"detail": f"client_status must be one of {list(STATUSES)}."}, status=400)
            c.client_status = data["client_status"]
        if "email" in data:
            from django.core.exceptions import ValidationError
            from django.core.validators import validate_email
            e = str(data["email"] or "").strip()
            if e:
                try:
                    validate_email(e)
                except ValidationError:
                    return Response({"detail": "That email address is not valid."}, status=400)
            c.email = e
        if "phone" in data:
            ph = str(data["phone"] or "").strip()
            if len(ph) > 30:
                return Response({"detail": "Phone number is too long."}, status=400)
            c.phone = ph
        if "privacy" in data:
            if not is_admin(request.user):
                return Response({"detail": "Only an Admin can make a client private or public."}, status=403)
            if data["privacy"] not in ("public", "private"):
                return Response({"detail": "privacy must be public or private."}, status=400)
            c.privacy = data["privacy"]
        c.save()
    periods = []
    for p in c.periods.order_by("-end"):
        periods.append({"id": p.id, "start": _iso(p.start), "end": _iso(p.end), "status": p.status, **_period_stage(p)})
    return Response({**_company_row(c), "number": c.number, "utr": c.utr, "address": c.registered_address,
                     "incorporation_date": _iso(c.incorporation_date), "directors": c.directors,
                     "standard": c.standard, "associated_companies": c.associated_companies,
                     "periods": periods})


@api_view(["GET"])
def home(request):
    recent = []
    hidden = Company.objects.none() if is_admin(request.user) else Company.objects.filter(privacy="private")
    for p in Period.objects.select_related("company").exclude(company__in=hidden).order_by("-updated_at", "-id")[:8]:
        recent.append({"client_code": p.company.client_code, "company_id": p.company_id, "client": p.company.name,
                       "period_id": p.id, "year_end": _iso(p.end), "stage": _period_stage(p)["accounts_stage"],
                       "last_accessed": p.updated_at.isoformat() if p.updated_at else None})
    years = TaxYear.objects.all() if is_admin(request.user) else TaxYear.objects.exclude(taxpayer__privacy="private")
    latest = years.order_by("-start_year").values_list("start_year", flat=True).first()
    sa = None
    if latest is not None:
        counts = Counter(years.filter(start_year=latest).values_list("status", flat=True))
        sa = {"label": f"{latest}/{str(latest + 1)[2:]}", "counts": dict(counts), "total": sum(counts.values())}
    return Response({"clients": {"companies": visible(Company.objects, request).exclude(client_status="former").count(),
                                 "people": visible(Taxpayer.objects, request).exclude(client_status="former").count()},
                     "recent_accounts": recent, "self_assessment": sa})