from rest_framework import status
import re
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response
from django.db.models import F
from django.shortcuts import get_object_or_404

from . import services
from .models import Company, Period, SavedComputation
from .serializers import CompanySerializer, PeriodSerializer
from users.permissions import IsAdminRole
from .access import visible
from .upload import UploadError, parse_csv


def _issues(issues):
    return [i.as_dict() for i in issues]


@api_view(["GET", "POST"])
def create_company(request):
    if request.method == "GET":
        return Response(CompanySerializer(visible(Company.objects.order_by("name"), request), many=True).data)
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
        from .tax import split_into_ct_periods
        if len(split_into_ct_periods(period.start, period.end)) > 1 and (ca or bc or losses or dist):
            raise TaxError("this period is longer than 12 months, so it is taxed as two accounting periods. Capital allowances, balancing charges, "
                           "losses brought forward and exempt distributions have to be worked out for each of the two periods on their own, and that is "
                           "not built, so this case is blocked. Leave those boxes at 0, or split the accounts into two periods.")
        accounts = {a.code: a for a in Account.objects.all()}
        bridge = build_bridge(services.rows_of(tb), accounts, ca, losses, d.get("overrides"),
                              balancing_charges=bc)
        charges = compute_for_period_of_account(period.start, period.end, bridge.taxable_profit, assoc, dist)
        if capital_result is not None:  # allowances came from the pool schedule, not a typed-in total
            bridge.flags = [f for f in bridge.flags if not f.startswith("CAPITAL_ALLOWANCES_INPUT")]
    except (BridgeError, TaxError, AmountError, ValueError) as e:
        return Response({"detail": f"Cannot compute: {e}"}, status=422)

    # CT600 preview: turnover = accounts under the Turnover heading
    sales = [r for r in services.rows_of(tb)
             if getattr(accounts.get(str(r["code"])), "heading_frs105", None) == "turnover"]
    turnover = sum((r["credit"] - r["debit"] for r in sales), Decimal("0.00"))
    try:
        from .models import PeriodDetails
        det = PeriodDetails.objects.filter(period=period).first()
        stored = (det.ct600_entries if det else {}) or {}
        ct600_returns = [build_ct600(period, bridge, charges, turnover, ct600_entries_for(stored, i), i) for i in range(len(charges))]
        ct600 = ct600_returns[0]
    except Ct600Error as e:
        ct600 = {"blocked": str(e)}
        ct600_returns = []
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
        "ct600_returns": ct600_returns,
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
    out["blockers"] = filing_blockers(notes, effective_directors(period))
    return Response(out)


@api_view(["GET"])
def period_ixbrl(request, period_id):
    """iXBRL document for the accounts. ?type=full|filleted. Returns {html, blockers}; the page offers it as a download."""
    from .accounts import AccountsError, build_accounts, filing_blockers
    from .ixbrl import IxbrlError, build_ixbrl
    from .models import Account, AccountsNotes, PeriodDetails
    period = get_object_or_404(Period, pk=period_id)
    kind = request.query_params.get("type", "full")
    if kind not in ("full", "filleted"):
        return Response({"detail": "type must be full or filleted."}, status=400)
    tb = services.current_tb(period)
    if tb is None:
        return Response({"detail": "No trial balance saved."}, status=422)
    _, issues = services.run_checks(period)
    if issues:
        return Response({"detail": "Fix the trial balance first.", "issues": _issues(issues)}, status=422)
    try:
        acc = build_accounts(period, services.rows_of(tb), {a.code: a for a in Account.objects.all()})
    except AccountsError as e:
        return Response({"detail": f"Cannot produce accounts: {e}"}, status=422)
    notes = AccountsNotes.objects.filter(period=period).first()
    details = PeriodDetails.objects.filter(period=period).first()
    prior = period.prior_period
    try:
        html = build_ixbrl(acc, period.company.name, period.company.number, period.start, period.end,
                           (prior.start, prior.end) if prior else None, accounts_type=kind,
                           accountants_report=bool(details and (details.contents or {}).get("accountants_report")),
                           signing_director=(notes.signing_director if notes else "") or "",
                           approved_on=notes.approved_on if notes else None,
                           average_employees=notes.average_employees if notes else None)
    except IxbrlError as e:
        return Response({"detail": str(e)}, status=422)
    return Response({"html": html, "blockers": filing_blockers(notes, effective_directors(period)),
                     "filename": f"{period.company.number}_accounts_{period.end}_{kind}.xhtml"})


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


