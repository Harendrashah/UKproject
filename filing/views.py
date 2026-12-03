from rest_framework import status
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response
from django.shortcuts import get_object_or_404

from . import services
from .models import Company, Period, SavedComputation
from .serializers import CompanySerializer, PeriodSerializer
from .upload import UploadError, parse_csv


def _issues(issues):
    return [i.as_dict() for i in issues]


@api_view(["GET", "POST"])
def create_company(request):
    if request.method == "GET":
        return Response(CompanySerializer(Company.objects.order_by("name"), many=True).data)
    s = CompanySerializer(data=request.data)
    s.is_valid(raise_exception=True)
    s.save()
    return Response(s.data, status=status.HTTP_201_CREATED)


@api_view(["GET", "POST"])
def create_period(request, company_id):
    company = get_object_or_404(Company, pk=company_id)
    if request.method == "GET":
        return Response({"company": CompanySerializer(company).data,
                         "periods": PeriodSerializer(company.periods.all(), many=True).data})
    s = PeriodSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    period = s.save(company=company, standard=company.standard)
    return Response(PeriodSerializer(period).data, status=status.HTTP_201_CREATED)


@api_view(["PUT"])
@parser_classes([JSONParser])
def save_trial_balance(request, period_id):
    """Save on-screen TB as a draft (TB.9). Drafts may be unbalanced; checks run at Proceed."""
    period = get_object_or_404(Period, pk=period_id)
    rows = request.data.get("lines")
    if not isinstance(rows, list):
        return Response({"detail": "'lines' must be a list."}, status=400)
    tb = services.save_trial_balance(period, rows, source="screen")
    result, issues = services.run_checks(period)
    return Response({"version": tb.version, "total_debit": str(result.total_debit),
                     "total_credit": str(result.total_credit), "difference": str(result.difference),
                     "issues": _issues(issues)})


@api_view(["POST"])
@parser_classes([MultiPartParser])
def upload_trial_balance(request, period_id):
    period = get_object_or_404(Period, pk=period_id)
    f = request.FILES.get("file")
    if f is None:
        return Response({"detail": "No file uploaded."}, status=400)
    try:
        rows = parse_csv(f, f.name)
    except UploadError as e:
        return Response({"detail": str(e)}, status=422)
    result, issues = services.run_checks(period, raw_rows=rows)
    structural = [i for i in issues if i.code in {
        "TB_MISSING_CODE", "TB_DUPLICATE_CODE", "TB_UNKNOWN_CODE", "TB_BAD_AMOUNT"}]
    if structural:  # never guess: nothing is stored, errors listed for correction (TB.2)
        return Response({"saved": False, "issues": _issues(issues)}, status=422)
    tb = services.save_trial_balance(period, rows, source="upload")
    return Response({"saved": True, "version": tb.version, "total_debit": str(result.total_debit),
                     "total_credit": str(result.total_credit), "difference": str(result.difference),
                     "issues": _issues(issues)}, status=201)


@api_view(["POST"])
def proceed(request, period_id):
    period = get_object_or_404(Period, pk=period_id)
    name = (request.data.get("name") or "").strip()
    role = request.data.get("role")
    if not name or role not in ("director", "authorised_agent"):
        return Response({"detail": "Declaration needs a name and a role (director or authorised_agent)."}, status=400)
    if services.current_tb(period) is None:
        return Response({"detail": "No trial balance saved."}, status=422)
    decl, issues = services.proceed(period, name, role)
    if issues:
        return Response({"proceeded": False, "issues": _issues(issues)}, status=422)
    return Response({"proceeded": True, "declaration_id": decl.id, "trial_balance_version": decl.trial_balance.version})


@api_view(["POST"])
def tax_charge(request):
    """Stateless corporation tax charge for a period of account (CT.2 + CT.7).

    Later this will read taxable profits from the saved tax bridge (CT.3); for now they are an input.
    """
    from datetime import date
    from decimal import Decimal
    from .checks import AmountError, parse_amount
    from .tax import TaxError, compute_for_period_of_account

    d = request.data
    try:
        start, end = date.fromisoformat(d["start"]), date.fromisoformat(d["end"])
        ttp = parse_amount(d["taxable_profits"]) if "taxable_profits" in d else None
        if ttp is None:
            return Response({"detail": "taxable_profits is required."}, status=400)
        dist = parse_amount(d.get("exempt_distributions"))
        assoc = d.get("associated_companies", 0)
        if isinstance(assoc, bool) or not isinstance(assoc, int) or assoc < 0:
            return Response({"detail": "associated_companies must be a whole number, 0 or more."}, status=400)
        results = compute_for_period_of_account(start, end, ttp, assoc, dist)
    except (KeyError, ValueError, AmountError, TaxError) as e:
        return Response({"detail": f"Cannot compute: {e}"}, status=422)
    return Response({
        "computations": [r.as_dict() for r in results],
        "total_tax": str(sum((r.tax for r in results), Decimal("0.00"))),
    })


