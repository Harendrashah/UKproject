from django.core.management.base import BaseCommand
from filing.models import Account

# Minimal starter chart. The full chart (headings, iXBRL tags, tax flags) comes from the rules table.
CHART = [
    ("1000", "Plant and machinery", "fixed_assets", True, "capital"),
    ("1100", "Trade debtors", "current_assets", True, ""),
    ("1200", "Bank current account", "current_assets", True, ""),
    ("2000", "Trade creditors", "creditors_1yr", True, ""),
    ("2100", "Directors' loan account", "creditors_1yr", True, ""),
    ("3000", "Share capital", "capital_reserves", True, ""),
    ("3100", "Retained earnings", "capital_reserves", True, ""),
    ("4000", "Sales", "turnover", False, "allowable"),
    ("5000", "Cost of sales", "cost_of_sales", False, "allowable"),
    ("6000", "Wages and salaries", "admin_expenses", False, "allowable"),
    ("6100", "Depreciation", "admin_expenses", False, "depreciation"),
    ("6200", "Client entertaining", "admin_expenses", False, "disallowable"),
    ("7000", "Bank interest received", "other_income", False, "allowable"),
]


class Command(BaseCommand):
    help = "Load the starter chart of accounts"

    def handle(self, *a, **kw):
        for code, name, group, bs, flag in CHART:
            Account.objects.update_or_create(code=code, defaults=dict(
                name=name, group=group, is_balance_sheet=bs, tax_flag=flag))
        self.stdout.write(f"{len(CHART)} accounts loaded")
