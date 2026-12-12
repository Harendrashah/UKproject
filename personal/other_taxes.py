"""Self-employment profit, Class 2 / Class 4 NIC, student loan, payments on account (TX.6, TX.7, TX.9).

Pure Decimal logic. Only the cases below are modelled; everything else is blocked, not guessed:
- Self-employment losses (loss relief), basis period reform (2023-24 transition), partnership income.
- Class 2 for voluntary payers, HICBC, CGT (later slices).
"""
from datetime import date
from decimal import Decimal as D

from . import rules as R
from .calc import CalcError, money


def se_profit(start_year, turnover, expenses, use_trading_allowance):
    """Return (profit, detail dict). Trading allowance replaces actual expenses (partial relief)."""
    if turnover < 0 or expenses < 0:
        raise CalcError("Self-employment amounts cannot be negative.")
    ta = R.allowances_for(start_year)["trading_allowance"]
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
            c2 = r.class2_weekly * R.allowances_for(start_year)["class2_weeks"]
    else:
        notes.append("Class 2 is not compulsory from 2024-25: profits at or above the small profits threshold count as paid. "
                     "Voluntary Class 2 is not calculated.")
    notes.append("REVIEW: Class 2 compulsory / voluntary status and the 52-week count to be confirmed against HMRC's calculation specification.")
    return {"class4": money(c4), "class2": money(c2), "class4_lower": r.class4_lower, "class4_upper": r.class4_upper,
            "class4_rates": (r.class4_main_rate, r.class4_upper_rate), "notes": notes}


def student_loan(start_year, total_income, plan, postgraduate, already_deducted):
    th = R.student_loan_for(start_year)
    al = R.allowances_for(start_year)
    rates = {"plan1": al["sl_rate"], "plan2": al["sl_rate"], "plan4": al["sl_rate"], "plan5": al["sl_rate"], "postgraduate": al["sl_rate_postgrad"]}
    lines = []
    if plan not in (None, "", "none"):
        if plan not in ("plan1", "plan2", "plan4", "plan5"):
            raise CalcError(f"Student loan plan '{plan}' is not supported for {start_year}-{str(start_year + 1)[2:]}.")
        lines.append(("plan", plan))
    if postgraduate:
        lines.append(("postgraduate", "postgraduate"))
    out, total = [], D("0")
    for _, key in lines:
        if th[key] is None:
            raise CalcError(f"The {key.replace('plan', 'Plan ')} threshold for {start_year}-{str(start_year + 1)[2:]} has not been entered on the Tax rates screen, so this case is blocked.")
        over = max(D("0"), total_income - th[key])
        amt = over * rates[key]
        out.append({"plan": key, "threshold": th[key], "income_over_threshold": over, "rate": rates[key], "repayment": money(amt)})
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
    al = R.allowances_for(start_year)
    if relevant < al["poa_min"]:
        reason = f"Relevant amount £{money(max(relevant, D('0'))):,} is below £{al['poa_min']:,.0f}."
    elif base > 0 and deducted_at_source > base * al["poa_source_limit"]:
        reason = f"More than {al['poa_source_limit']:.0%} of the tax was collected at source."
    if reason:
        return {"due": False, "reason": reason, "relevant_amount": money(max(relevant, D("0"))), "each": D("0.00"),
                "dates": [due1.isoformat(), due2.isoformat()]}
    return {"due": True, "reason": None, "relevant_amount": money(relevant), "each": money(relevant / 2),
            "dates": [due1.isoformat(), due2.isoformat()]}


def hicbc(start_year, adjusted_net_income, child_benefit):
    """High Income Child Benefit Charge. The user enters the Child Benefit actually received in the tax year,
    so no weekly rates are needed. Percentage is rounded down to a whole number, capped at 100%."""
    if child_benefit < 0:
        raise CalcError("Child Benefit cannot be negative.")
    threshold, step = R.hicbc_for(start_year)
    if child_benefit == 0 or adjusted_net_income <= threshold:
        return {"charge": D("0.00"), "percentage": 0, "threshold": threshold, "adjusted_net_income": adjusted_net_income,
                "child_benefit": child_benefit, "notes": []}
    pct = int(min(D("100"), ((adjusted_net_income - threshold) / step).to_integral_value(rounding="ROUND_FLOOR")))
    charge = money(child_benefit * D(pct) / 100)
    return {"charge": charge, "percentage": pct, "threshold": threshold, "adjusted_net_income": adjusted_net_income,
            "child_benefit": child_benefit,
            "notes": ["REVIEW: HICBC percentage rounded down to a whole number; confirm rounding of the charge against HMRC's calculation specification. "
                      "Which partner has the higher income, and any opt-out, are not checked."]}


