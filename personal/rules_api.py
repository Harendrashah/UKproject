"""Tax rates screen: any signed-in user can read the rates; only an Admin can add or change a year."""
from rest_framework.decorators import api_view
from rest_framework.response import Response

from filing.access import is_admin
from .models import RuleSet
from .rule_schema import KINDS, RuleError, clean

FIRST_YEAR, LAST_YEAR = 2015, 2040


def _label(y):
    return f"{y}-{str(y + 1)[2:]}"


def _meta(r):
    return {"year": r.start_year, "label": _label(r.start_year), "confirmed": r.confirmed, "version": r.version,
            "source": r.source, "updated_by": r.updated_by, "updated_at": r.updated_at.isoformat()}


@api_view(["GET"])
def rules_index(request):
    kinds = [{"kind": k, "label": v[0], "fields": [{"key": f[0], "label": f[1], "type": f[2]} for f in v[1]]} for k, v in KINDS.items()]
    years = {k: [_meta(r) for r in RuleSet.objects.filter(kind=k).order_by("-start_year")] for k in KINDS}
    return Response({"kinds": kinds, "years": years, "can_edit": is_admin(request.user)})


@api_view(["GET", "PUT"])
def rule_detail(request, kind, year):
    if kind not in KINDS:
        return Response({"detail": "Unknown kind of rule."}, status=404)
    row = RuleSet.objects.filter(kind=kind, start_year=year).first()
    if request.method == "GET":
        if row is None:
            return Response({"detail": f"No {KINDS[kind][0]} rates are saved for {_label(year)}."}, status=404)
        return Response({**_meta(row), "kind": kind, "values": row.values, "notes": row.notes,
                         "history": [{"version": h["version"], "updated_by": h["updated_by"], "updated_at": h["updated_at"],
                                      "confirmed": h["confirmed"]} for h in row.history]})
    if not is_admin(request.user):
        return Response({"detail": "Only an Admin can change tax rates."}, status=403)
    if not FIRST_YEAR <= year <= LAST_YEAR:
        return Response({"detail": f"The tax year must be between {FIRST_YEAR} and {LAST_YEAR}."}, status=400)
    d = request.data
    source = str(d.get("source") or "").strip()
    if not source.startswith("https://") or len(source) > 500:
        return Response({"detail": "Give the source as a web address starting with https:// (for example the gov.uk page the rates came from)."}, status=400)
    notes = str(d.get("notes") or "").strip()
    if len(notes) > 2000:
        return Response({"detail": "Notes must be at most 2000 characters."}, status=400)
    if not isinstance(d.get("confirmed", False), bool):
        return Response({"detail": "confirmed must be true or false."}, status=400)
    try:
        values = clean(kind, d.get("values"))
    except RuleError as e:
        return Response({"detail": str(e)}, status=400)
    user = request.user.get_username()
    if row is None:
        row = RuleSet.objects.create(kind=kind, start_year=year, values=values, source=source, notes=notes,
                                     confirmed=bool(d.get("confirmed")), updated_by=user)
    else:
        history = (row.history or []) + [{"version": row.version, "values": row.values, "source": row.source, "notes": row.notes,
                                          "confirmed": row.confirmed, "updated_by": row.updated_by, "updated_at": row.updated_at.isoformat()}]
        row.history = history[-50:]
        row.values, row.source, row.notes = values, source, notes
        row.confirmed = bool(d.get("confirmed"))
        row.version += 1
        row.updated_by = user
        row.save()
    return Response({**_meta(row), "kind": kind, "values": row.values, "notes": row.notes}, status=200)