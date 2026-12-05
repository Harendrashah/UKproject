from django.test import TestCase

from filing.accounts import BS_HEADINGS, PL_HEADINGS
from filing.chart_full import CHART
from filing.management.commands.seed_chart import Command as SeedStarter
from filing.management.commands.seed_full_chart import Command as SeedFull
from filing.models import Account, Company, TrialBalance, TrialBalanceLine, Period


def code_of(name, section=None):
    found = [c for c in CHART if c[1] == name and (section is None or c[2] == section)]
    assert len(found) == 1, (name, section, found)
    return found[0][0]


class ChartDataTests(TestCase):
    def test_codes_are_unique_and_headings_are_known(self):
        self.assertEqual(len({c[0] for c in CHART}), len(CHART))
        pl_keys, bs_keys = {h[0] for h in PL_HEADINGS}, {h[0] for h in BS_HEADINGS}
        for code, name, section, heading, flag, is_bs in CHART:
            self.assertIn(heading, bs_keys if is_bs else pl_keys, (code, name, heading))
            self.assertTrue(section, code)

    def test_tax_flags_on_known_lines(self):
        flags = {c[1]: c[4] for c in CHART if not c[5]}
        self.assertEqual(flags["Entertaining"], "disallowable")
        self.assertEqual(flags["Depreciation"], "depreciation")
        self.assertEqual(flags["Corporation tax"], "disallowable")
        self.assertEqual(flags["Wages and salaries"], "")

    def test_no_tax_flag_on_balance_sheet_lines(self):
        self.assertTrue(all(c[4] == "" for c in CHART if c[5]))


class SeedTests(TestCase):
    def test_seed_is_repeatable_and_ordered(self):
        SeedFull().handle(); SeedFull().handle()
        self.assertEqual(Account.objects.filter(code__startswith="P").count() + Account.objects.filter(code__startswith="B").count(), len(CHART))
        rows = self.client.get("/api/v1/accounts").json()
        self.assertEqual(rows[0]["code"], "P001")
        self.assertEqual(rows[0]["section"], "Turnover")
        self.assertEqual(rows[0]["heading"], "turnover")
        self.assertEqual([r["position"] for r in rows], sorted(r["position"] for r in rows))

    def test_starter_accounts_removed_only_when_unused(self):
        SeedStarter().handle()
        c = Company.objects.create(name="A", number="12345678", utr="1234567890", registered_address="x",
                                   incorporation_date="2020-01-01", directors=["D"], standard="FRS105")
        p = Period.objects.create(company=c, start="2024-04-01", end="2025-03-31", standard="FRS105")
        tb = TrialBalance.objects.create(period=p, version=1)
        TrialBalanceLine.objects.create(trial_balance=tb, code="1200", debit=5)
        SeedFull().handle()
        self.assertTrue(Account.objects.filter(code="1200").exists())     # used, so kept
        self.assertFalse(Account.objects.filter(code="1000").exists())    # unused, so removed


class FullChartAccountsTests(TestCase):
    def test_accounts_from_full_chart(self):
        SeedFull().handle()
        c = self.client.post("/api/v1/companies", {"name": "A Ltd", "number": "12345678", "utr": "1234567890",
            "registered_address": "x", "incorporation_date": "2020-01-01", "directors": ["D"], "standard": "FRS105"},
            content_type="application/json").json()
        pid = self.client.post(f"/api/v1/companies/{c['id']}/periods", {"start": "2024-04-01", "end": "2025-03-31",
            "is_first_period": True}, content_type="application/json").json()["id"]
        lines = [
            {"code": code_of("Cost - b/fwd", "Plant & machinery"), "debit": "5000"},
            {"code": code_of("Trade debtors"), "debit": "20000"},
            {"code": code_of("Cash at bank and in hand"), "debit": "30000"},
            {"code": code_of("Trade creditors", "Creditors less than 1 year"), "credit": "12000"},
            {"code": code_of("Directors' loans", "Creditors less than 1 year"), "credit": "8000"},
            {"code": code_of("Brought forward", "Share capital"), "credit": "100"},
            {"code": code_of("Brought forward", "Profit and loss account"), "credit": "6350"},
            {"code": code_of("Sales"), "credit": "80000"},
            {"code": code_of("Purchases"), "debit": "30000"},
            {"code": code_of("Wages and salaries"), "debit": "20000"},
            {"code": code_of("Depreciation", "Administrative expenses - General"), "debit": "1000"},
            {"code": code_of("Entertaining"), "debit": "500"},
            {"code": code_of("Interest receivable"), "credit": "50"},
        ]
        self.client.put(f"/api/v1/periods/{pid}/trial-balance", {"lines": lines}, content_type="application/json")
        r = self.client.get(f"/api/v1/periods/{pid}/accounts")
        self.assertEqual(r.status_code, 200, r.content)
        j = r.json()
        pl = {x["key"]: x["amount"] for x in j["pl"]}
        self.assertEqual(pl["turnover"], "80000.00")
        self.assertEqual(pl["raw_materials"], "30000.00")
        self.assertEqual(pl["staff_costs"], "20000.00")
        self.assertEqual(pl["depreciation"], "1000.00")
        self.assertEqual(pl["other_charges"], "500.00")
        self.assertEqual(pl["other_income"], "50.00")
        self.assertEqual(j["totals"]["profit"], "28550.00")
        self.assertEqual(j["totals"]["net_assets"], "35000.00")
        self.assertEqual(j["totals"]["capital_and_reserves"], "35000.00")