NOTE_TEXT_LIMIT = 3000
NOTE_ENTRY_SHAPE = {
    "statutory": {"limited_by_guarantee": "bool", "registered_office": "text", "place_of_business": "text"},
    "directors_advances": {"advances": "text", "guarantees": "text"},
    "commitments": {"capital": "text", "other": "text", "contingent": "text"},
    "employees_comparative": "int",
}


def _notes_payload(period, n):
    """The Notes tab: the answers, the saved note screens, and the list of notes with their status.
    A previous period's average employees is offered as a comparative but never copied in without a save (block, never guess)."""
    from .models import AccountsNotes
    out = _notes_dict(n)
    entries = dict((n.entries if n else {}) or {})
    prior = period.prior_period
    pn = AccountsNotes.objects.filter(period=prior).first() if prior else None
    prior_emp = pn.average_employees if pn else None
    out["entries"] = entries
    out["employees_comparative_suggested"] = prior_emp
    out["company_defaults"] = {"company_number": period.company.number, "registered_office": period.company.registered_address}

    def has_text(key):
        return any(bool(v) for v in (entries.get(key) or {}).values())
    emp_done = out["average_employees"] is not None
    items = [
        ("statutory", "Statutory information", "Required disclosure of legal form of entity etc.", True),
        ("directors_advances", "Directors' advances, credits and guarantees",
         "Entered" if has_text("directors_advances") else "Nothing entered", has_text("directors_advances")),
        ("commitments", "Guarantees and other financial commitments",
         "Entered" if has_text("commitments") else "Nothing entered", has_text("commitments")),
        ("employees", "Average number of employees",
         "Entered" if emp_done else ("Note copied from previous period. Please review." if prior_emp is not None else "Nothing entered"),
         emp_done or prior_emp is not None),
    ]
    number, notes = 0, []
    for key, title, status, counts in items:
        if counts:
            number += 1
        notes.append({"key": key, "title": title, "content": status, "number": number if counts else None})
    out["note_list"] = notes
    return out


@api_view(["GET", "PUT"])
def accounts_notes(request, period_id):
    """Notes and directors' confirmations. Omitted or null fields stay 'not answered'."""
    import datetime
    from .models import AccountsNotes
    period = get_object_or_404(Period, pk=period_id)
    n = AccountsNotes.objects.filter(period=period).first()
    if request.method == "GET":
        return Response(_notes_payload(period, n))
    d = request.data
    vals = {}
    if "entries" in d:
        e = d["entries"]
        if not isinstance(e, dict) or any(k not in NOTE_ENTRY_SHAPE for k in e):
            return Response({"detail": "entries may only hold: " + ", ".join(NOTE_ENTRY_SHAPE) + "."}, status=400)
        cur = dict((n.entries if n else {}) or {})
        for k, v in e.items():
            if v is None:                      # Delete on the note screen: clears that note
                cur.pop(k, None)
                continue
            shape = NOTE_ENTRY_SHAPE[k]
            if shape == "int":
                if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                    return Response({"detail": f"{k} must be a whole number, 0 or more."}, status=400)
                cur[k] = v
                continue
            if not isinstance(v, dict) or any(f not in shape for f in v):
                return Response({"detail": f"{k} may only hold: " + ", ".join(shape) + "."}, status=400)
            clean = {}
            for f, kind in shape.items():
                x = v.get(f)
                if kind == "bool":
                    if x is not None and not isinstance(x, bool):
                        return Response({"detail": f"{k}.{f} must be true or false."}, status=400)
                    clean[f] = bool(x)
                else:
                    if x is not None and not isinstance(x, str):
                        return Response({"detail": f"{k}.{f} must be text."}, status=400)
                    x = (x or "").strip()
                    if len(x) > NOTE_TEXT_LIMIT:
                        return Response({"detail": f"{k}.{f} must be at most {NOTE_TEXT_LIMIT} characters."}, status=400)
                    clean[f] = x
            cur[k] = clean
        vals["entries"] = cur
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
        if v and v not in effective_directors(period):
            return Response({"detail": "The signing director must be one of the directors for this period (Details tab)."}, status=400)
        vals["signing_director"] = v
    n, _ = AccountsNotes.objects.update_or_create(period=period, defaults=vals)
    return Response(_notes_payload(period, n))