@api_view(["POST"])
def tax_computation(request, period_id):
    """TB -> accounting profit -> tax bridge -> taxable profit -> tax charge -> CT600 preview, for a period."""
    from decimal import Decimal
    from .bridge import BridgeError, build_bridge
    from .checks import AmountError, parse_amount
    from .ct600 import Ct600Error, build_ct600
    from .models import Account
    from .tax import TaxError, compute_for_period_of_account

    period = get_object_or_404(Period, pk=period_id)
    tb = services.current_tb(period)
    if tb is None:
        return Response({"detail": "No trial balance saved."}, status=422)
    _, issues = services.run_checks(period)
    if issues:  # never compute tax from a trial balance that fails its checks
        return Response({"detail": "Fix the trial balance first.", "issues": _issues(issues)}, status=422)
    d = request.data
    try:
        capital_result = None
        ca, bc = parse_amount(d.get("capital_allowances")), Decimal("0.00")
        losses = parse_amount(d.get("losses_brought_forward"))
        dist = parse_amount(d.get("exempt_distributions"))
        assoc = d.get("associated_companies", period.company.associated_companies)
        if isinstance(assoc, bool) or not isinstance(assoc, int) or assoc < 0:
            return Response({"detail": "associated_companies must be a whole number, 0 or more."}, status=400)
        if d.get("capital") is not None:
            if "capital_allowances" in d:
                return Response({"detail": "Send either 'capital' (pool calculation) or 'capital_allowances' (a total), not both."}, status=400)
            from .capital import compute_capital_allowances
            from .capital_input import parse_capital_input
            capital_result = compute_capital_allowances(
                period.start, period.end, associated=assoc, **parse_capital_input(d["capital"]))
            ca, bc = capital_result.total_allowances, capital_result.balancing_charges
        accounts = {a.code: a for a in Account.objects.all()}
        bridge = build_bridge(services.rows_of(tb), accounts, ca, losses, d.get("overrides"),
                              balancing_charges=bc)
        charges = compute_for_period_of_account(period.start, period.end, bridge.taxable_profit, assoc, dist)
        if capital_result is not None:  # allowances came from the pool schedule, not a typed-in total
            bridge.flags = [f for f in bridge.flags if not f.startswith("CAPITAL_ALLOWANCES_INPUT")]
    except (BridgeError, TaxError, AmountError, ValueError) as e:
        return Response({"detail": f"Cannot compute: {e}"}, status=422)

    # CT600 preview: turnover = sales accounts (codes starting with 4)
    sales = [r for r in services.rows_of(tb) if str(r["code"]).startswith("4")]
    turnover = sum((r["credit"] - r["debit"] for r in sales), Decimal("0.00"))
    try:
        ct600 = build_ct600(period, bridge, charges, turnover)
    except Ct600Error as e:
        ct600 = {"blocked": str(e)}
    pools = {p["pool"]: Decimal(p["closing_tax_value"]) for p in capital_result.as_dict()["pools"]} if capital_result else {}
    SavedComputation.objects.update_or_create(period=period, defaults={
        "trial_balance_version": tb.version,
        "total_tax": sum((c.tax for c in charges), Decimal("0.00")),
        "closing_main": pools.get("main"), "closing_special": pools.get("special"),
        "losses_carried_forward": bridge.losses_carried_forward,
    })
    return Response({
        "trial_balance_version": tb.version,
        "ct600": ct600,
        "bridge": bridge.as_dict(),
        "capital_allowances_schedule": capital_result.as_dict() if capital_result else None,
        "computations": [c.as_dict() for c in charges],
        "total_tax": str(sum((c.tax for c in charges), Decimal("0.00"))),
    })


@api_view(["GET"])
def accounts_production(request, period_id):
    """FRS 105 profit and loss account and balance sheet from the current trial balance."""
    from .accounts import AccountsError, build_accounts, filing_blockers
    from .models import Account, AccountsNotes
    period = get_object_or_404(Period, pk=period_id)
    tb = services.current_tb(period)
    if tb is None:
        return Response({"detail": "No trial balance saved."}, status=422)
    _, issues = services.run_checks(period)
    if issues:
        return Response({"detail": "Fix the trial balance first.", "issues": _issues(issues)}, status=422)
    try:
        out = build_accounts(period, services.rows_of(tb), {a.code: a for a in Account.objects.all()})
    except AccountsError as e:
        return Response({"detail": f"Cannot produce accounts: {e}"}, status=422)
    out["trial_balance_version"] = tb.version
    notes = AccountsNotes.objects.filter(period=period).first()
    out["notes"] = _notes_dict(notes)
    out["blockers"] = filing_blockers(notes, period.company.directors)
    return Response(out)

@api_view(["GET"])
def review(request, period_id):
    """Smart review: rule checks that point at things an accountant would look at first."""
    from .models import Account
    from .review import review_trial_balance
    period = get_object_or_404(Period, pk=period_id)
    tb = services.current_tb(period)
    if tb is None:
        return Response({"detail": "No trial balance saved."}, status=422)
    findings = review_trial_balance(services.rows_of(tb), {a.code: a for a in Account.objects.all()})
    return Response({"trial_balance_version": tb.version, "findings": findings,
                     "warnings": sum(1 for f in findings if f["level"] == "warn")})


