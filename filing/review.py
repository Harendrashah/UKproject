"""Smart review: plain rule checks on a trial balance that an accountant would look at first.
It only POINTS at things (never changes a number, never guesses a tax answer). Levels: warn = look at this, info = good to know."""
from decimal import Decimal as D

from .accounts import BS, PL

Z = D("0.00")
BIG_CHANGE_PCT = D("50")      # prior-year comparison: more than 50% change ...
BIG_CHANGE_MIN = D("1000")    # ... and more than 1,000 pounds


def m(v):
    return str(D(v).quantize(Z))


def _kind(acc):
    """'asset' | 'liability' | 'income' | 'expense' from the FRS 105 heading, or None if the account has no heading."""
    h = (getattr(acc, "heading_frs105", "") or "").strip()
    table = BS if acc.is_balance_sheet else PL
    return table[h][1] if h in table else None


def review_trial_balance(rows, accounts):
    """rows: dicts code/name/debit/credit/prior_year (Decimal). accounts: {code: Account}."""
    out = []

    def add(level, code, message, account=None):
        out.append({"level": level, "code": code, "message": message, "account": account})

    income = expenses = fixed = depreciation = D("0")
    for r in rows:
        acc = accounts.get(r["code"])
        if acc is None:
            continue
        net = r["debit"] - r["credit"]                      # debit-positive
        label = f"{r['code']} {acc.name}"
        kind = _kind(acc)
        if kind is None:
            add("warn", "NO_HEADING", f"{label} has no FRS 105 heading, so it cannot be placed in the accounts.", r["code"])
        shown = net if kind in ("asset", "expense") else -net       # normal-side positive
        if kind is not None and shown < Z:
            side = {"asset": "debit", "expense": "debit", "liability": "credit", "income": "credit"}[kind]
            add("warn", "UNUSUAL_SIDE", f"{label} has a balance on the opposite side to normal (it should be a {side} balance): "
                f"{m(abs(net))}. Check for a posting error.", r["code"])
        if kind == "liability" and acc.is_balance_sheet and "director" in acc.name.lower() and net > Z:
            add("warn", "DIRECTORS_LOAN_OVERDRAWN", f"{label} is overdrawn (the director owes the company {m(net)}). "
                "This can create a tax charge on the company. An accountant must review it.", r["code"])
        if acc.tax_flag in ("disallowable", "partial") and net != Z:
            add("info", "ADD_BACK", f"{label} is flagged as not fully tax-deductible. It is added back in the tax bridge.", r["code"])
        if kind == "income" and acc.heading_frs105 == "turnover":
            income += shown
        if kind == "expense":
            expenses += shown
        if acc.heading_frs105 == "fixed_assets":
            fixed += shown
        if acc.heading_frs105 == "depreciation":
            depreciation += shown
        py = r.get("prior_year")
        if py is not None and acc.is_balance_sheet and py != Z:
            change = abs(net - py)
            if change > BIG_CHANGE_MIN and change * 100 / abs(py) > BIG_CHANGE_PCT:
                add("info", "BIG_CHANGE", f"{label} moved from {m(py)} last year to {m(net)} this year. Check it is expected.", r["code"])

    pl_activity = any(_kind(accounts[r["code"]]) in ("income", "expense") and (r["debit"] or r["credit"])
                      for r in rows if r["code"] in accounts)
    if not pl_activity:
        add("info", "NO_ACTIVITY", "There are no profit and loss balances. If the company was dormant, check dormant-company rules.")
    elif income == Z:
        add("info", "NO_TURNOVER", "There are costs but no turnover (no sales account has a balance).")
    if fixed > Z and depreciation == Z:
        add("info", "NO_DEPRECIATION", f"There are fixed assets ({m(fixed)}) but no depreciation charge. Check that is right.")
    if fixed == Z and depreciation > Z:
        add("warn", "DEPRECIATION_NO_ASSETS", f"There is a depreciation charge ({m(depreciation)}) but no fixed assets balance.")
    return out