"""Income tax calculation: non-savings, savings and dividends, in that order (TX.1-TX.3).

Pure Decimal logic. Scope: PA with high-income taper, England/NI/Wales and Scottish bands,
starting rate for savings, personal savings allowance, dividend allowance, tax already paid,
Gift Aid / relief-at-source pension band extension (not Scotland yet),
Marriage Allowance (giver / receiver) and Blind Person's Allowance (own allowance only, no transfer to spouse).
NOT yet: losses, CGT, HICBC, Married Couple's Allowance.
"""
from dataclasses import dataclass, field
from decimal import Decimal as D, ROUND_CEILING, ROUND_HALF_UP

from .rules import allowances_for, blind_allowance_for, rules_for

PENCE = D("0.01")
REGIONS = ("england_ni", "wales", "scotland")


class CalcError(ValueError):
    pass


def money(x):
    return x.quantize(PENCE, rounding=ROUND_HALF_UP)


def _pct(rate):
    return f"{(rate * 100).normalize():f}%"


def charge(start, amount, bands, klass, charges):
    """Tax `amount` sitting at position `start` of taxable income. bands: [(name, upper|None, rate)]."""
    pos, left, lower = start, amount, D("0")
    for name, upper, rate in bands:
        if left <= 0:
            break
        room = left if upper is None else max(D("0"), upper - max(pos, lower))
        take = min(left, room)
        if take > 0:
            charges.append({"class": klass, "band": name, "amount": take, "rate": rate, "tax": take * rate})
            pos += take
            left -= take
        lower = upper if upper is not None else lower
    return charges


@dataclass
class Result:
    tax_year: str
    region: str
    income: dict
    personal_allowance: dict
    taxable: dict
    charges: list
    total_tax: D
    tax_paid: D
    notes: list = field(default_factory=list)
    extras: dict = field(default_factory=dict)

    @property
    def balance(self):
        return money(self.total_tax - self.tax_paid)   # positive = due, negative = overpaid

    def as_dict(self):
        s = lambda v: str(money(v))
        return {
            "tax_year": self.tax_year, "region": self.region,
            "income": {k: s(v) for k, v in self.income.items()},
            "personal_allowance": {k: s(v) for k, v in self.personal_allowance.items()},
            "taxable": {k: s(v) for k, v in self.taxable.items()},
            "charges": [{"class": c["class"], "band": c["band"], "amount": s(c["amount"]),
                         "rate": _pct(c["rate"]), "tax": s(c["tax"])} for c in self.charges],
            "total_tax": s(self.total_tax), "tax_paid": s(self.tax_paid), "balance": s(self.balance),
            "balance_type": "due" if self.balance > 0 else "overpaid" if self.balance < 0 else "nil",
            "notes": self.notes,
            "allowances": {k: s(v) for k, v in self.extras.items()},
        }