def _notes_dict(n):
    keys = ["average_employees", "no_advances_to_directors", "no_off_balance_sheet", "audit_exemption_claimed",
            "directors_acknowledge", "micro_regime_applied", "approved_on", "signing_director"]
    return {k: (None if n is None or getattr(n, k) in (None, "") else
                (str(getattr(n, k)) if k == "approved_on" else getattr(n, k))) for k in keys}


@api_view(["GET", "PUT"])
def accounts_notes(request, period_id):
    """Notes and directors' confirmations. Omitted or null fields stay 'not answered'."""
    import datetime
    from .models import AccountsNotes
    period = get_object_or_404(Period, pk=period_id)
    n = AccountsNotes.objects.filter(period=period).first()
    if request.method == "GET":
        return Response(_notes_dict(n))
    d = request.data
    vals = {}
    bools = ["no_advances_to_directors", "no_off_balance_sheet", "audit_exemption_claimed", "directors_acknowledge", "micro_regime_applied"]
    for k in bools:
        if k in d:
            if d[k] is not None and not isinstance(d[k], bool):
                return Response({"detail": f"{k} must be true, false or empty."}, status=400)
            vals[k] = d[k]
    if "average_employees" in d:
        v = d["average_employees"]
        if v in (None, ""):
            vals["average_employees"] = None
        elif isinstance(v, bool) or not isinstance(v, int) or v < 0:
            return Response({"detail": "average_employees must be a whole number, 0 or more."}, status=400)
        else:
            vals["average_employees"] = v
    if "approved_on" in d:
        v = d["approved_on"]
        if v in (None, ""):
            vals["approved_on"] = None
        else:
            try:
                dt = datetime.date.fromisoformat(str(v))
            except ValueError:
                return Response({"detail": "approved_on must be a date like 2025-06-30."}, status=400)
            if dt < period.end:
                return Response({"detail": "The approval date cannot be before the period end."}, status=400)
            vals["approved_on"] = dt
    if "signing_director" in d:
        v = (d["signing_director"] or "").strip()
        if v and v not in period.company.directors:
            return Response({"detail": "The signing director must be one of the directors on the company record."}, status=400)
        vals["signing_director"] = v
    n, _ = AccountsNotes.objects.update_or_create(period=period, defaults=vals)
    return Response(_notes_dict(n))


@api_view(["GET"])
def opening_values(request, period_id):
    """Opening pool values and losses for this period, from the saved computation of the period just before it."""
    from datetime import timedelta
    period = get_object_or_404(Period, pk=period_id)
    prev = Period.objects.filter(company=period.company, end=period.start - timedelta(days=1)).first()
    if prev is None:
        return Response({"found": False, "detail": "There is no period ending the day before this one starts."})
    saved = SavedComputation.objects.filter(period=prev).first()
    if saved is None:
        return Response({"found": False, "detail": f"The previous period ({prev.start} to {prev.end}) has no saved tax computation yet."})
    if saved.closing_main is None:
        return Response({"found": False, "detail": "The previous computation did not use the pool calculation, so there are no closing pool values."})
    return Response({"found": True, "previous_period": f"{prev.start} to {prev.end}",
                     "trial_balance_version": saved.trial_balance_version,
                     "opening_main": str(saved.closing_main), "opening_special": str(saved.closing_special),
                     "losses_brought_forward": str(saved.losses_carried_forward)})


@api_view(["GET"])
def period_detail(request, period_id):
    """Everything the trial balance screen needs in one call."""
    period = get_object_or_404(Period, pk=period_id)
    tb = services.current_tb(period)
    lines, issues, totals = [], [], {"total_debit": "0.00", "total_credit": "0.00", "difference": "0.00"}
    if tb is not None:
        lines = [{"code": r["code"], "name": r["name"], "debit": str(r["debit"]), "credit": str(r["credit"]),
                  "prior_year": None if r["prior_year"] is None else str(r["prior_year"])}
                 for r in services.rows_of(tb)]
        result, found = services.run_checks(period)
        issues = _issues(found)
        totals = {"total_debit": str(result.total_debit), "total_credit": str(result.total_credit),
                  "difference": str(result.difference)}
    decl = period.declarations.filter(voided_at__isnull=True).first()
    return Response({
        "period": PeriodSerializer(period).data,
        "company": CompanySerializer(period.company).data,
        "version": tb.version if tb else None,
        "lines": lines, "issues": issues, **totals,
        "declaration": None if decl is None else {"name": decl.name, "role": decl.role,
                                                  "declared_at": decl.declared_at.isoformat()},
    })


@api_view(["GET"])
def accounts(request):
    from .models import Account
    return Response(list(Account.objects.order_by("code").values(
        "code", "name", "group", "is_balance_sheet", "tax_flag")))