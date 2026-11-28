"""Self-employment profit, Class 2 / Class 4 NIC, student loan, payments on account (TX.6, TX.7, TX.9).

Pure Decimal logic. Only the cases below are modelled; everything else is blocked, not guessed:
- Self-employment losses (loss relief), basis period reform (2023-24 transition), partnership income.
- Class 2 for voluntary payers, HICBC, CGT (later slices).
"""
from datetime import date
from decimal import Decimal as D

from . import rules as R
from .calc import CalcError, money


def se_profit(turnover, expenses, use_trading_allowance):
    """Return (profit, detail dict). Trading allowance replaces actual expenses (partial relief)."""
    if turnover < 0 or expenses < 0:
        raise CalcError("Self-employment amounts cannot be negative.")
    ta = R.TRADING_ALLOWANCE
    if use_trading_allowance:
        if expenses:
            raise CalcError("The trading allowance replaces expenses. Remove the expenses or do not claim the allowance.")
        allowance = min(ta, turnover)
        profit = turnover - allowance
        return profit, {"turnover": turnover, "expenses": D("0"), "trading_allowance": allowance, "profit": profit,
                        "method": "full relief" if turnover <= ta else "partial relief"}
    if expenses > turnover:
        raise CalcError("Self-employment expenses are more than turnover. Loss relief is not supported yet, so this case is blocked.")
    return turnover - expenses, {"turnover": turnover, "expenses": expenses, "trading_allowance": D("0"),
                                 "profit": turnover - expenses, "method": "actual expenses"}


def nic(start_year, profit):
    r = R.nic_rules_for(start_year)
    notes = []
    c4 = D("0")
    if profit > r.class4_lower:
        c4 = r.class4_main_rate * (min(profit, r.class4_upper) - r.class4_lower)
    if profit > r.class4_upper:
        c4 += r.class4_upper_rate * (profit - r.class4_upper)
    c2 = D("0")
    if r.class2_compulsory:
        if profit >= r.class2_small_profits:
            c2 = r.class2_weekly * R.CLASS2_WEEKS
    else:
        notes.append("Class 2 is not compulsory from 2024-25: profits at or above the small profits threshold count as paid. "
                     "Voluntary Class 2 is not calculated.")
    notes.append("REVIEW: Class 2 compulsory / voluntary status and the 52-week count to be confirmed against HMRC's calculation specification.")
    return {"class4": money(c4), "class2": money(c2), "class4_lower": r.class4_lower, "class4_upper": r.class4_upper,
            "class4_rates": (r.class4_main_rate, r.class4_upper_rate), "notes": notes}


def student_loan(start_year, total_income, plan, postgraduate, already_deducted):
    th = R.student_loan_for(start_year)
    lines = []
    if plan not in (None, "", "none"):
        if plan not in ("plan1", "plan2", "plan4"):
            raise CalcError(f"Student loan plan '{plan}' is not supported for {start_year}-{str(start_year + 1)[2:]}.")
        lines.append(("plan", plan))
    if postgraduate:
        lines.append(("postgraduate", "postgraduate"))
    out, total = [], D("0")
    for _, key in lines:
        over = max(D("0"), total_income - th[key])
        amt = over * R.SL_RATES[key]
        out.append({"plan": key, "threshold": th[key], "income_over_threshold": over, "rate": R.SL_RATES[key], "repayment": money(amt)})
        total += amt
    return {"lines": out, "total": money(total), "already_deducted": already_deducted,
            "notes": ["REVIEW: student loan income definition and rounding to be aligned with HMRC's specification."] if lines else []}


def payments_on_account(start_year, income_tax, class4, deducted_at_source):
    """POA for the NEXT tax year, based on this year's income tax + Class 4 less tax deducted at source."""
    due1 = date(start_year + 2, 1, 31)
    due2 = date(start_year + 2, 7, 31)
    base = income_tax + class4
    relevant = base - deducted_at_source
    reason = None
    if relevant < R.POA_MIN:
        reason = f"Relevant amount £{money(max(relevant, D('0'))):,} is below £{R.POA_MIN:,.0f}."
    elif base > 0 and deducted_at_source > base * R.POA_SOURCE_LIMIT:
        reason = "More than 80% of the tax was collected at source."
    if reason:
        return {"due": False, "reason": reason, "relevant_amount": money(max(relevant, D("0"))), "each": D("0.00"),
                "dates": [due1.isoformat(), due2.isoformat()]}
    return {"due": True, "reason": None, "relevant_amount": money(relevant), "each": money(relevant / 2),
            "dates": [due1.isoformat(), due2.isoformat()]}
