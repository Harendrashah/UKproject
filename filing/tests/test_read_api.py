from django.core.management import call_command
from django.test import TestCase


class ReadAPITests(TestCase):
    def setUp(self):
        call_command("seed_chart", verbosity=0)
        self.cid = self.client.post("/api/v1/companies", {
            "name": "B Ltd", "number": "12345678", "utr": "1234567890", "registered_address": "x",
            "incorporation_date": "2024-01-01", "directors": ["A"], "standard": "FRS105"},
            content_type="application/json").json()["id"]
        self.pid = self.client.post(f"/api/v1/companies/{self.cid}/periods", {
            "start": "2026-04-01", "end": "2027-03-31", "is_first_period": True},
            content_type="application/json").json()["id"]

    def test_lists(self):
        self.assertEqual(len(self.client.get("/api/v1/companies").json()), 1)
        j = self.client.get(f"/api/v1/companies/{self.cid}/periods").json()
        self.assertEqual(j["company"]["name"], "B Ltd")
        self.assertEqual(len(j["periods"]), 1)
        self.assertGreaterEqual(len(self.client.get("/api/v1/accounts").json()), 13)

    def test_period_detail_with_and_without_tb(self):
        j = self.client.get(f"/api/v1/periods/{self.pid}").json()
        self.assertEqual((j["version"], j["lines"], j["issues"]), (None, [], []))
        self.client.put(f"/api/v1/periods/{self.pid}/trial-balance", {"lines": [
            {"code": "1200", "name": "Bank", "debit": "100"}, {"code": "3000", "credit": "90"}]},
            content_type="application/json")
        j = self.client.get(f"/api/v1/periods/{self.pid}").json()
        self.assertEqual(j["difference"], "10.00")
        self.assertEqual(j["issues"][0]["code"], "TB_UNBALANCED")
        self.assertEqual(len(j["lines"]), 2)
