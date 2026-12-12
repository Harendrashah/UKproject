from decimal import Decimal
from decimal import Decimal as D

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from filing.access import visible

from .calc import CalcError, compute_income_tax, money
from .entries import TYPES, check_entries
from .models import IncomeEntry, TaxYear, Taxpayer
from .other_taxes import nic, payments_on_account, se_profit, student_loan
from .rules import RulesNotLoaded
from .serializers import TaxYearSerializer, TaxpayerSerializer
from .other_taxes import hicbc, nic, payments_on_account, se_profit, student_loan
from .other_taxes import cgt, hicbc, nic, payments_on_account, se_profit, student_loan
from .other_taxes import cgt, hicbc, nic, payments_on_account, property_profit, se_profit, student_loan

@api_view(["GET", "POST"])
def taxpayers(request):
    if request.method == "GET":
        return Response(TaxpayerSerializer(visible(Taxpayer.objects.order_by("name"), request), many=True).data)
    s = TaxpayerSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    s.save()
    return Response(s.data, status=status.HTTP_201_CREATED)


@api_view(["GET", "POST"])
def tax_years(request, taxpayer_id):
    tp = get_object_or_404(Taxpayer, pk=taxpayer_id)
    if request.method == "GET":
        return Response({"taxpayer": TaxpayerSerializer(tp).data,
                         "tax_years": TaxYearSerializer(tp.tax_years.all(), many=True).data})
    s = TaxYearSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    if tp.tax_years.filter(start_year=s.validated_data["start_year"]).exists():
        return Response({"start_year": ["This taxpayer already has a record for that tax year."]}, status=400)
    s.save(taxpayer=tp)
    return Response(s.data, status=status.HTTP_201_CREATED)


def _stored(v):
    """Amount to store for a draft. Bad or absurd values are stored as 0 and reported by the checks."""
    from filing.checks import AmountError, parse_amount
    try:
        d = parse_amount(v)
    except AmountError:
        return Decimal("0.00")
    return d if abs(d) < Decimal("1e12") else Decimal("0.00")


def _entry_rows(ty):
    return [{"type": e.type, "description": e.description, "amount": str(e.amount), "tax_deducted": str(e.tax_deducted)}
            for e in ty.entries.all()]


