"""Versioned income tax rules by tax year (RT.1-RT.4). Rates live here, never in the calculation.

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


COMMON = dict(
    personal_allowance=D("12570"), taper_start=D("100000"), basic_limit=D("37700"), additional_start=D("125140"),
    ruk_rates=(D("0.20"), D("0.40"), D("0.45")), starting_rate_band=D("5000"),
    psa=(D("1000"), D("500"), D("0")), dividend_rates=(D("0.0875"), D("0.3375"), D("0.3935")),
)

RULES = {
    2023: YearRules(start_year=2023, dividend_allowance=D("1000"), scottish_bands=(
        ("starter", D("2162"), D("0.19")), ("basic", D("13118"), D("0.20")), ("intermediate", D("31092"), D("0.21")),
        ("higher", D("125140"), D("0.42")), ("top", None, D("0.47"))), **COMMON),
    2024: YearRules(start_year=2024, dividend_allowance=D("500"), scottish_bands=(
        ("starter", D("2306"), D("0.19")), ("basic", D("13991"), D("0.20")), ("intermediate", D("31092"), D("0.21")),
        ("higher", D("62430"), D("0.42")), ("advanced", D("125140"), D("0.45")), ("top", None, D("0.48"))), **COMMON),
    2025: YearRules(start_year=2025, dividend_allowance=D("500"), scottish_bands=(
        ("starter", D("2827"), D("0.19")), ("basic", D("14921"), D("0.20")), ("intermediate", D("31092"), D("0.21")),
        ("higher", D("62430"), D("0.42")), ("advanced", D("125140"), D("0.45")), ("top", None, D("0.48"))), **COMMON),
}


class RulesNotLoaded(ValueError):
    pass


def rules_for(start_year):
    try:
        return RULES[start_year]
    except KeyError:
        raise RulesNotLoaded(
            f"Rules for tax year {start_year}-{str(start_year + 1)[2:]} are not loaded yet. "
            "The return is blocked rather than calculated with another year's rates.")


# ---- National Insurance, student loan, trading allowance, payments on account ----
# Verified on gov.uk 28 Nov 2026: NIC rates and allowances publication (Class 2 rate, small profits threshold,
# Class 4 limits and rates) and "previous annual repayment thresholds" (student loan).
# Review items: Class 2 compulsory / voluntary status is not stated on the NIC page.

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


NIC_RULES = {
    2023: NicRules(2023, D("12570"), D("50270"), D("0.09"), D("0.02"), D("3.45"), D("6725"), True),
    2024: NicRules(2024, D("12570"), D("50270"), D("0.06"), D("0.02"), D("3.45"), D("6725"), False),
    2025: NicRules(2025, D("12570"), D("50270"), D("0.06"), D("0.02"), D("3.50"), D("6845"), False),
}
CLASS2_WEEKS = 52

STUDENT_LOAN = {   # tax year start -> annual thresholds; rate 9% (plans) and 6% (postgraduate)
    2023: {"plan1": D("22015"), "plan2": D("27295"), "plan4": D("27660"), "postgraduate": D("21000")},
    2024: {"plan1": D("24990"), "plan2": D("27295"), "plan4": D("31395"), "postgraduate": D("21000")},
    2025: {"plan1": D("26065"), "plan2": D("28470"), "plan4": D("32745"), "postgraduate": D("21000")},
}
SL_RATES = {"plan1": D("0.09"), "plan2": D("0.09"), "plan4": D("0.09"), "postgraduate": D("0.06")}

TRADING_ALLOWANCE = D("1000")
POA_MIN = D("1000")           # no payments on account if last year's relevant amount is below this
POA_SOURCE_LIMIT = D("0.80")  # ... or more than 80% was collected at source


def nic_rules_for(start_year):
    try:
        return NIC_RULES[start_year]
    except KeyError:
        raise RulesNotLoaded(f"National Insurance rules for {start_year}-{str(start_year + 1)[2:]} are not loaded yet.")


def student_loan_for(start_year):
    try:
        return STUDENT_LOAN[start_year]
    except KeyError:
        raise RulesNotLoaded(f"Student loan thresholds for {start_year}-{str(start_year + 1)[2:]} are not loaded yet.")


# ---- Blind Person's Allowance and Marriage Allowance ----
# BPA verified on gov.uk "Income Tax rates and allowances" (28 Nov 2026).
# Marriage Allowance £1,260 / £252 verified on gov.uk Marriage Allowance guide (no tax year named on the page).
BLIND_PERSONS_ALLOWANCE = {2023: D("2870"), 2024: D("3070"), 2025: D("3130")}
MARRIAGE_TRANSFER = D("1260")
MARRIAGE_REDUCTION_RATE = D("0.20")      # tax reduction = 20% x 1,260 = 252


def blind_allowance_for(start_year):
    try:
        return BLIND_PERSONS_ALLOWANCE[start_year]
    except KeyError:
        raise RulesNotLoaded(f"Blind Person's Allowance for {start_year}-{str(start_year + 1)[2:]} is not loaded yet.")


# ---- High Income Child Benefit Charge (HICBC) ----
# Verified on gov.uk "High Income Child Benefit Charge" (29 Nov 2026): threshold £50,000 and 1% per £100 up to 2023-24;
# £60,000 and 1% per £200 from 2024-25 (100% at £80,000). Uses adjusted net income.
HICBC = {2023: (D("50000"), D("100")), 2024: (D("60000"), D("200")), 2025: (D("60000"), D("200"))}


def hicbc_for(start_year):
    try:
        return HICBC[start_year]
    except KeyError:
        raise RulesNotLoaded(f"Child Benefit charge rules for {start_year}-{str(start_year + 1)[2:]} are not loaded yet.")
# ---- Capital Gains Tax ----
# Verified on gov.uk "Capital Gains Tax rates and allowances" (29 Nov 2026): annual exempt amount £6,000 (2023-24), £3,000 (2024-25, 2025-26);
# 2025-26 rates 18% and 24% on all assets (residential property no longer separate since 30 Oct 2024).
# 2025-26 is fully loaded. 2024-25 is supported only when every disposal was on or after 30 October 2024.
# 2023-24 rates were not on the page, so it is blocked.
CGT = {2025: {"exempt": D("3000"), "lower": D("0.18"), "higher": D("0.24")}}
CGT_2024_AFTER_30_OCT = {"exempt": D("3000"), "lower": D("0.18"), "higher": D("0.24")}


def cgt_for(start_year, all_after_30_oct=False):
    if start_year == 2024 and all_after_30_oct:
        return CGT_2024_AFTER_30_OCT
    if start_year == 2024:
        raise RulesNotLoaded("Capital Gains Tax for 2024-25 has two rate periods. It is only supported when every disposal was on or after "
                             "30 October 2024: tick that option on the tax year. Otherwise this case is blocked.")
    try:
        return CGT[start_year]
    except KeyError:
        raise RulesNotLoaded(f"Capital Gains Tax for {start_year}-{str(start_year + 1)[2:]} is not supported yet "
                             "(2023-24 rates are not loaded), so this case is blocked.")
# ---- Property income ----
# Verified on gov.uk "Tax-free allowances on property and trading income" (29 Nov 2026): £1,000 property allowance,
# separate from the trading allowance; partial relief cannot create a loss. No change to the amount is announced on that page.
PROPERTY_ALLOWANCE = D("1000")