def compute_income_tax(start_year, region, non_savings, savings, dividends, tax_paid=D("0"), gross_relief=D("0"),
                       blind=False, marriage="none"):
    for name, v in (("non_savings", non_savings), ("savings", savings), ("dividends", dividends), ("tax_paid", tax_paid)):
        if not isinstance(v, D) or v < 0:
            raise CalcError(f"{name} must be a Decimal amount, 0 or more.")
    if region not in REGIONS:
        raise CalcError(f"region must be one of {REGIONS}.")
    if not isinstance(gross_relief, D) or gross_relief < 0:
        raise CalcError("gross_relief must be a Decimal amount, 0 or more.")
    if gross_relief and region == "scotland":
        raise CalcError("Gift Aid and pension band extension for Scottish taxpayers is not supported yet, so this case is blocked.")
    if marriage not in ("none", "giver", "receiver"):
        raise CalcError("marriage must be none, giver or receiver.")
    if marriage == "receiver" and region == "scotland":
        raise CalcError("Marriage Allowance for a Scottish receiver (starter, basic or intermediate rate test) is not supported yet, so this case is blocked.")
    r = rules_for(start_year)
    total = non_savings + savings + dividends
    notes = list(r.review_notes)

    # Personal allowance, reduced £1 for every £2 of income over the taper start; rounded up to whole pounds.
    pa = r.personal_allowance
    reduction = D("0")
    ani = max(D("0"), total - gross_relief)   # adjusted net income: gross Gift Aid and pension payments come off
    if ani > r.taper_start:
        reduction = (ani - r.taper_start) / 2
        pa = max(D("0"), (r.personal_allowance - reduction)).to_integral_value(rounding=ROUND_CEILING)
        reduction = r.personal_allowance - pa
        notes.append("REVIEW: personal allowance taper rounding (rounded up to whole pounds) to be checked against HMRC's calculation specification.")

    extras = {"blind_persons_allowance": D("0"), "marriage_allowance_transferred_out": D("0"),
              "marriage_allowance_tax_reduction": D("0")}
    if marriage == "giver":
        if total > r.personal_allowance:
            raise CalcError("Marriage Allowance cannot be given: total income is above the personal allowance.")
        mt = allowances_for(start_year)["marriage_transfer"]
        pa = max(D("0"), pa - mt)
        extras["marriage_allowance_transferred_out"] = mt
        notes.append(f"Marriage Allowance: £{mt:,.0f} of the personal allowance is transferred to the partner.")
    if blind:
        bpa = blind_allowance_for(start_year)
        pa = pa + bpa     # added after the taper: it is not reduced by high income
        extras["blind_persons_allowance"] = bpa

    # Allowance is used against non-savings first, then savings, then dividends.
    ns_t = max(D("0"), non_savings - pa)
    left = max(D("0"), pa - non_savings)
    sv_t = max(D("0"), savings - left)
    left = max(D("0"), left - savings)
    dv_t = max(D("0"), dividends - left)
    taxable_total = ns_t + sv_t + dv_t

    charges = []
    # Gift Aid / pension relief at source: the basic rate band and the additional rate threshold move up by the gross payment.
    basic_limit = r.basic_limit + gross_relief
    additional_start = r.additional_start + gross_relief
    if gross_relief:
        notes.append(f"Gross Gift Aid and pension payments of £{gross_relief:,.2f} extend the basic rate band and the additional rate threshold, "
                     "and reduce adjusted net income for the personal allowance taper. "
                     "REVIEW: personal savings allowance tier uses the extended bands.")
    ruk = [("basic", basic_limit, r.ruk_rates[0]), ("higher", additional_start, r.ruk_rates[1]),
           ("additional", None, r.ruk_rates[2])]
    ns_bands = ruk if region != "scotland" else [list(b) for b in r.scottish_bands]
    ns_bands = [tuple(b) for b in ns_bands]
    if region == "scotland":
        notes.append("Scottish bands apply to non-savings income. Savings and dividends use the UK bands and rates.")
    charge(D("0"), ns_t, ns_bands, "non_savings", charges)

    # Savings: starting rate band, then personal savings allowance, then band rates.
    pos = ns_t
    srb = max(D("0"), r.starting_rate_band - ns_t)
    in_srb = min(sv_t, srb)
    if in_srb:
        charges.append({"class": "savings", "band": "starting_rate", "amount": in_srb, "rate": D("0"), "tax": D("0")})
    rest = sv_t - in_srb
    tier = 2 if taxable_total > additional_start else 1 if taxable_total > basic_limit else 0
    in_psa = min(rest, r.psa[tier])
    if in_psa:
        charges.append({"class": "savings", "band": "personal_savings_allowance", "amount": in_psa, "rate": D("0"), "tax": D("0")})
    taxed_sv = rest - in_psa
    charge(pos + in_srb + in_psa, taxed_sv, ruk, "savings", charges)
    if region == "scotland" and sv_t:
        notes.append("REVIEW: personal savings allowance tier for Scottish taxpayers uses UK thresholds; confirm against HMRC rules.")

    # Dividends: dividend allowance at 0%, then dividend rates by band.
    pos = ns_t + sv_t
    in_da = min(dv_t, r.dividend_allowance)
    if in_da:
        charges.append({"class": "dividends", "band": "dividend_allowance", "amount": in_da, "rate": D("0"), "tax": D("0")})
    div_bands = [("ordinary", basic_limit, r.dividend_rates[0]), ("upper", additional_start, r.dividend_rates[1]),
                 ("additional", None, r.dividend_rates[2])]
    charge(pos + in_da, dv_t - in_da, div_bands, "dividends", charges)

    total_tax = sum((c["tax"] for c in charges), D("0"))
    if marriage == "receiver":
        if taxable_total > basic_limit:
            raise CalcError("Marriage Allowance cannot be received: taxable income is above the basic rate limit (higher rate taxpayer).")
        al = allowances_for(start_year)
        red = min(total_tax, al["marriage_transfer"] * al["marriage_reduction_rate"])
        total_tax -= red
        extras["marriage_allowance_tax_reduction"] = red
        notes.append(f"Marriage Allowance: tax reduction of {al['marriage_reduction_rate']:.0%} of £{al['marriage_transfer']:,.0f} (up to £{al['marriage_transfer'] * al['marriage_reduction_rate']:,.0f}), limited to the tax due. "
                     "REVIEW: eligibility (born on or after 6 April 1935, partner's claim) is not checked.")
    notes.append("REVIEW: rounding of taxable income and tax by band to be aligned with HMRC's test case generator (TX.12).")
    return Result(
        tax_year=r.label, region=region,
        income={"non_savings": non_savings, "savings": savings, "dividends": dividends, "total": total},
        personal_allowance={"standard": r.personal_allowance, "reduction": reduction, "allowed": pa},
        taxable={"non_savings": ns_t, "savings": sv_t, "dividends": dv_t, "total": taxable_total},
        charges=charges, total_tax=total_tax, tax_paid=tax_paid, notes=notes, extras=extras)