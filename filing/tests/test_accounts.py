from django.test import TestCase
from filing.management.commands.seed_chart import Command


class AccountsTests(TestCase):
    def setUp(self):
        Command().handle()
        r = self.client.post("/api/v1/companies", {"name": "A Ltd", "number": "12345678", "utr": "1234567890",
            "registered_address": "x", "incorporation_date": "2020-01-01", "directors": ["D"], "standard": "FRS105"},
            content_type="application/json")
        self.cid = r.json()["id"]
        self.pid = self.client.post(f"/api/v1/companies/{self.cid}/periods",
            {"start": "2024-04-01", "end": "2025-03-31", "is_first_period": True}, content_type="application/json").json()["id"]

    def put(self, lines):
        self.client.put(f"/api/v1/periods/{self.pid}/trial-balance", {"lines": lines}, content_type="application/json")

    def get(self):
        return self.client.get(f"/api/v1/periods/{self.pid}/accounts")

    def test_profit_and_balance_sheet(self):
        # Sales 100,000 + interest 100 - wages 30,000 - depreciation 2,000 - entertaining 500 = profit 67,600
        # debits 10,000 + 20,000 + 42,700 + 30,000 + 2,000 + 500 = 105,200 = credits 5,000 + 100 + 100,000 + 100
        self.put([
            {"code": "1000", "debit": "10000"}, {"code": "1100", "debit": "20000"}, {"code": "1200", "debit": "42700"},
            {"code": "2000", "credit": "5000"}, {"code": "3000", "credit": "100"},
            {"code": "4000", "credit": "100000"}, {"code": "6000", "debit": "30000"},
            {"code": "6100", "debit": "2000"}, {"code": "6200", "debit": "500"}, {"code": "7000", "credit": "100"},
        ])
        r = self.get()
        self.assertEqual(r.status_code, 200, r.content)
        j = r.json()
        pl = {x["key"]: x["amount"] for x in j["pl"]}
        bs = {x["key"]: x["amount"] for x in j["bs"]}
        self.assertEqual(pl["turnover"], "100000.00")
        self.assertEqual(pl["other_income"], "100.00")
        self.assertEqual(pl["staff_costs"], "30000.00")
        self.assertEqual(pl["depreciation"], "2000.00")
        self.assertEqual(pl["other_charges"], "500.00")
        self.assertEqual(j["totals"]["profit"], "67600.00")
        self.assertEqual(bs["fixed_assets"], "10000.00")
        self.assertEqual(bs["current_assets"], "62700.00")
        self.assertEqual(bs["creditors_within_1yr"], "5000.00")
        self.assertEqual(j["totals"]["net_current_assets"], "57700.00")
        self.assertEqual(j["totals"]["total_assets_less_current_liabilities"], "67700.00")
        self.assertEqual(j["totals"]["net_assets"], "67700.00")
        self.assertEqual(j["totals"]["capital_and_reserves"], "67700.00")   # 100 + 67,600
        self.assertTrue(any("No comparative" in f for f in j["flags"]))

    def test_missing_heading_blocks(self):
        from filing.models import Account
        Account.objects.filter(code="6200").update(heading_frs105="")
        self.put([{"code": "1200", "debit": "500"}, {"code": "6200", "debit": "0"}, {"code": "3000", "credit": "500"}])
        r = self.get()
        self.assertEqual(r.status_code, 422)
        self.assertIn("no FRS 105 heading", r.json()["detail"])

    def test_frs102_blocked(self):
        from filing.models import Period
        Period.objects.filter(pk=self.pid).update(standard="FRS102_1A")
        self.put([{"code": "1200", "debit": "500"}, {"code": "3000", "credit": "500"}])
        r = self.get()
        self.assertEqual(r.status_code, 422)
        self.assertIn("FRS 102", r.json()["detail"])

    def test_comparatives(self):
        # prior_year is debit-positive: bank 500, share capital -500
        self.put([{"code": "1200", "debit": "500", "prior_year": "500"},
                  {"code": "3000", "credit": "500", "prior_year": "-500"}])
        j = self.get().json()
        bs = {x["key"]: x for x in j["bs"]}
        self.assertEqual(bs["current_assets"]["amount"], "500.00")
        self.assertEqual(bs["current_assets"]["prior"], "500.00")
        self.assertEqual(bs["capital_reserves"]["prior"], "500.00")
        self.assertEqual(j["prior_totals"]["net_assets"], "500.00")