from django.core.management.base import BaseCommand
from filing.models import Account

# Minimal starter chart. The full chart (headings, iXBRL tags, tax flags) comes from the rules table.
CHART = [
    ("1000", "Plant and machinery", "fixed_assets", True, "capital", "fixed_assets"),
    ("1100", "Trade debtors", "current_assets", True, "", "current_assets"),
    ("1200", "Bank current account", "current_assets", True, "", "current_assets"),
    ("2000", "Trade creditors", "creditors_1yr", True, "", "creditors_within_1yr"),
    ("2100", "Directors' loan account", "creditors_1yr", True, "", "creditors_within_1yr"),
    ("3000", "Share capital", "capital_reserves", True, "", "capital_reserves"),
    ("3100", "Retained earnings", "capital_reserves", True, "", "capital_reserves"),
    ("4000", "Sales", "turnover", False, "allowable", "turnover"),
    ("5000", "Cost of sales", "cost_of_sales", False, "allowable", "raw_materials"),
    ("6000", "Wages and salaries", "admin_expenses", False, "allowable", "staff_costs"),
    ("6100", "Depreciation", "admin_expenses", False, "depreciation", "depreciation"),
    ("6200", "Client entertaining", "admin_expenses", False, "disallowable", "other_charges"),
    ("7000", "Bank interest received", "other_income", False, "allowable", "other_income"),
]


class Command(BaseCommand):
    help = "Load the starter chart of accounts"

    def handle(self, *a, **kw):
        for code, name, group, bs, flag, heading in CHART:
            Account.objects.update_or_create(code=code, defaults=dict(
                name=name, group=group, is_balance_sheet=bs, tax_flag=flag, heading_frs105=heading))
        self.stdout.write(f"{len(CHART)} accounts loaded")