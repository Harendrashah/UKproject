"""Pure-Python trial balance checks (TB.2, TB.5, TB.6).

No floats anywhere: every amount is a Decimal with 2 places and a single,
central rounding rule. No Django imports, so this can be tested alone and
reused by the tax engine later.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

TWOPLACES = Decimal("0.01")


class AmountError(ValueError):
    pass


def parse_amount(value):
    """Convert user input to an exact 2-dp Decimal. Blank -> 0.00.

    Rejects floats (binary floating point is never used for tax arithmetic),
    NaN/Infinity, and anything with more than 2 decimal places (block, never guess).
    """
    if value is None:
        return Decimal("0.00")
    if isinstance(value, float):
        raise AmountError("floats are not accepted; send amounts as strings")
    if isinstance(value, Decimal):
        d = value
    else:
        text = str(value).strip().replace(",", "")
        if text == "":
            return Decimal("0.00")
        try:
            d = Decimal(text)
        except InvalidOperation:
            raise AmountError(f"'{value}' is not a number")
    if not d.is_finite():
        raise AmountError(f"'{value}' is not a finite number")
    if d != d.quantize(TWOPLACES, rounding=ROUND_HALF_UP):
        raise AmountError(f"'{value}' has more than 2 decimal places")
    return d.quantize(TWOPLACES)


@dataclass
class Issue:
    code: str      # stable machine code, e.g. TB_UNBALANCED
    message: str   # plain-English message shown to the user
    line: int | None = None   # 1-based row number, when tied to a row
    account: str | None = None

    def as_dict(self):
        return {"code": self.code, "message": self.message,
                "line": self.line, "account": self.account}


@dataclass
class TBResult:
    issues: list
    total_debit: Decimal
    total_credit: Decimal

    @property
    def difference(self):
        return self.total_debit - self.total_credit

    @property
    def ok(self):
        return not self.issues


def check_lines(rows, known_codes=None, required_codes=()):
    """Run the TB.6 entry checks.

    rows: iterable of dicts with keys code, debit, credit (raw values).
    known_codes: set of valid chart-of-accounts codes (None = skip check).
    Returns TBResult. Never raises for bad user data; reports Issues instead.
    """
    issues = []
    seen = {}
    total_dr = Decimal("0.00")
    total_cr = Decimal("0.00")

    for i, row in enumerate(rows, start=1):
        code = str(row.get("code") or "").strip()
        if not code:
            issues.append(Issue("TB_MISSING_CODE", "Account code is missing.", i))
            continue
        if code in seen:
            issues.append(Issue(
                "TB_DUPLICATE_CODE",
                f"Account code {code} appears on lines {seen[code]} and {i}.",
                i, code))
        else:
            seen[code] = i
        if known_codes is not None and code not in known_codes:
            issues.append(Issue("TB_UNKNOWN_CODE",
                                f"Account code {code} is not in the chart of accounts.", i, code))
        try:
            dr = parse_amount(row.get("debit"))
            cr = parse_amount(row.get("credit"))
        except AmountError as e:
            issues.append(Issue("TB_BAD_AMOUNT", f"Line {i} ({code}): {e}.", i, code))
            continue
        if dr < 0 or cr < 0:
            issues.append(Issue("TB_NEGATIVE", f"Line {i} ({code}): amounts must not be negative; use the other column.", i, code))
        if dr != 0 and cr != 0:
            issues.append(Issue("TB_BOTH_SIDES", f"Line {i} ({code}): enter either a debit or a credit, not both.", i, code))
        total_dr += dr
        total_cr += cr

    for code in required_codes:
        if code not in seen:
            issues.append(Issue("TB_REQUIRED_MISSING", f"Required account {code} is missing.", None, code))

    if total_dr != total_cr:
        diff = total_dr - total_cr
        issues.append(Issue(
            "TB_UNBALANCED",
            f"Debits £{total_dr:,.2f} and credits £{total_cr:,.2f} differ by £{abs(diff):,.2f}."))
    return TBResult(issues, total_dr, total_cr)


def net_amount(row):
    """Debit-positive net balance of a line."""
    return parse_amount(row.get("debit")) - parse_amount(row.get("credit"))


def opening_balance_issues(brought_forward, last_closing):
    """TB.5: this year's brought-forward balance-sheet lines vs last year's closing.

    Both args: dict {account_code: Decimal net (debit-positive)}.
    Returns list of Issue, one per differing account.
    """
    issues = []
    for code in sorted(set(brought_forward) | set(last_closing)):
        bf = brought_forward.get(code, Decimal("0.00"))
        cl = last_closing.get(code, Decimal("0.00"))
        if bf != cl:
            issues.append(Issue(
                "TB_OPENING_MISMATCH",
                f"Account {code}: brought forward £{bf:,.2f} but last year's closing was £{cl:,.2f} "
                f"(difference £{bf - cl:,.2f}).", None, code))
    return issues
