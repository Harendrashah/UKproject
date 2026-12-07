"""Corporation tax charge engine (CT.1/CT.2/CT.7).

Pure Python, Decimal only. Rates come from a rules table (dated rows), never from
constants in the logic, so a rate change is a new row, not a code change (OP-A.4).
Proposed-but-not-enacted measures must NOT be added to the table (T09).
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

D = Decimal
PENCE = D("0.01")


@dataclass(frozen=True)
class RateRule:
    fy_start: date            # financial year runs fy_start .. day before next 1 April
    main_rate: Decimal
    small_rate: Decimal | None = None   # None = single flat rate (pre-April 2023)
    lower_limit: Decimal | None = None  # 12-month limits, before associated companies
    upper_limit: Decimal | None = None
    mr_fraction: Decimal | None = None  # marginal relief fraction
    confirmed: bool = True    # False = an Admin has not yet checked this row; it blocks use

    @property
    def flat(self):
        return self.small_rate is None


# Enacted rules only. Source: gov.uk corporation tax rates and marginal relief (SRD S15).
DEFAULT_RULES = (
    RateRule(date(2022, 4, 1), main_rate=D("0.19")),
    RateRule(date(2023, 4, 1), main_rate=D("0.25"), small_rate=D("0.19"),
             lower_limit=D("50000"), upper_limit=D("250000"), mr_fraction=D("0.015")),
)


class TaxError(ValueError):
    """Unsupported or invalid input. The case is blocked, never guessed."""


def load_rules():
    """Corporation Tax rate rows saved on the Tax rates screen (one per financial year). DEFAULT_RULES above is only the seed data."""
    from personal.rule_schema import build
    from personal.models import RuleSet
    return tuple(build("corporation_tax", r.start_year, r) for r in RuleSet.objects.filter(kind="corporation_tax"))


def fy_start_of(d):
    return date(d.year, 4, 1) if d >= date(d.year, 4, 1) else date(d.year - 1, 4, 1)


def _next_fy(d):
    return date(d.year + 1, 4, 1)


def days_inclusive(start, end):
    return (end - start).days + 1


def money(x):
    return x.quantize(PENCE, rounding=ROUND_HALF_UP)


def add_months(d, months):
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    # clamp day for month ends
    for day in (d.day, 30, 29, 28):
        try:
            return date(year, month, day)
        except ValueError:
            continue


def split_into_ct_periods(start, end):
    """CT.2: a CT accounting period never exceeds 12 months. Returns list of (start, end)."""
    if end < start:
        raise TaxError("Period end is before start.")
    first_end = add_months(start, 12) - timedelta(days=1)
    if end <= first_end:
        return [(start, end)]
    second_start = first_end + timedelta(days=1)
    if end > add_months(second_start, 12) - timedelta(days=1):
        raise TaxError("Periods longer than 24 months are not supported.")
    return [(start, first_end), (second_start, end)]


@dataclass
class Part:
    start: date
    end: date
    days: int
    profits: Decimal
    augmented: Decimal
    lower: Decimal | None
    upper: Decimal | None
    method: str          # flat | small | main | marginal
    gross_tax: Decimal
    marginal_relief: Decimal
    tax: Decimal
    rate_label: str


@dataclass
class TaxCharge:
    start: date
    end: date
    taxable_profits: Decimal
    associated_companies: int
    parts: list
    tax: Decimal
    flags: list = field(default_factory=list)

    def as_dict(self):
        return {
            "start": self.start.isoformat(), "end": self.end.isoformat(),
            "taxable_profits": str(self.taxable_profits),
            "associated_companies": self.associated_companies,
            "tax": str(self.tax),
            "flags": self.flags,
            "parts": [{
                "start": p.start.isoformat(), "end": p.end.isoformat(), "days": p.days,
                "profits": str(money(p.profits)), "augmented_profits": str(money(p.augmented)),
                "lower_limit": None if p.lower is None else str(money(p.lower)),
                "upper_limit": None if p.upper is None else str(money(p.upper)),
                "method": p.method, "rate": p.rate_label,
                "gross_tax": str(p.gross_tax), "marginal_relief": str(p.marginal_relief),
                "tax": str(p.tax)} for p in self.parts],
        }


def _rule_for(fy, rules):
    """Latest enacted rule whose fy_start is on or before this financial year.

    A rate stays in force until a later enacted row replaces it. A proposed
    change is not a row, so it is never applied (T09).
    """
    applicable = [r for r in rules if r.fy_start <= fy]
    if not applicable:
        raise TaxError(f"No enacted rate rule covers the financial year starting {fy}.")
    rule = max(applicable, key=lambda r: r.fy_start)
    if not rule.confirmed:
        raise TaxError(f"The Corporation Tax rates for the financial year starting {rule.fy_start} are saved but not confirmed. "
                       "An Admin must check them against the source and confirm them on the Tax rates screen.")
    return rule


def compute_charge(start, end, taxable_profits, associated=0, exempt_distributions=D("0"),
                   rules=None):
    """Tax charge for ONE CT accounting period (<= 12 months).

    taxable_profits: taxable total profits (TTP) for the whole period.
    exempt_distributions: franked investment income from non-group companies (augmented profits).
    Splits by financial year, apportions profits/distributions by days, scales the
    marginal relief limits by days and by the associated-companies divisor.
    """
    if not isinstance(taxable_profits, Decimal) or not isinstance(exempt_distributions, Decimal):
        raise TaxError("Amounts must be Decimal.")
    if associated < 0:
        raise TaxError("Associated companies cannot be negative.")
    if rules is None:
        rules = load_rules()
    total_days = days_inclusive(start, end)
    if end < start:
        raise TaxError("Period end is before start.")
    if end > add_months(start, 12) - timedelta(days=1):
        raise TaxError("A CT accounting period cannot exceed 12 months; split it first (CT.2).")

    year_days = (add_months(start, 12) - start).days  # 365 or 366: a full 12 months scales by exactly 1
    divisor = D(1 + associated)
    flags = []
    parts = []
    cursor = start
    ttp = taxable_profits
    while cursor <= end:
        fy = fy_start_of(cursor)
        part_end = min(end, _next_fy(fy) - timedelta(days=1))
        days = days_inclusive(cursor, part_end)
        rule = _rule_for(fy, rules)
        share = D(days) / D(total_days)
        n = ttp * share
        dist = exempt_distributions * share
        a = n + dist

        lower = upper = None
        mr = D("0")
        if n <= 0:
            method, gross, label = "main" if not rule.flat else "flat", D("0"), "nil"
        elif rule.flat:
            method, gross, label = "flat", n * rule.main_rate, f"{rule.main_rate:.0%}"
        else:
            scale = D(days) / D(year_days)
            lower = rule.lower_limit / divisor * scale
            upper = rule.upper_limit / divisor * scale
            if a <= lower:
                method, gross, label = "small", n * rule.small_rate, f"{rule.small_rate:.0%}"
            elif a >= upper:
                method, gross, label = "main", n * rule.main_rate, f"{rule.main_rate:.0%}"
            else:
                method = "marginal"
                gross = n * rule.main_rate
                mr = rule.mr_fraction * (upper - a) * n / a
                label = f"{rule.main_rate:.0%} less marginal relief"
        tax = gross - mr
        parts.append(Part(cursor, part_end, days, n, a, lower, upper, method,
                          gross, mr, tax, label))
        cursor = part_end + timedelta(days=1)

    total = money(sum((p.tax for p in parts), D("0")))
    for p in parts:
        p.gross_tax, p.marginal_relief, p.tax = money(p.gross_tax), money(p.marginal_relief), money(p.tax)
    if taxable_profits <= 0:
        flags.append("NIL_RETURN: no tax due, but a CT600 is still required (CT.10).")
    if associated:
        flags.append(f"ASSOCIATED_COMPANIES: limits divided by {1 + associated}.")
    if len(parts) > 1:
        flags.append("SPLIT_BY_FINANCIAL_YEAR: profits time-apportioned by days.")
    if exempt_distributions:
        flags.append("AUGMENTED_PROFITS: exempt distributions included in the marginal relief test.")
    return TaxCharge(start, end, money(taxable_profits), associated, parts, total, flags)


def compute_for_period_of_account(start, end, taxable_profits, associated=0,
                                  exempt_distributions=D("0"), rules=None):
    """CT.2: one period of account -> one or two CT computations (profits apportioned by days)."""
    if rules is None:
        rules = load_rules()
    cts = split_into_ct_periods(start, end)
    total_days = days_inclusive(start, end)
    out = []
    for s, e in cts:
        share = D(days_inclusive(s, e)) / D(total_days)
        out.append(compute_charge(s, e, taxable_profits * share, associated,
                                  exempt_distributions * share, rules))
    return out