@api_view(["GET", "PATCH"])
@parser_classes([JSONParser])
def tax_year_detail(request, tax_year_id):
    ty = get_object_or_404(TaxYear, pk=tax_year_id)
    if request.method == "PATCH":
        allowed = {k: v for k, v in request.data.items() if k in
("student_loan_plan", "postgraduate_loan", "use_trading_allowance", "payments_on_account_made",
                    "blind_person", "marriage_allowance", "use_property_allowance", "cgt_all_after_30_oct")}
        s = TaxYearSerializer(ty, data=allowed, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        ty.refresh_from_db()
    rows = _entry_rows(ty)
    issues, _ = check_entries(rows)
    return Response({
        "tax_year": TaxYearSerializer(ty).data, "taxpayer": TaxpayerSerializer(ty.taxpayer).data,
        "entries": rows, "issues": [i.as_dict() for i in issues],
        "types": [{"value": k, "label": v[0], "tax_deductible": v[2]} for k, v in TYPES.items()],
    })


@api_view(["PUT"])
@parser_classes([JSONParser])
def save_data(request, tax_year_id):
    """DI.1 / DI.16: save what is filled in on screen as a draft; checks run on the saved data."""
    ty = get_object_or_404(TaxYear, pk=tax_year_id)
    rows = request.data.get("entries")
    if not isinstance(rows, list):
        return Response({"detail": "'entries' must be a list."}, status=400)
    issues, _ = check_entries(rows)
    with transaction.atomic():
        ty.entries.all().delete()
        for i, r in enumerate(rows):
            IncomeEntry.objects.create(
                tax_year=ty, type=str(r.get("type") or ""), description=str(r.get("description") or "")[:200],
                amount=_stored(r.get("amount")), tax_deducted=_stored(r.get("tax_deducted")), position=i)
        ty.status = TaxYear.Status.NEEDS_ATTENTION if issues else TaxYear.Status.DRAFT
        ty.save(update_fields=["status"])
    return Response({"saved": True, "issues": [i.as_dict() for i in issues]})


@api_view(["POST"])
def calculate(request, tax_year_id):
    ty = get_object_or_404(TaxYear, pk=tax_year_id)
    if ty.mtd_in_scope:   # SA100 is blocked where HMRC requires the Making Tax Digital final declaration
        return Response({"detail": f"This taxpayer is in Making Tax Digital for Income Tax for {ty.label}. "
                                   "An SA100 cannot be filed for that year; the final declaration route applies."}, status=422)
    rows = _entry_rows(ty)
    issues, totals = check_entries(rows)
    if issues:
        return Response({"detail": "Fix the entries first.", "issues": [i.as_dict() for i in issues]}, status=422)
    try:
        se = None
        ns = totals["non_savings"]
        if totals["se_turnover"] or totals["se_expenses"] or ty.use_trading_allowance:
            if ty.start_year == 2023:
                raise CalcError("Self-employment for 2023-24 is blocked: it is the basis period reform transition year "
                                "(profits may be adjusted for overlap). Not supported yet.")
            profit, se = se_profit(ty.start_year, totals["se_turnover"], totals["se_expenses"], ty.use_trading_allowance)
            ns = ns + profit
        prop = None
        if totals["prop_income"] or totals["prop_expenses"] or ty.use_property_allowance:
            pprofit, prop = property_profit(ty.start_year, totals["prop_income"], totals["prop_expenses"], ty.use_property_allowance)
            ns = ns + pprofit
        # Gift Aid and relief-at-source pension payments are made net of 20% basic rate tax; gross = net / 0.8
        gross_relief = money((totals["gift_aid_net"] + totals["pension_net"]) / D("0.8"))
        res = compute_income_tax(ty.start_year, ty.region, ns, totals["savings"], totals["dividends"], totals["tax_paid"], gross_relief,
                                 ty.blind_person, ty.marriage_allowance)
        out = res.as_dict()
        total_income = ns + totals["savings"] + totals["dividends"]
        n = nic(ty.start_year, se["profit"] if se else D("0"))
        sl = student_loan(ty.start_year, total_income, ty.student_loan_plan, ty.postgraduate_loan, totals["student_loan_paye"])
        ani = max(D("0"), total_income - gross_relief)
        hc = hicbc(ty.start_year, ani, totals["child_benefit"])
        from .rules import rules_for
        cg = cgt(ty.start_year, res.taxable["total"], rules_for(ty.start_year).basic_limit + gross_relief,
                 totals["cgt_gains"], totals["cgt_losses"], ty.cgt_all_after_30_oct,
                 totals["cgt_gains_res"], totals["cgt_gains_early"], totals["cgt_losses_bf"], totals["cgt_gains_badr"], totals["cgt_badr_earlier"])
        poa = payments_on_account(ty.start_year, res.total_tax, n["class4"], totals["tax_paid"])
    except (CalcError, RulesNotLoaded) as e:
        return Response({"detail": str(e)}, status=422)
    it_balance = res.total_tax - res.tax_paid
    sl_due = sl["total"] - sl["already_deducted"]
    already_poa = ty.payments_on_account_made + _payments_total(ty)
    total_due = it_balance + n["class4"] + n["class2"] + sl_due + hc["charge"] + cg["tax"]
    out["property"] = ({k: str(v) if isinstance(v, D) else v for k, v in prop.items()} if prop else None)
    out["gross_relief"] = str(gross_relief)
    out["self_employment"] = ({k: str(v) if isinstance(v, D) else v for k, v in se.items()} if se else None)
    out["nic"] = {"class4": str(n["class4"]), "class2": str(n["class2"]), "notes": n["notes"]}
    out["student_loan"] = {"total": str(sl["total"]), "already_deducted": str(sl["already_deducted"]),
                           "balance": str(money(sl_due)), "notes": sl["notes"],
                           "lines": [{k: str(v) for k, v in l.items()} for l in sl["lines"]]}
    out["hicbc"] = {"charge": str(hc["charge"]), "percentage": hc["percentage"], "child_benefit": str(hc["child_benefit"]),
                    "adjusted_net_income": str(money(hc["adjusted_net_income"])), "threshold": str(hc["threshold"]), "notes": hc["notes"]}
    out["cgt"] = {k: (str(v) if isinstance(v, D) else v) for k, v in cg.items()}
    # Losses carried forward are only reported here. They are never used in this year's tax unless they are entered as brought forward.
    prev = TaxYear.objects.filter(taxpayer=ty.taxpayer, start_year=ty.start_year - 1).first()
    suggested = prev.cgt_loss_carried_forward if prev else D("0.00")
    entered_bf = totals["cgt_losses_bf"]
    out["cgt"]["suggested_losses_bf"] = str(suggested)
    if suggested and entered_bf != suggested:
        if entered_bf == 0:
            out["cgt"]["notes"].append(f"The {prev.label} calculation carries forward £{suggested:,.2f} of capital losses, but none are entered as brought forward "
                                       "for this year. If they are still available, add them as \"Capital losses brought forward\". They are not used until you do.")
        else:
            out["cgt"]["notes"].append(f"The {prev.label} calculation carries forward £{suggested:,.2f} of capital losses, but £{entered_bf:,.2f} is entered as "
                                       "brought forward for this year. Check which figure is right.")
    carried = money(cg["loss_carried_forward"])
    if ty.cgt_loss_carried_forward != carried:
        ty.cgt_loss_carried_forward = carried
        ty.save(update_fields=["cgt_loss_carried_forward"])
    out["total_liability"] = str(money(total_due))
    out["payments_on_account_made"] = str(already_poa)
    out["payments"] = _payment_rows(ty)
    out["balancing_payment"] = str(money(total_due - already_poa))
    out["next_year_poa"] = {k: (str(v) if isinstance(v, D) else v) for k, v in poa.items()}
    return Response(out)


def _payment_rows(ty):
    return [{"id": p.id, "paid_on": p.paid_on.isoformat(), "amount": str(p.amount), "note": p.note} for p in ty.payments.all()]


def _payments_total(ty):
    return sum((p.amount for p in ty.payments.all()), Decimal("0.00"))


@api_view(["GET", "POST"])
@parser_classes([JSONParser])
def payments_list(request, tax_year_id):
    """Payments of tax already made for this tax year: a date and an amount each."""
    import datetime
    from filing.checks import AmountError, parse_amount
    from .models import TaxPayment
    ty = get_object_or_404(TaxYear, pk=tax_year_id)
    if request.method == "POST":
        d = request.data
        try:
            paid_on = datetime.date.fromisoformat(str(d.get("paid_on", "")))
        except ValueError:
            return Response({"detail": "Enter the date the payment was made, for example 2026-01-31."}, status=400)
        if not (datetime.date(2015, 1, 1) <= paid_on <= datetime.date(2035, 12, 31)):
            return Response({"detail": "That date looks wrong. Check the year."}, status=400)
        try:
            amount = parse_amount(d.get("amount"))
        except AmountError as e:
            return Response({"detail": f"Amount: {e}"}, status=400)
        if amount <= 0 or amount >= Decimal("1e12"):
            return Response({"detail": "The amount paid must be more than 0."}, status=400)
        note = str(d.get("note") or "").strip()
        if len(note) > 200:
            return Response({"detail": "The note can be at most 200 characters."}, status=400)
        TaxPayment.objects.create(tax_year=ty, paid_on=paid_on, amount=amount, note=note)
    return Response({"payments": _payment_rows(ty), "total": str(_payments_total(ty)),
                     "undated_total": str(ty.payments_on_account_made)})


@api_view(["DELETE"])
def payment_delete(request, tax_year_id, payment_id):
    from .models import TaxPayment
    p = get_object_or_404(TaxPayment, pk=payment_id, tax_year_id=tax_year_id)
    p.delete()
    ty = get_object_or_404(TaxYear, pk=tax_year_id)
    return Response({"payments": _payment_rows(ty), "total": str(_payments_total(ty)),
                     "undated_total": str(ty.payments_on_account_made)})
