"""Accounts production (FRS 105 micro-entity): profit and loss account and balance sheet from the trial balance.

Every account must carry an FRS 105 heading (Account.heading_frs105). An account with no heading, or a heading
that is not in the tables below, BLOCKS the accounts: we never guess where a number is shown.
Headings follow the micro-entity formats (Companies Act 2006 small companies regulations, micro-entity section).
FRS 102 Section 1A is not built yet and is blocked.
"""
from decimal import Decimal as D

from .checks import parse_amount

TWO = D("0.01")

# (key, label, kind). kind: income (credit-positive) or expense (debit-positive)
PL_HEADINGS = [
    ("turnover", "Turnover", "income"),
    ("other_income", "Other income", "income"),
    ("raw_materials", "Cost of raw materials and consumables", "expense"),
    ("staff_costs", "Staff costs", "expense"),
    ("depreciation", "Depreciation and other amounts written off assets", "expense"),
    ("other_charges", "Other charges", "expense"),
    ("tax", "Tax", "expense"),
]
# kind: asset (debit-positive) or liability (credit-positive)
BS_HEADINGS = [
    ("called_up_unpaid", "Called up share capital not paid", "asset"),
    ("fixed_assets", "Fixed assets", "asset"),
    ("current_assets", "Current assets", "asset"),
    ("prepayments", "Prepayments and accrued income", "asset"),
    ("creditors_within_1yr", "Creditors: amounts falling due within one year", "liability"),
    ("creditors_after_1yr", "Creditors: amounts falling due after more than one year", "liability"),
    ("provisions", "Provisions for liabilities", "liability"),
    ("accruals_deferred_income", "Accruals and deferred income", "liability"),
    ("capital_reserves", "Capital and reserves", "liability"),
]
PL = {k: (label, kind) for k, label, kind in PL_HEADINGS}
BS = {k: (label, kind) for k, label, kind in BS_HEADINGS}


class AccountsError(ValueError):
    pass


def _q(v):
    return D(v).quantize(TWO)


def _totals(lines, accounts, use_prior):
    """Returns (pl, bs) dicts heading -> amount (shown sign). use_prior reads the prior_year column."""
    pl = {k: D("0.00") for k in PL}
    bs = {k: D("0.00") for k in BS}
    for l in lines:
        acc = accounts.get(l["code"])
        if acc is None:
            raise AccountsError(f"Account {l['code']} is not in the chart of accounts.")
        heading = (acc.heading_frs105 or "").strip()
        if not heading:
            raise AccountsError(f"Account {l['code']} {acc.name} has no FRS 105 heading, so it cannot be placed in the accounts.")
        table = BS if acc.is_balance_sheet else PL
        if heading not in table:
            where = "balance sheet" if acc.is_balance_sheet else "profit and loss"
            raise AccountsError(f"Account {l['code']} {acc.name} has heading '{heading}', which is not a {where} heading.")
        if use_prior:
            net = D(l["prior_year"])                      # debit-positive
        else:
            net = parse_amount(l.get("debit")) - parse_amount(l.get("credit"))
        kind = table[heading][1]
        table_amounts = bs if acc.is_balance_sheet else pl
        table_amounts[heading] += net if kind in ("asset", "expense") else -net
    return pl, bs


def _statements(pl, bs, retained_from_pl=True):
    turnover, other = pl["turnover"], pl["other_income"]
    expenses = sum((pl[k] for k, _, kind in PL_HEADINGS if kind == "expense"), D("0.00"))
    profit = turnover + other - expenses
    net_current = bs["current_assets"] + bs["prepayments"] - bs["creditors_within_1yr"]
    total_less_cl = bs["called_up_unpaid"] + bs["fixed_assets"] + net_current
    net_assets = total_less_cl - bs["creditors_after_1yr"] - bs["provisions"] - bs["accruals_deferred_income"]
    capital = bs["capital_reserves"] + profit      # reserves b/f in the TB + this year's result
    return {
        "profit": _q(profit), "net_current_assets": _q(net_current),
        "total_assets_less_current_liabilities": _q(total_less_cl),
        "net_assets": _q(net_assets), "capital_and_reserves": _q(capital),
    }


