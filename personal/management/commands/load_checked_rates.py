"""Adds tax rate rows that were read from gov.uk pages. Every row is saved NOT confirmed, so nothing uses it until an Admin
checks it on the Tax rates screen and confirms it. Rows that already exist are left alone."""
from django.core.management.base import BaseCommand

from personal.models import RuleSet
from personal.rule_schema import clean

IT = "https://www.gov.uk/government/publications/rates-and-allowances-income-tax/income-tax-rates-and-allowances-current-and-past"
SCOT = "https://www.gov.uk/scottish-income-tax"
NIC26 = "https://www.gov.uk/government/publications/rates-and-allowances-national-insurance-contributions/rates-and-allowances-national-insurance-contributions"
OOTLAR21 = "https://assets.publishing.service.gov.uk/media/609278a88fa8f51b8c5320f0/Budget_-_Overview_of_tax_legislation_and_rates__OOTLAR_.pdf"
SL = "https://www.gov.uk/guidance/previous-annual-repayment-thresholds"
HICBC = "https://www.gov.uk/child-benefit-tax-charge"
CGT = "https://www.gov.uk/guidance/capital-gains-tax-rates-and-allowances"

ROWS = [
    # (kind, year, values, source, notes)
    ("income_tax", 2026, {
        "personal_allowance": "12570", "taper_start": "100000", "basic_limit": "37700", "additional_start": "125140",
        "ruk_basic": "0.20", "ruk_higher": "0.40", "ruk_additional": "0.45", "starting_rate_band": "5000",
        "psa_basic": "1000", "psa_higher": "500", "psa_additional": "0",
        "dividend_allowance": "500", "div_ordinary": "0.1075", "div_upper": "0.3575", "div_additional": "0.3935",
        "scottish_bands": [{"name": "starter", "upper": "3967", "rate": "0.19"}, {"name": "basic", "upper": "16956", "rate": "0.20"},
                           {"name": "intermediate", "upper": "31092", "rate": "0.21"}, {"name": "higher", "upper": "62430", "rate": "0.42"},
                           {"name": "advanced", "upper": "125140", "rate": "0.45"}, {"name": "top", "upper": None, "rate": "0.48"}]},
     IT + " and " + SCOT,
     "Read from gov.uk on 5-6 Dec 2026. Check: personal savings allowance (1,000 / 500 / 0) is NOT stated on those pages.\n"
     "Scottish limits were converted from the gov.uk table (which counts the 12,570 allowance) by taking off 12,570, "
     "the same way as the 2025-26 row; the top two limits follow the 2025-26 row's convention."),
    ("nic", 2026, {"class4_lower": "12570", "class4_upper": "50270", "class4_main_rate": "0.06", "class4_upper_rate": "0.02",
                   "class2_weekly": "3.65", "class2_small_profits": "7105", "class2_compulsory": False},
     NIC26, "Read from gov.uk on 5-6 Dec 2026. Check: the page does not say whether Class 2 is compulsory; set to No as in 2025-26."),
    ("blind_allowance", 2026, {"amount": "3250"}, IT, "Read from gov.uk on 5-6 Dec 2026."),
    ("hicbc", 2026, {"threshold": "60000", "per_step": "200"}, HICBC,
     "gov.uk says the 60,000 threshold and 1% per 200 apply to tax years starting from 2024-25."),
    ("cgt", 2026, {"exempt": "3000", "lower": "0.18", "higher": "0.24"}, CGT,
     "Read from gov.uk on 5-6 Dec 2026: 18% and 24% for individuals. Business Asset Disposal Relief and Investors' Relief are not handled."),
    ("nic", 2021, {"class4_lower": "9568", "class4_upper": "50270", "class4_main_rate": "0.09", "class4_upper_rate": "0.02",
                   "class2_weekly": "3.05", "class2_small_profits": "6515", "class2_compulsory": True},
     OOTLAR21, "Read from the March 2021 Budget annex. Check: that page does not say Class 2 was compulsory; the app treats it as compulsory before 2024-25."),
    ("blind_allowance", 2021, {"amount": "2520"}, OOTLAR21, "Read from the March 2021 Budget annex."),
    ("hicbc", 2021, {"threshold": "50000", "per_step": "100"}, HICBC,
     "gov.uk says: for 2023-24 or earlier the threshold was 50,000 and the charge was 1% per 100 over it."),
    ("hicbc", 2022, {"threshold": "50000", "per_step": "100"}, HICBC,
     "gov.uk says: for 2023-24 or earlier the threshold was 50,000 and the charge was 1% per 100 over it."),
    ("student_loan", 2021, {"plan1": "19895", "plan2": "27295", "plan4": "25000", "postgraduate": "21000"}, SL, "Read from gov.uk, previous annual repayment thresholds."),
    ("student_loan", 2022, {"plan1": "20195", "plan2": "27295", "plan4": "25375", "postgraduate": "21000"}, SL, "Read from gov.uk, previous annual repayment thresholds."),
]


class Command(BaseCommand):
    help = "Adds rate rows read from gov.uk (not confirmed). Existing rows are not changed."

    def handle(self, *args, **opts):
        added = skipped = 0
        for kind, year, values, source, notes in ROWS:
            if RuleSet.objects.filter(kind=kind, start_year=year).exists():
                skipped += 1
                continue
            RuleSet.objects.create(kind=kind, start_year=year, values=clean(kind, values), source=source, notes=notes,
                                   confirmed=False, updated_by="load_checked_rates")
            added += 1
        self.stdout.write(f"{added} rate rows added (not confirmed), {skipped} already there and left alone.")