"""Versioned tax rules by tax year (RT.1-RT.4). The rates live in the database (table RuleSet), never in the calculation.
An Admin edits them on the Tax rates screen. A year that has no confirmed row is blocked, never guessed.

Only ENACTED rows. Years not listed are blocked, not guessed.
Verified on gov.uk 28 Nov 2026 (rates-and-allowances-income-tax, Scottish income tax 2025-26):
  personal allowance, bands, rates, starting rate band, dividend allowance and rates, Scottish bands.
NOT seen on those pages, entered from general knowledge and flagged for review:
  personal savings allowance (1,000 / 500 / 0).
"""
from dataclasses import dataclass
from decimal import Decimal as D

SRC = "https://www.gov.uk/government/publications/rates-and-allowances-income-tax/income-tax-rates-and-allowances-current-and-past"


@dataclass(frozen=True)
class YearRules:
    start_year: int
    personal_allowance: D
    taper_start: D                 # adjusted net income above which PA reduces by £1 per £2
    basic_limit: D                 # top of basic rate band (taxable income)
    additional_start: D            # additional rate applies to taxable income above this
    ruk_rates: tuple               # (basic, higher, additional) for non-savings and savings
    starting_rate_band: D
    psa: tuple                     # (basic, higher, additional) personal savings allowance
    dividend_allowance: D
    dividend_rates: tuple          # (ordinary, upper, additional)
    scottish_bands: tuple          # ((name, upper limit of taxable income or None, rate), ...)
    source: str = SRC
    status: str = "enacted"
    review_notes: tuple = ("PSA amounts not confirmed on the gov.uk rates page; confirm before release.",)

    @property
    def label(self):
        return f"{self.start_year}-{str(self.start_year + 1)[2:]}"


class RulesNotLoaded(ValueError):
    pass


@dataclass(frozen=True)
class NicRules:
    start_year: int
    class4_lower: D
    class4_upper: D
    class4_main_rate: D
    class4_upper_rate: D
    class2_weekly: D
    class2_small_profits: D
    class2_compulsory: bool          # False from 6 April 2024: no compulsory Class 2


CLASS2_WEEKS = 52
SL_RATES = {"plan1": D("0.09"), "plan2": D("0.09"), "plan4": D("0.09"), "postgraduate": D("0.06")}

TRADING_ALLOWANCE = D("1000")
POA_MIN = D("1000")           # no payments on account if last year's relevant amount is below this
POA_SOURCE_LIMIT = D("0.80")  # ... or more than 80% was collected at source

MARRIAGE_TRANSFER = D("1260")
MARRIAGE_REDUCTION_RATE = D("0.20")      # tax reduction = 20% x 1,260 = 252
PROPERTY_ALLOWANCE = D("1000")

# 2024-25 is supported only when every disposal was on or after 30 October 2024 (single rate pair 18% / 24%).
CGT_2024_AFTER_30_OCT = {"exempt": D("3000"), "lower": D("0.18"), "higher": D("0.24")}


def _label(y):
    return f"{y}-{str(y + 1)[2:]}"


def _row(kind, year, what):
    from .models import RuleSet
    row = RuleSet.objects.filter(kind=kind, start_year=year).first()
    if row is None:
        return None
    if not row.confirmed:
        raise RulesNotLoaded(f"{what} for {_label(year)} has been entered but not confirmed. "
                             "An Admin must check it against the source and confirm it on the Tax rates screen, so this case is blocked.")
    return row


def rules_for(start_year):
    row = _row("income_tax", start_year, "Income tax rules")
    if row is None:
        raise RulesNotLoaded(
            f"Rules for tax year {start_year}-{str(start_year + 1)[2:]} are not loaded yet. "
            "The return is blocked rather than calculated with another year's rates.")
    from .rule_schema import build
    return build("income_tax", start_year, row)


def nic_rules_for(start_year):
    row = _row("nic", start_year, "National Insurance rules")
    if row is None:
        raise RulesNotLoaded(f"National Insurance rules for {start_year}-{str(start_year + 1)[2:]} are not loaded yet.")
    from .rule_schema import build
    return build("nic", start_year, row)


def student_loan_for(start_year):
    row = _row("student_loan", start_year, "Student loan thresholds")
    if row is None:
        raise RulesNotLoaded(f"Student loan thresholds for {start_year}-{str(start_year + 1)[2:]} are not loaded yet.")
    from .rule_schema import build
    return build("student_loan", start_year, row)


def blind_allowance_for(start_year):
    row = _row("blind_allowance", start_year, "Blind Person's Allowance")
    if row is None:
        raise RulesNotLoaded(f"Blind Person's Allowance for {start_year}-{str(start_year + 1)[2:]} is not loaded yet.")
    from .rule_schema import build
    return build("blind_allowance", start_year, row)


def hicbc_for(start_year):
    row = _row("hicbc", start_year, "Child Benefit charge rules")
    if row is None:
        raise RulesNotLoaded(f"Child Benefit charge rules for {start_year}-{str(start_year + 1)[2:]} are not loaded yet.")
    from .rule_schema import build
    return build("hicbc", start_year, row)


def cgt_for(start_year, all_after_30_oct=False):
    if start_year == 2024 and all_after_30_oct:
        return CGT_2024_AFTER_30_OCT
    if start_year == 2024:
        raise RulesNotLoaded("Capital Gains Tax for 2024-25 has two rate periods. It is only supported when every disposal was on or after "
                             "30 October 2024: tick that option on the tax year. Otherwise this case is blocked.")
    row = _row("cgt", start_year, "Capital Gains Tax rates")
    if row is None:
        raise RulesNotLoaded(f"Capital Gains Tax for {start_year}-{str(start_year + 1)[2:]} is not supported yet "
                             "(2023-24 rates are not loaded), so this case is blocked.")
    from .rule_schema import build
    return build("cgt", start_year, row)