TRADING_STATUSES = ("", "trading", "never_traded", "dormant")
INCORPORATED_IN = ("", "england_and_wales", "wales", "scotland", "northern_ireland")
GENDERS = ("", "male", "female")
MANUAL_STATUSES = ("", "in_progress", "awaiting_approval", "approved")
WORDING_KEYS = ("cover_sheet", "directors_report", "accountants_report")
WORDING_LIMIT = 5000


def effective_directors(period):
    """Director names for this period: the Details tab list when saved, else the company record."""
    from .models import PeriodDetails
    d = PeriodDetails.objects.filter(period=period).first()
    if d is not None and d.directors:
        return [r["name"] for r in d.directors]
    return list(period.company.directors)


CONTENT_OPTIONS = ["cover_sheet", "table_of_contents", "company_information", "directors_report",
                   "accountants_report", "detailed_income_statement", "draft_watermark", "show_comparatives"]
# Ticked until switched off. The accountants' report and the draft watermark start unticked.
CONTENT_DEFAULTS = {"show_comparatives": True, "cover_sheet": True, "table_of_contents": True, "company_information": True,
                    "directors_report": True, "detailed_income_statement": True}
FILING_RECORD_KEYS = ("companies_house_accepted_at", "hmrc_attached_at", "hmrc_return_accepted_at", "hmrc_irmark", "hmrc_receipt")
def _apply_ct600_entries(cur, ent, prefix, name):
    """Check boxes typed by hand and put them into cur. Returns an error Response, or None when all is well."""
    if not isinstance(ent, dict):
        return Response({"detail": f"{name} must be an object of box number and value."}, status=400)
    for k, v in ent.items():
        try:
            box = int(k)
        except (TypeError, ValueError):
            return Response({"detail": f"{k} is not a box number."}, status=400)
        if not 1 <= box <= 999:
            return Response({"detail": f"Box {box} does not exist on the CT600."}, status=400)
        if box in CT600_CALCULATED_BOXES:
            return Response({"detail": f"Box {box} is calculated by the system and cannot be typed by hand."}, status=400)
        if v is None:
            v = ""
        if not isinstance(v, str):
            return Response({"detail": f"Box {box}: the value must be text."}, status=400)
        v = v.strip()
        if len(v) > 200:
            return Response({"detail": f"Box {box}: at most 200 characters."}, status=400)
        if re.fullmatch(r"-?\d+(\.\d+)?", v) and "." in v and len(v.split(".")[1]) > 2:
            return Response({"detail": f"Box {box}: an amount can have at most 2 decimal places."}, status=400)
        if v:
            cur[prefix + str(box)] = v
        else:
            cur.pop(prefix + str(box), None)
    return None


def ct600_entries_for(entries, index):
    """Boxes typed by hand for one CT600. The first return is stored as 'box', the second as '2:box'."""
    entries = entries or {}
    if index == 0:
        return {k: v for k, v in entries.items() if ":" not in k}
    pre = f"{index + 1}:"
    return {k[len(pre):]: v for k, v in entries.items() if k.startswith(pre)}


CT600_CALCULATED_BOXES = ({1, 2, 3, 30, 35, 80, 145, 155, 160, 165, 235, 300, 315, 326, 329, 430, 435, 440, 470, 475, 500, 510, 525, 526, 528} | set(range(330, 426)))
FILING_RECORD_TEXT_KEYS = {"hmrc_irmark": 60, "hmrc_receipt": 4000}   # typed text with a maximum length, not a date and time


def micro_thresholds(period_start):
    """Micro-entity limits by the first day of the financial year (SI 2024/1303: new limits only for years beginning on or after 6 April 2025)."""
    import datetime
    if period_start >= datetime.date(2025, 4, 6):
        return {"turnover": 1000000, "balance_sheet": 500000, "employees": 10, "basis": "financial years beginning on or after 6 April 2025"}
    return {"turnover": 632000, "balance_sheet": 316000, "employees": 10, "basis": "financial years beginning before 6 April 2025"}


