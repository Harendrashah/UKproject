from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from .checks import Issue, check_lines, net_amount, opening_balance_issues, parse_amount
from .models import Account, Declaration, TrialBalance, TrialBalanceLine

DECLARATION_WORDING = (
    "I declare that the information in this return and any accompanying "
    "accounts and computations is correct and complete to the best of my knowledge."
)  # TODO: replace with the exact wording HMRC / Companies House require


def known_codes():
    return set(Account.objects.values_list("code", flat=True))


def current_tb(period):
    return period.trial_balances.first()



@transaction.atomic
def save_trial_balance(period, rows, source="screen", user=""):
    """Save a new TB version without silently converting invalid amounts."""

    from .checks import AmountError

    last = current_tb(period)

    prepared_rows = []

    for index, row in enumerate(rows, start=1):

        try:
            debit = parse_amount(row.get("debit"))
            credit = parse_amount(row.get("credit"))

            prior_year = None

            if row.get("prior_year") not in (None, ""):
                prior_year = parse_amount(row.get("prior_year"))

        except AmountError as e:
            raise ValueError(
                f"Line {index}: {e}"
            )

        prepared_rows.append(
            TrialBalanceLine(
                code=str(row.get("code", "")).strip(),
                name=row.get("name", "") or "",
                debit=debit,
                credit=credit,
                prior_year=prior_year,
            )
        )

    tb = TrialBalance.objects.create(
        period=period,
        version=(last.version + 1) if last else 1,
        source=source,
        created_by=user
    )

    for line in prepared_rows:
        line.trial_balance = tb

    TrialBalanceLine.objects.bulk_create(prepared_rows)

    period.declarations.filter(
        voided_at__isnull=True
    ).update(
        voided_at=timezone.now()
    )

    period.status = period.Status.DRAFT

    period.save(update_fields=["status"])

    return tb



def _safe(v, none_if_blank=False):
    # Bad values are reported by run_checks; stored as 0 so the draft can still be saved (TB.9).
    if none_if_blank and (v is None or str(v).strip() == ""):
        return None
    try:
        return parse_amount(v)
    except ValueError:
        return Decimal("0.00")


def rows_of(tb):
    return [{"code": l.code, "name": l.name, "debit": l.debit, "credit": l.credit,
             "prior_year": l.prior_year} for l in tb.lines.all()]


def run_checks(period, raw_rows=None):
    """All Proceed pre-conditions. raw_rows lets us validate an unsaved upload exactly as sent."""
    rows = raw_rows if raw_rows is not None else rows_of(current_tb(period))
    result = check_lines(rows, known_codes=known_codes())
    issues = list(result.issues)
    issues += _opening_issues(period, rows)
    return result, issues


def _opening_issues(period, rows):
    if period.is_first_period or period.opening_resolution.strip():
        return []
    prior = period.prior_period
    if prior is None:
        return [Issue("TB_NO_PRIOR", "No prior period is linked. Link last year's period or mark this as the first period.")]
    prior_tb = current_tb(prior)
    if prior_tb is None:
        return [Issue("TB_NO_PRIOR_TB", "The prior period has no trial balance to compare against.")]
    bs = {a.code for a in Account.objects.filter(is_balance_sheet=True)}
    # Closing balances last year vs. this year's prior_year comparative column for balance sheet lines.
    closing = {}
    for r in rows_of(prior_tb):
        if r["code"] in bs:
            closing[r["code"]] = net_amount(r)
    comparatives = {}
    for r in rows:
        if r.get("code") in bs and r.get("prior_year") not in (None, ""):
            comparatives[r["code"]] = parse_amount(r["prior_year"])
    return opening_balance_issues(comparatives, closing)


@transaction.atomic
def proceed(period, name, role):
    result, issues = run_checks(period)
    if issues:
        period.status = period.Status.NEEDS_ATTENTION
        period.save(update_fields=["status"])
        return None, issues
    decl = Declaration.objects.create(
        period=period, trial_balance=current_tb(period), name=name, role=role,
        wording=DECLARATION_WORDING)
    period.status = period.Status.PROCESSING
    period.save(update_fields=["status"])
    return decl, []
