"""CT.5 capital allowances: main and special rate pools, AIA, FYA / full expensing, WDA
(with hybrid rate across a rate change), small pools, disposals and balancing charges.

Decimal only. Rates and limits sit in dated rule tables; only ENACTED measures are rows
(the proposed 12% WDA from April 2027 and 50% FYA from January 2027 are NOT here: T09).
Cases outside what is modelled are blocked with a clear message, never guessed.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from .tax import TaxError, add_months, days_inclusive, money

D = Decimal
MIN_SUPPORTED = date(2023, 4, 1)


@dataclass(frozen=True)
class WdaRate:
    effective_from: date
    main: Decimal
    special: Decimal


WDA_RATES = (
    WdaRate(date(2023, 4, 1), D("0.18"), D("0.06")),
    WdaRate(date(2026, 4, 1), D("0.14"), D("0.06")),   # SRD: main-rate WDA 14% from 1 April 2026
)
AIA_LIMITS = ((date(2023, 4, 1), D("1000000")),)
# allowance type -> (pool, rate, available from)
FYA_RULES = {
    "full_expensing": ("main", D("1.00"), date(2023, 4, 1)),
    "special_fya": ("special", D("0.50"), date(2023, 4, 1)),
    "fya_40": ("main", D("0.40"), date(2026, 1, 1)),    # SRD: FYA currently 40% (50% proposed, off)
}
SMALL_POOL_LIMIT = D("1000")
ADDITION_TYPES = {"aia", "wda_only"} | set(FYA_RULES)


def _latest(rows, d, key=lambda r: r[0]):
    ok = [r for r in rows if key(r) <= d]
    if not ok:
        raise TaxError(f"No enacted rule covers {d}; capital allowances before {MIN_SUPPORTED} are not supported.")
    return max(ok, key=key)


def _amount(v, what, allow_zero=True):
    if not isinstance(v, Decimal) or v < 0 or (not allow_zero and v == 0):
        raise TaxError(f"{what} must be a Decimal amount{'' if allow_zero else ' above 0'}.")
    return v


@dataclass
class PoolResult:
    name: str
    opening: Decimal
    additions: Decimal
    disposals: Decimal
    balance: Decimal
    wda_rate: Decimal
    method: str
    allowance: Decimal
    balancing_charge: Decimal
    closing: Decimal

    def as_dict(self):
        return {"pool": self.name, "opening_tax_value": str(money(self.opening)),
                "additions_to_pool": str(money(self.additions)), "disposal_proceeds": str(money(self.disposals)),
                "balance_before_allowance": str(money(self.balance)),
                "wda_rate": f"{(self.wda_rate * 100).quantize(D('0.0001'))}%", "method": self.method,
                "allowance": str(self.allowance), "balancing_charge": str(self.balancing_charge),
                "closing_tax_value": str(self.closing)}


@dataclass
class CapitalResult:
    aia_limit: Decimal
    aia_claimed: Decimal
    fya_claimed: Decimal
    pools: list
    claims: list
    flags: list = field(default_factory=list)

    @property
    def total_allowances(self):
        return money(self.aia_claimed + self.fya_claimed + sum((p.allowance for p in self.pools), D("0")))

    @property
    def balancing_charges(self):
        return money(sum((p.balancing_charge for p in self.pools), D("0")))

    def as_dict(self):
        return {"aia_limit": str(money(self.aia_limit)), "aia_claimed": str(money(self.aia_claimed)),
                "fya_or_full_expensing_claimed": str(money(self.fya_claimed)),
                "claims": self.claims, "pools": [p.as_dict() for p in self.pools],
                "total_allowances": str(self.total_allowances),
                "balancing_charges": str(self.balancing_charges), "flags": self.flags}


def _wda_effective(start, end, pool, year_days):
    """Hybrid WDA: day-weighted across rate changes, scaled to period length."""
    total, cursor = D("0"), start
    while cursor <= end:
        row = _latest(WDA_RATES, cursor, key=lambda r: r.effective_from)
        nxt = [r.effective_from for r in WDA_RATES if r.effective_from > cursor]
        seg_end = min([end] + [n - timedelta(days=1) for n in nxt])
        rate = row.main if pool == "main" else row.special
        total += rate * days_inclusive(cursor, seg_end)
        cursor = seg_end + timedelta(days=1)
    return total / D(year_days)


def compute_capital_allowances(start, end, opening_main=D("0"), opening_special=D("0"),
                               additions=(), disposals=(), associated=0, aia_limit_override=None):
    if end < start or end > add_months(start, 12) - timedelta(days=1):
        raise TaxError("Capital allowances are computed for one CT period of 12 months or less. "
                       "Longer periods (for example 18 months) are not supported with capital allowances yet.")
    if start < MIN_SUPPORTED:
        raise TaxError(f"Capital allowances before {MIN_SUPPORTED} are not supported.")
    _amount(opening_main, "opening_main"); _amount(opening_special, "opening_special")

    days = days_inclusive(start, end)
    year_days = (add_months(start, 12) - start).days
    scale = D(days) / D(year_days)
    flags = []

    needs_aia = any(a.get("type") == "aia" for a in additions)
    if needs_aia and associated and aia_limit_override is None:
        raise TaxError("This company has associated companies, so the AIA limit is shared. "
                       "Enter the share allocated to this company as aia_limit_override.")
    if aia_limit_override is not None:
        _amount(aia_limit_override, "aia_limit_override")
        aia_limit = aia_limit_override
        flags.append("AIA_LIMIT_OVERRIDE: limit entered by the user.")
    else:
        aia_limit = _latest(AIA_LIMITS, start)[1] * scale

    add_to_pool = {"main": D("0"), "special": D("0")}
    aia_used = D("0")
    fya_used = D("0")
    claims = []
    for i, a in enumerate(sorted(additions, key=lambda x: x["date"]), start=1):
        t, pool, when = a.get("type"), a.get("pool"), a["date"]
        amt = _amount(a["amount"], f"addition {i} amount", allow_zero=False)
        if t not in ADDITION_TYPES:
            raise TaxError(f"Addition {i}: type must be one of {sorted(ADDITION_TYPES)}.")
        if pool not in ("main", "special"):
            raise TaxError(f"Addition {i}: pool must be 'main' or 'special'.")
        if not (start <= when <= end):
            raise TaxError(f"Addition {i} is dated {when}, outside the period {start} to {end}.")
        claimed = D("0")
        if t == "aia":
            claimed = min(amt, aia_limit - aia_used)
            aia_used += claimed
            if claimed < amt:
                flags.append(f"AIA_EXHAUSTED: addition {i}: {money(amt - claimed)} above the AIA limit goes to the {pool} pool.")
        elif t in FYA_RULES:
            f_pool, rate, avail = FYA_RULES[t]
            if pool != f_pool:
                raise TaxError(f"Addition {i}: '{t}' applies to the {f_pool} pool, not {pool}.")
            if when < avail:
                raise TaxError(f"Addition {i}: '{t}' is not available for expenditure before {avail}.")
            claimed = amt * rate
            fya_used += claimed
        add_to_pool[pool] += amt - claimed
        claims.append({"date": when.isoformat(), "description": a.get("description", ""), "pool": pool,
                       "type": t, "amount": str(money(amt)), "claimed_now": str(money(claimed)),
                       "to_pool": str(money(amt - claimed))})

    disp = {"main": D("0"), "special": D("0")}
    for i, x in enumerate(disposals, start=1):
        pool = x.get("pool")
        if pool not in ("main", "special"):
            raise TaxError(f"Disposal {i}: pool must be 'main' or 'special'.")
        if x.get("previously_claimed_fya"):
            raise TaxError(f"Disposal {i}: disposing of an asset that had a first year allowance or full expensing "
                           "needs dedicated rules. The case is blocked, not guessed.")
        if not (start <= x["date"] <= end):
            raise TaxError(f"Disposal {i} is dated {x['date']}, outside the period.")
        proceeds = _amount(x["proceeds"], f"disposal {i} proceeds")
        cost = x.get("original_cost")
        if cost is None:
            flags.append(f"DISPOSAL_COST_NOT_GIVEN: disposal {i}: if proceeds exceed original cost, cap at cost; the excess is a chargeable gain.")
        elif proceeds > _amount(cost, f"disposal {i} original_cost"):
            flags.append(f"CHARGEABLE_GAIN: disposal {i}: proceeds capped at cost; the excess is not a capital allowance item.")
            proceeds = cost
        disp[pool] += proceeds

    pools = []
    small = SMALL_POOL_LIMIT * scale
    for name, opening in (("main", opening_main), ("special", opening_special)):
        bal = opening + add_to_pool[name] - disp[name]
        rate = _wda_effective(start, end, name, year_days)
        allowance = bc = D("0")
        method = "wda"
        if bal < 0:
            bc, bal_after, method = -bal, D("0"), "balancing_charge"
        elif bal == 0:
            bal_after, method = D("0"), "nil"
        elif bal <= small:
            allowance, bal_after, method = bal, D("0"), "small_pool"
        else:
            allowance = bal * rate
            bal_after = bal - allowance
        allowance, bc = money(allowance), money(bc)
        closing = D("0.00") if method in ("balancing_charge", "small_pool", "nil") else money(bal - allowance)
        pools.append(PoolResult(name, opening, add_to_pool[name], disp[name], bal, rate, method, allowance, bc, closing))
    if any(p.method == "balancing_charge" for p in pools):
        flags.append("BALANCING_CHARGE: disposal proceeds exceed the pool; the charge is added to taxable profit.")
    if any(abs(p.wda_rate - (D("0.18") if p.name == "main" else D("0.06"))) > D("0.0001")
           and p.name == "main" for p in pools) and start < date(2026, 4, 1) <= end:
        flags.append("HYBRID_WDA: period straddles the 1 April 2026 rate change; day-weighted rate used.")
    return CapitalResult(aia_limit, aia_used, fya_used, pools, claims, flags)