@api_view(["GET", "PUT"])
def period_details(request, period_id):
    """Details tab: comparative period (read only), accountant, trading status, directors with dates."""
    import datetime
    from .models import PeriodDetails
    period = get_object_or_404(Period, pk=period_id)
    det = PeriodDetails.objects.filter(period=period).first()

    def out(d):
        saved = d.directors if d is not None and d.directors else None
        directors = ([{"gender": "", **r} for r in saved] if saved is not None
                     else [{"name": n, "appointed": "", "resigned": "", "gender": ""} for n in period.company.directors])
        prior = period.prior_period
        options = Period.objects.filter(company=period.company, end__lt=period.start).order_by("-end")
        return {
            "comparative": None if prior is None else {"start": str(prior.start), "end": str(prior.end)},
            "prior_period_id": prior.id if prior else None,
            "prior_options": [{"id": o.id, "start": str(o.start), "end": str(o.end)} for o in options],
            "manual_status": d.manual_status if d else "",
            "wording": {k: ((d.wording if d else {}) or {}).get(k, "") for k in WORDING_KEYS},
            "accountant_name": d.accountant_name if d else "",
            "accountant_address": d.accountant_address if d else "",
            "trading_status": d.trading_status if d else "",
            "wound_up": bool(d.wound_up) if d else False,
            "incorporated_in": d.incorporated_in if d else "",
            "company_secretary": d.company_secretary if d else "",
            "standard": period.standard,
            "directors": directors,
            "directors_from_company_record": saved is None,
            "contents": {k: bool((d.contents if d else {}).get(k, CONTENT_DEFAULTS.get(k, False))) for k in CONTENT_OPTIONS},
            "filing_record": {k: ((d.filing_record if d else {}) or {}).get(k, "") for k in FILING_RECORD_KEYS},
            "ct600_entries": ct600_entries_for(d.ct600_entries if d else {}, 0),
            "ct600_entries_2": ct600_entries_for(d.ct600_entries if d else {}, 1),
            "micro_thresholds": micro_thresholds(period.start),
        }

    if request.method == "GET":
        return Response(out(det))
    d = request.data
    vals = {}
    for k, limit in (("accountant_name", 200), ("accountant_address", 500), ("company_secretary", 200)):
        if k in d:
            v = (d[k] or "").strip() if isinstance(d[k], str) or d[k] is None else None
            if v is None or len(v) > limit:
                return Response({"detail": f"{k} must be text of at most {limit} characters."}, status=400)
            vals[k] = v
    if "trading_status" in d:
        v = d["trading_status"] or ""
        if v not in TRADING_STATUSES:
            return Response({"detail": "trading_status must be trading, never_traded, dormant or empty."}, status=400)
        vals["trading_status"] = v
    if "wound_up" in d:
        if not isinstance(d["wound_up"], bool):
            return Response({"detail": "wound_up must be true or false."}, status=400)
        vals["wound_up"] = d["wound_up"]
    if "incorporated_in" in d:
        v = d["incorporated_in"] or ""
        if v not in INCORPORATED_IN:
            return Response({"detail": "incorporated_in must be one of: " + ", ".join(x for x in INCORPORATED_IN if x) + "."}, status=400)
        vals["incorporated_in"] = v
    if "manual_status" in d:
        v = d["manual_status"] or ""
        if v not in MANUAL_STATUSES:
            return Response({"detail": "manual_status must be in_progress, awaiting_approval, approved or empty."}, status=400)
        vals["manual_status"] = v
    if "wording" in d:
        w = d["wording"]
        if not isinstance(w, dict) or any(k not in WORDING_KEYS or not isinstance(v, str) for k, v in w.items()):
            return Response({"detail": "wording must be text for: " + ", ".join(WORDING_KEYS) + "."}, status=400)
        if any(len(v) > WORDING_LIMIT for v in w.values()):
            return Response({"detail": f"Each wording must be at most {WORDING_LIMIT} characters."}, status=400)
        cur = dict((det.wording if det else {}) or {})
        cur.update({k: v.strip() for k, v in w.items()})
        vals["wording"] = cur
    if "prior_period_id" in d:
        pid = d["prior_period_id"]
        if pid is None:
            period.prior_period = None
        else:
            prior = Period.objects.filter(pk=pid if isinstance(pid, int) and not isinstance(pid, bool) else -1).first()
            if prior is None or prior.company_id != period.company_id or prior.end >= period.start:
                return Response({"detail": "The comparative period must be an earlier period of the same company."}, status=400)
            period.prior_period = prior
            period.is_first_period = False
        period.save(update_fields=["prior_period", "is_first_period", "updated_at"])
    if "standard" in d:
        from .models import Standard
        if d["standard"] not in Standard.values:
            return Response({"detail": "standard must be one of: " + ", ".join(Standard.values) + "."}, status=400)
        if d["standard"] != period.standard:
            period.standard = d["standard"]
            period.save(update_fields=["standard", "updated_at"])
    if "contents" in d:
        c = d["contents"]
        if not isinstance(c, dict) or any(k not in CONTENT_OPTIONS or not isinstance(v, bool) for k, v in c.items()):
            return Response({"detail": "contents must be true/false values for: " + ", ".join(CONTENT_OPTIONS) + "."}, status=400)
        vals["contents"] = {k: bool(c.get(k, CONTENT_DEFAULTS.get(k, False))) for k in CONTENT_OPTIONS}
    if "filing_record" in d:
        fr = d["filing_record"]
        if not isinstance(fr, dict) or any(k not in FILING_RECORD_KEYS for k in fr):
            return Response({"detail": "filing_record may only hold: " + ", ".join(FILING_RECORD_KEYS) + "."}, status=400)
        cur = dict((det.filing_record if det else {}) or {})
        for k, v in fr.items():
            v = (v or "")
            if k in FILING_RECORD_TEXT_KEYS:
                v = str(v).strip()
                if len(v) > FILING_RECORD_TEXT_KEYS[k]:
                    return Response({"detail": f"{k} can be at most {FILING_RECORD_TEXT_KEYS[k]} characters."}, status=400)
            elif v:
                try:
                    datetime.datetime.fromisoformat(str(v))
                except ValueError:
                    return Response({"detail": f"{k} must be a date and time like 2026-08-04T13:00."}, status=400)
            cur[k] = str(v)
        cur["recorded_by"] = getattr(request.user, "username", "")
        vals["filing_record"] = cur
    if "ct600_entries" in d or "ct600_entries_2" in d:
        cur = dict((det.ct600_entries if det else {}) or {})
        for name, prefix in (("ct600_entries", ""), ("ct600_entries_2", "2:")):
            if name in d:
                bad = _apply_ct600_entries(cur, d[name], prefix, name)
                if bad is not None:
                    return bad
        vals["ct600_entries"] = cur
    if "directors" in d:
        if not isinstance(d["directors"], list):
            return Response({"detail": "directors must be a list."}, status=400)
        rows, seen = [], set()
        for i, r in enumerate(d["directors"], start=1):
            if not isinstance(r, dict):
                return Response({"detail": f"Director {i} is not valid."}, status=400)
            name = (r.get("name") or "").strip()
            if not name:
                return Response({"detail": f"Director {i} needs a name."}, status=400)
            if name in seen:
                return Response({"detail": f"{name} is listed twice."}, status=400)
            seen.add(name)
            dates = {}
            for k in ("appointed", "resigned"):
                v = r.get(k) or ""
                if v:
                    try:
                        dates[k] = datetime.date.fromisoformat(str(v))
                    except ValueError:
                        return Response({"detail": f"{name}: {k} must be a date like 2025-06-30."}, status=400)
            a, rs = dates.get("appointed"), dates.get("resigned")
            if a and a > period.end:
                return Response({"detail": f"{name}: appointed after the period ended, so not a director in this period."}, status=400)
            if rs and rs < period.start:
                return Response({"detail": f"{name}: resigned before the period started, so not a director in this period."}, status=400)
            if a and rs and rs < a:
                return Response({"detail": f"{name}: the resignation date is before the appointment date."}, status=400)
            g = r.get("gender") or ""
            if g not in GENDERS:
                return Response({"detail": f"{name}: gender must be male, female or empty."}, status=400)
            rows.append({"name": name, "appointed": str(a) if a else "", "resigned": str(rs) if rs else "", "gender": g})
        vals["directors"] = rows
    det, _ = PeriodDetails.objects.update_or_create(period=period, defaults=vals)
    return Response(out(det))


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


@api_view(["POST"])
@permission_classes([IsAdminRole])
def delete_period(request, period_id):
    """Delete accounts (Admin only). The Admin must type the period end date, and filed or declared periods are refused."""
    period = get_object_or_404(Period, pk=period_id)
    if request.data.get("confirm") != str(period.end):
        return Response({"detail": f"To confirm, type the period end date ({period.end})."}, status=400)
    if period.declarations.filter(voided_at__isnull=True).exists():
        return Response({"detail": "These accounts have a declaration on them, so they cannot be deleted."}, status=409)
    if Period.objects.filter(prior_period=period).exists():
        return Response({"detail": "A later period uses this one as its comparative. Change that period's comparative first."}, status=409)
    company_id = period.company_id
    period.delete()
    return Response({"deleted": True, "company_id": company_id})


@api_view(["GET"])
def accounts(request):
    from .models import Account
    return Response(list(Account.objects.order_by("position", "code").values(
        "code", "name", "group", "is_balance_sheet", "tax_flag", "section", "position",
        heading=F("heading_frs105"))))