def build_accounts(period, lines, accounts):
    """lines: dicts code/name/debit/credit/prior_year. accounts: {code: Account-like}."""
    if period.standard != "FRS105":
        raise AccountsError("Only FRS 105 accounts are built so far. FRS 102 Section 1A is blocked until it is built.")
    pl, bs = _totals(lines, accounts, use_prior=False)
    s = _statements(pl, bs)
    if s["net_assets"] != s["capital_and_reserves"]:
        raise AccountsError(f"The balance sheet does not balance: net assets {s['net_assets']} but capital and reserves "
                            f"{s['capital_and_reserves']}. Check the trial balance.")
    comp = None
    flags = []
    if all(l.get("prior_year") is not None for l in lines) and lines:
        cpl, cbs = _totals(lines, accounts, use_prior=True)
        cs = _statements(cpl, cbs)
        # prior-year column of the TB holds last year's closing balances, so last year's profit is already in reserves
        comp = {"pl": cpl, "bs": cbs, "s": cs}
    else:
        flags.append("No comparative figures: a prior_year value is needed on every line, so the prior-year column is left out.")
    flags += [
        "REVIEW: FRS 105 micro-entity formats and headings were set up from the regulations as understood; an accountant must confirm "
        "them, and confirm the company qualifies as a micro-entity (two of three limits; the limits depend on the year the period begins, shown on the Details tab).",
        "REVIEW: the notes the micro-entity accounts need (average employees, off-balance-sheet, advances to directors) and the "
        "directors' statements are not produced yet.",
        "Profit for the year is the P&L total of the trial balance. It is added to reserves brought forward (reserves accounts in the TB).",
    ]
    def rows(table, cur, prior):
        out = []
        for k, label, _ in table:
            out.append({"key": k, "label": label, "amount": str(_q(cur[k])),
                        "prior": None if prior is None else str(_q(prior[k]))})
        return out
    return {
        "standard": "FRS105",
        "period": {"start": str(period.start), "end": str(period.end)},
        "pl": rows(PL_HEADINGS, pl, comp["pl"] if comp else None),
        "bs": rows(BS_HEADINGS, bs, comp["bs"] if comp else None),
        "totals": {k: str(v) for k, v in s.items()},
        "prior_totals": None if comp is None else {k: str(v) for k, v in comp["s"].items()},
        "flags": flags,
    }


# iXBRL tags checked on the FRC UKSEF 2025 Tagging Guide (frc.org.uk, 30 Nov 2026). Only these two were confirmed.
# Every other heading is NOT tagged yet: we do not guess taxonomy element names.
IXBRL_VERIFIED = {"profit": "core:ProfitLoss", "average_employees": "core:AverageNumberEmployeesDuringPeriod"}
NOTE_QUESTIONS = [
    ("average_employees", "Average number of employees"),
    ("no_advances_to_directors", "Confirm: no advances, credits or guarantees to directors"),
    ("no_off_balance_sheet", "Confirm: no off-balance-sheet arrangements"),
    ("audit_exemption_claimed", "Directors' statement: audit exemption claimed"),
    ("directors_acknowledge", "Directors' statement: directors acknowledge their responsibilities"),
    ("micro_regime_applied", "Directors' statement: accounts follow the micro-entity regime"),
    ("approved_on", "Date the accounts were approved"),
    ("signing_director", "Director who signs the balance sheet"),
]


def filing_blockers(notes, company_directors):
    """What still stops the accounts from being filed. notes: AccountsNotes or None."""
    out = []
    for key, label in NOTE_QUESTIONS:
        v = getattr(notes, key, None) if notes else None
        if v is None or v == "":
            out.append(f"Not answered yet: {label}.")
        elif v is False:
            out.append(f"Answered No: {label}. Micro-entity accounts cannot be filed on this basis, so a person must review it.")
    if notes and notes.signing_director and notes.signing_director not in (company_directors or []):
        out.append("The signing director is not one of the directors on the company record.")
    out.append("iXBRL file cannot be produced yet: taxonomy element names are confirmed only for profit/loss and average employees. "
               "Load the FRC taxonomy tag table for the other headings before filing.")
    return out
