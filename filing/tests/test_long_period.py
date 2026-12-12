from django.core.management import call_command
from django.test import TestCase


class LongPeriodTests(TestCase):
    def setUp(self):
        call_command("seed_chart", verbosity=0)
        r = self.client.post("/api/v1/companies", {
            "name": "L Ltd", "number": "12345678", "utr": "1234567890", "registered_address": "x",
            "incorporation_date": "2024-12-08", "directors": ["A"], "standard": "FRS105",
            "associated_companies": 0}, content_type="application/json")
        self.cid = r.json()["id"]
        r = self.client.post(f"/api/v1/companies/{self.cid}/periods",
                             {"start": "2024-12-08", "end": "2025-12-31", "is_first_period": True},
                             content_type="application/json")
        self.pid = r.json()["id"]
        self.client.put(f"/api/v1/periods/{self.pid}/trial-balance",
                        {"lines": [{"code": "1200", "debit": "100000"}, {"code": "4000", "credit": "100000"}]},
                        content_type="application/json")

    def compute(self, body):
        return self.client.post(f"/api/v1/periods/{self.pid}/tax-computation", body, content_type="application/json")

    def test_simple_long_period_is_split_by_days(self):
        r = self.compute({})
        self.assertEqual(r.status_code, 200, r.content)
        comps = r.json()["computations"]
        self.assertEqual(len(comps), 2)
        self.assertEqual(comps[0]["taxable_profits"], "93830.33")
        self.assertEqual(comps[1]["taxable_profits"], "6169.67")

    def test_capital_allowances_in_a_long_period_are_blocked(self):
        r = self.compute({"capital_allowances": "1000"})
        self.assertEqual(r.status_code, 422)
        self.assertIn("longer than 12 months", r.json()["detail"])

    def test_losses_in_a_long_period_are_blocked(self):
        r = self.compute({"losses_brought_forward": "500"})
        self.assertEqual(r.status_code, 422)
        self.assertIn("longer than 12 months", r.json()["detail"])

    def test_exempt_distributions_in_a_long_period_are_blocked(self):
        r = self.compute({"exempt_distributions": "100"})
        self.assertEqual(r.status_code, 422)

    def test_twelve_month_period_still_allows_capital_allowances(self):
        r = self.client.post("/api/v1/companies", {
            "name": "M Ltd", "number": "87654321", "utr": "1234567891", "registered_address": "x",
            "incorporation_date": "2025-12-01", "directors": ["A"], "standard": "FRS105",
            "associated_companies": 0}, content_type="application/json")
        r = self.client.post(f"/api/v1/companies/{r.json()['id']}/periods",
                             {"start": "2026-01-01", "end": "2026-12-31", "is_first_period": True},
                             content_type="application/json")
        pid = r.json()["id"]
        self.client.put(f"/api/v1/periods/{pid}/trial-balance",
                        {"lines": [{"code": "1200", "debit": "100000"}, {"code": "4000", "credit": "100000"}]},
                        content_type="application/json")
        r = self.client.post(f"/api/v1/periods/{pid}/tax-computation", {"capital_allowances": "1000"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
