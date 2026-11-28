"""CT.3 / CT.6 tax bridge: accounting profit -> taxable total profits.

Each add-back is sourced from the tax_flag on the trial balance line (traceable, no
double counting: one account has one flag). Add-backs can be overridden with a reason.
Capital allowances are a SEPARATE schedule and are an input until the CT.5 pools exist;
accounting depreciation is never used as an allowance.
"""
from dataclasses import dataclass, field
from decimal import Decimal

from .checks import parse_amount

D = Decimal
ADD_BACK_FLAGS = {"disallowable", "depreciation", "capital"}
DEDUCT_FLAGS = {"non_taxable_income"}


class BridgeError(ValueError):
    pass


@dataclass
class BridgeLine:
    code: str
    name: str
    flag: str
    amount: Decimal          # positive number added back (or deducted)
    overridden: bool = False
    reason: str = ""

    def as_dict(self):
        return {"code": self.code, "name": self.name, "flag": self.flag,
                "amount": str(self.amount), "overridden": self.overridden, "reason": self.reason}


@dataclass
class Bridge:
    accounting_profit: Decimal
    add_backs: list
    deductions: list
    capital_allowances: Decimal
    balancing_charges: Decimal
    adjusted_profit: Decimal          # before losses
    losses_used: Decimal
    losses_carried_forward: Decimal   # unused b/f + any new loss arising
    taxable_profit: Decimal           # taxable total profits (never below 0)
    flags: list = field(default_factory=list)

    def as_dict(self):
        return {
            "accounting_profit": str(self.accounting_profit),
            "add_backs": [l.as_dict() for l in self.add_backs],
            "total_add_backs": str(sum((l.amount for l in self.add_backs), D("0.00"))),
            "deductions": [l.as_dict() for l in self.deductions],
            "capital_allowances": str(self.capital_allowances),
            "balancing_charges": str(self.balancing_charges),
            "adjusted_profit": str(self.adjusted_profit),
            "losses_used": str(self.losses_used),
            "losses_carried_forward": str(self.losses_carried_forward),
            "taxable_profit": str(self.taxable_profit),
            "flags": self.flags,
        }


def build_bridge(lines, accounts, capital_allowances=D("0"), losses_bf=D("0"), overrides=None,
                 balancing_charges=D("0")):
    """lines: iterable of dicts code/name/debit/credit. accounts: {code: Account-like with
    is_balance_sheet, tax_flag, name}. overrides: list of {code, amount, reason}."""
    for v in (capital_allowances, losses_bf, balancing_charges):
        if not isinstance(v, Decimal) or v < 0:
            raise BridgeError("capital_allowances and losses_bf must be Decimal amounts, 0 or more.")
    given = overrides or []
    overrides = {}
    for o in given:
        code, reason = str(o.get("code", "")).strip(), str(o.get("reason", "")).strip()
        if not code or not reason:
            raise BridgeError("Every override needs an account code and a recorded reason.")
        amt = parse_amount(o.get("amount"))
        if amt < 0:
            raise BridgeError(f"Override for {code}: amount cannot be negative.")
        overrides[code] = (amt, reason)

    profit = D("0.00")
    add_backs, deductions = [], []
    seen_override = set()
    for l in lines:
        acc = accounts.get(l["code"])
        if acc is None:
            raise BridgeError(f"Account {l['code']} is not in the chart of accounts.")
        if acc.is_balance_sheet:
            continue
        net = parse_amount(l.get("credit")) - parse_amount(l.get("debit"))  # income positive
        profit += net
        flag = acc.tax_flag
        if l["code"] in overrides:
            amt, reason = overrides[l["code"]]
            seen_override.add(l["code"])
            if flag in DEDUCT_FLAGS:
                deductions.append(BridgeLine(l["code"], acc.name, flag, amt, True, reason))
            else:
                add_backs.append(BridgeLine(l["code"], acc.name, flag, amt, True, reason))
        elif flag in ADD_BACK_FLAGS:
            amt = -net
            if amt > 0:   # expense debit balance is added back
                add_backs.append(BridgeLine(l["code"], acc.name, flag, amt))
        elif flag in DEDUCT_FLAGS and net > 0:
            deductions.append(BridgeLine(l["code"], acc.name, flag, net))
    unknown = set(overrides) - seen_override
    if unknown:
        raise BridgeError(f"Override given for account(s) not on the P&L of this trial balance: {', '.join(sorted(unknown))}.")

    total_add = sum((l.amount for l in add_backs), D("0.00"))
    total_ded = sum((l.amount for l in deductions), D("0.00"))
    adjusted = profit + total_add + balancing_charges - total_ded - capital_allowances

    flags = []
    if adjusted >= 0:
        used = min(losses_bf, adjusted)
        carried = losses_bf - used
        taxable = adjusted - used
    else:
        used = D("0.00")
        carried = losses_bf + (-adjusted)
        taxable = D("0.00")
        flags.append("TRADING_LOSS: a loss arises; CT600 still required, loss carried forward.")
    if capital_allowances:
        flags.append("CAPITAL_ALLOWANCES_INPUT: entered as a total; pool calculation (CT.5) not built yet.")
    if losses_bf:
        flags.append("LOSSES_SIMPLE: carry-forward set against total profits only; restrictions (CT.13) not built.")
    if overrides:
        flags.append(f"OVERRIDES: {len(overrides)} add-back(s) overridden with recorded reasons.")
    return Bridge(profit, add_backs, deductions, capital_allowances, balancing_charges, adjusted, used, carried, taxable, flags)