def cgt(start_year, taxable_income, basic_limit, gains, losses, all_after_30_oct=False, res_gains=D("0"), early_gains=D("0"), losses_bf=D("0"), badr_gains=D("0"), badr_earlier=D("0")):
    """Capital Gains Tax. gains = other assets, res_gains = residential property, early_gains = other assets sold before the
    mid-year rate change (2024-25: before 30 October 2024). Order of set-off follows HMRC's SA108 notes for 2024-25:
    losses and the annual exempt amount go against the gains with the highest rates first; the unused basic rate band is
    used by the gains with the lowest rates first. Losses of the year are set against gains in full. Losses brought forward are used only as far as needed to bring the net gain down to the annual exempt amount. Business Asset Disposal Relief gains are taxed at the relief rate and use up the basic rate band first; earlier claims, typed in as an amount, count against the lifetime limit. Not supported: carried interest.
    taxable_income = income after the personal allowance."""
    if min(gains, losses, res_gains, early_gains, losses_bf, badr_gains, badr_earlier) < 0:
        raise CalcError("Capital gains and losses cannot be negative.")
    total_gains = gains + res_gains + early_gains + badr_gains
    if total_gains == 0 and losses == 0 and losses_bf == 0:
        return {"tax": D("0.00"), "gains": total_gains, "losses": losses, "net_gain": D("0.00"), "exempt_used": D("0.00"),
                "taxable_gain": D("0.00"), "at_lower": D("0.00"), "at_higher": D("0.00"), "lower_rate": D("0"), "higher_rate": D("0"),
                "loss_carried_forward": D("0.00"), "losses_bf_used": D("0.00"), "lines": [], "notes": []}
    rules = R.cgt_for(start_year)
    main = (rules["lower"], rules["higher"])
    classes = []
    if gains:
        if rules["early"] is not None and not all_after_30_oct:
            raise CalcError("This year's Capital Gains Tax rates changed part-way through the year. Say that all the other-asset gains were after the "
                            "change (tick the box on the tax year), or enter the earlier ones as gains at the earlier rates. Otherwise this case is blocked.")
        classes.append({"name": "Other assets", "gains": gains, "rates": main})
    if res_gains:
        classes.append({"name": "Residential property", "gains": res_gains, "rates": rules["res"] or main})
    if badr_gains:
        if rules["badr"] is None:
            raise CalcError("No Business Asset Disposal Relief rate is saved for this tax year, so gains with the relief cannot be calculated. This case is blocked.")
        if badr_gains + badr_earlier > rules["badr"][1]:
            raise CalcError(f"Gains with Business Asset Disposal Relief this year (£{badr_gains:,.2f}) plus the amount already claimed in earlier years (£{badr_earlier:,.2f}) "
                            f"are above the lifetime limit of £{rules['badr'][1]:,.2f}. This case is blocked.")
        classes.append({"name": "Business Asset Disposal Relief", "gains": badr_gains, "rates": (rules["badr"][0], rules["badr"][0])})
    if early_gains:
        if rules["early"] is None:
            raise CalcError("No earlier rates are saved for this tax year, so gains at the earlier rates cannot be calculated. This case is blocked.")
        classes.append({"name": "Other assets, earlier rates", "gains": early_gains, "rates": rules["early"]})
    net_after_year = max(D("0"), total_gains - losses)
    bf_used = min(losses_bf, max(D("0"), net_after_year - rules["exempt"]))
    net = net_after_year - bf_used
    carried = max(D("0"), losses - total_gains) + (losses_bf - bf_used)
    exempt_used = min(net, rules["exempt"])
    pool = min(losses, total_gains) + bf_used + exempt_used
    for c in sorted(classes, key=lambda c: (c["rates"][1], c["rates"][0]), reverse=True):
        used = min(c["gains"], pool)
        pool -= used
        c["taxable"] = c["gains"] - used
    room = max(D("0"), basic_limit - taxable_income)
    at_lower = at_higher = tax = D("0")
    lines = []
    for c in sorted(classes, key=lambda c: (c["rates"][0], c["rates"][1])):
        lo = min(c["taxable"], room)
        room -= lo
        hi = c["taxable"] - lo
        at_lower += lo
        at_higher += hi
        tax += lo * c["rates"][0] + hi * c["rates"][1]
        lines.append({"class": c["name"], "gain": str(c["gains"]), "taxable": str(c["taxable"]), "at_lower": str(lo), "at_higher": str(hi),
                      "lower_rate": str(c["rates"][0]), "higher_rate": str(c["rates"][1])})
    tax = money(tax)
    notes = ["REVIEW: Capital Gains Tax basic rate band (gains stacked on top of taxable income) and rounding to be confirmed against HMRC's "
             "calculation specification. Earlier lifetime claims for Business Asset Disposal Relief, carried interest, and 60-day property reporting are not handled."]
    if carried:
        notes.append(f"Losses of £{carried:,.2f} are not used up this year and can be carried forward (not saved yet).")
    return {"tax": tax, "gains": total_gains, "losses": losses, "net_gain": net, "exempt_used": exempt_used, "taxable_gain": net - exempt_used,
            "at_lower": at_lower, "at_higher": at_higher, "lower_rate": main[0], "higher_rate": main[1],
            "loss_carried_forward": carried, "losses_bf_used": bf_used, "lines": lines, "notes": notes}


def property_profit(start_year, income, expenses, use_allowance):
    """UK property profit. Property allowance replaces expenses (partial relief), cannot create a loss.
    Blocked: property losses, finance costs / mortgage interest relief, rent-a-room, jointly owned shares, premiums."""
    if income < 0 or expenses < 0:
        raise CalcError("Property amounts cannot be negative.")
    pa = R.allowances_for(start_year)["property_allowance"]
    if use_allowance:
        if expenses:
            raise CalcError("The property allowance replaces expenses. Remove the property expenses or do not claim the allowance.")
        allowance = min(pa, income)
        profit = income - allowance
        return profit, {"income": income, "expenses": D("0"), "allowance": allowance, "profit": profit,
                        "method": "full relief" if income <= pa else "partial relief"}
    if expenses > income:
        raise CalcError("Property expenses are more than property income. Property loss relief is not supported yet, so this case is blocked.")
    return income - expenses, {"income": income, "expenses": expenses, "allowance": D("0"), "profit": income - expenses,
                               "method": "actual expenses"}