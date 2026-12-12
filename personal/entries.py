"""Income entry types and entry checks (DI.3, DI.6, DI.7, DI.15). Pure Python, Decimal only."""
import re
from dataclasses import dataclass
from decimal import Decimal as D

from filing.checks import AmountError, parse_amount

# type -> (label, group, tax can be deducted?)
TYPES = {
    "employment_pay": ("Employment pay (P60 / P45)", "non_savings", True),
    "employment_benefits": ("Benefits in kind (P11D)", "non_savings", False),
    "employment_expenses": ("Employment expenses claimed", "deduction", False),
    "pension": ("Pension or annuity", "non_savings", True),
    "other_income": ("Other UK income", "non_savings", True),
    "savings_interest": ("Bank / building society interest (gross)", "savings", True),
    "dividends": ("UK dividends", "dividends", False),
    "self_employment_turnover": ("Self-employment turnover (sales)", "se_turnover", False),
    "self_employment_expenses": ("Self-employment allowable expenses", "se_expense", False),
    "gift_aid": ("Gift Aid donations (amount you paid)", "gift_aid", False),
    "pension_relief_at_source": ("Personal pension payments, relief at source (amount you paid)", "pension_net", False),
    "child_benefit": ("Child Benefit received in the tax year", "child_benefit", False),
    "capital_gains": ("Capital gains in the year: other assets, not residential property (before losses)", "cgt_gain", False),
    "capital_gains_res": ("Capital gains in the year: residential property (before losses)", "cgt_gain_res", False),
    "capital_gains_early": ("Capital gains at the earlier rates: other assets sold before the mid-year rate change (2024-25: before 30 October 2024)", "cgt_gain_early", False),
    "capital_gains_badr": ("Capital gains in the year that qualify for Business Asset Disposal Relief (before losses)", "cgt_gain_badr", False),
    "capital_gains_badr_earlier": ("Gains already claimed with Business Asset Disposal Relief in earlier years (counts against the lifetime limit)", "cgt_badr_earlier", False),
    "capital_losses": ("Capital losses in the year", "cgt_loss", False),
    "capital_losses_bf": ("Capital losses brought forward from earlier years (already reported to HMRC)", "cgt_loss_bf", False),
    "property_income": ("UK property rental income (gross)", "prop_income", False),
    "property_expenses": ("UK property allowable expenses (not mortgage interest)", "prop_expense", False),
    "student_loan_paye": ("Student loan already deducted by employer", "sl_paye", False),
}

NINO = re.compile(r"^[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z]\d{6}[A-D]$")
BAD_PREFIX = {"BG", "GB", "NK", "KN", "TN", "NT", "ZZ"}


def valid_nino(n):
    return bool(NINO.match(n)) and n[:2] not in BAD_PREFIX


@dataclass
class Issue:
    code: str
    message: str
    line: int | None = None

    def as_dict(self):
        return {"code": self.code, "message": self.message, "line": self.line}


def check_entries(entries):
    """entries: list of dicts type/description/amount/tax_deducted (raw). Returns (issues, totals)."""
    issues = []
    ns = sv = dv = paid = D("0.00")
    se_t = se_e = sl = ga = pn = cb = cg = cg_res = cg_early = cg_badr = cl = cl_bf = pi = pe = cg_badr_prev = D("0.00")
    for i, e in enumerate(entries, start=1):
        t = e.get("type")
        if t not in TYPES:
            issues.append(Issue("DI_BAD_TYPE", f"Line {i}: choose an income type.", i))
            continue
        label, group, taxable = TYPES[t]
        try:
            amount = parse_amount(e.get("amount"))
            tax = parse_amount(e.get("tax_deducted"))
        except AmountError as err:
            issues.append(Issue("DI_BAD_AMOUNT", f"Line {i} ({label}): {err}.", i))
            continue
        if amount < 0 or tax < 0:
            issues.append(Issue("DI_NEGATIVE", f"Line {i} ({label}): amounts cannot be negative.", i))
            continue
        if tax and not taxable:
            issues.append(Issue("DI_TAX_NOT_ALLOWED", f"Line {i} ({label}): tax deducted is not entered on this type.", i))
        if tax > amount:
            issues.append(Issue("DI_TAX_EXCEEDS_INCOME", f"Line {i} ({label}): tax deducted £{tax:,.2f} is more than the income £{amount:,.2f}.", i))
        if group == "non_savings":
            ns += amount
        elif group == "deduction":
            ns -= amount
        elif group == "savings":
            sv += amount
        elif group == "se_turnover":
            se_t += amount
        elif group == "se_expense":
            se_e += amount
        elif group == "sl_paye":
            sl += amount
        elif group == "prop_income":
            pi += amount
        elif group == "prop_expense":
            pe += amount
        elif group == "cgt_gain":
            cg += amount
        elif group == "cgt_gain_res":
            cg_res += amount
        elif group == "cgt_gain_early":
            cg_early += amount
        elif group == "cgt_gain_badr":
            cg_badr += amount
        elif group == "cgt_badr_earlier":
            cg_badr_prev += amount
        elif group == "cgt_loss":
            cl += amount
        elif group == "cgt_loss_bf":
            cl_bf += amount
        elif group == "child_benefit":
            cb += amount
        elif group == "gift_aid":
            ga += amount
        elif group == "pension_net":
            pn += amount
        else:
            dv += amount
        paid += tax
    if ns < 0:
        issues.append(Issue("DI_EXPENSES_EXCEED_INCOME", "Employment expenses are more than the income they relate to."))
    return issues, {"non_savings": ns, "savings": sv, "dividends": dv, "tax_paid": paid, "prop_income": pi, "prop_expenses": pe, "cgt_gains": cg, "cgt_gains_res": cg_res, "cgt_gains_early": cg_early, "cgt_gains_badr": cg_badr, "cgt_badr_earlier": cg_badr_prev, "cgt_losses": cl, "cgt_losses_bf": cl_bf,
                    "child_benefit": cb,"gift_aid_net": ga, "pension_net": pn,
                    "se_turnover": se_t, "se_expenses": se_e, "student_loan_paye": sl}