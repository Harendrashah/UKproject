from django.core.management import call_command
from django.test import TestCase


class TwoReturnsTests(TestCase):
    def setUp(self):
        call_command("seed_full_chart", verbosity=0)
        r = self.client.post("/api/v1/companies", {
            "name": "L Ltd", "number": "12345678", "utr": "1234567890", "registered_address": "x",
            "incorporation_date": "2024-12-08", "directors": ["A"], "standard": "FRS105",
            "associated_companies": 0}, content_type="application/json")
        r = self.client.post(f"/api/v1/companies/{r.json()['id']}/periods",
                             {"start": "2024-12-08", "end": "2025-12-31", "is_first_period": True},
                             content_type="application/json")
        self.pid = r.json()["id"]
        self.client.put(f"/api/v1/periods/{self.pid}/trial-balance",
                        {"lines": [{"code": "B076", "debit": "100000"}, {"code": "P001", "credit": "100000"}]},
                        content_type="application/json")

    def compute(self, body=None):
        return self.client.post(f"/api/v1/periods/{self.pid}/tax-computation", body or {}, content_type="application/json")

    def boxes(self, ret):
        return {b["box"]: b["value"] for b in ret["boxes"]}

    def test_two_returns_with_their_own_periods_profit_and_turnover(self):
        j = self.compute().json()
        rets = j["ct600_returns"]
        self.assertEqual(len(rets), 2)
        self.assertEqual((rets[0]["period"]["start"], rets[0]["period"]["end"]), ("2024-12-08", "2025-12-07"))
        self.assertEqual((rets[1]["period"]["start"], rets[1]["period"]["end"]), ("2025-12-08", "2025-12-31"))
        a, b = self.boxes(rets[0]), self.boxes(rets[1])
        self.assertEqual(a[315], "93830.33")
        self.assertEqual(b[315], "6169.67")
        self.assertEqual(a[145], "93830.33")
        self.assertEqual(b[145], "6169.67")
        self.assertEqual(j["ct600"]["index"], 0)
        self.assertTrue(any("CT accounting period 2 of 2" in f for f in rets[1]["flags"]))

    def test_each_return_uses_its_own_hand_entered_boxes(self):
        self.client.put(f"/api/v1/periods/{self.pid}/details", {"ct600_entries": {"480": "100"}, "ct600_entries_2": {"480": "7"}},
                        content_type="application/json")
        d = self.client.get(f"/api/v1/periods/{self.pid}/details").json()
        self.assertEqual(d["ct600_entries"], {"480": "100"})
        self.assertEqual(d["ct600_entries_2"], {"480": "7"})
        rets = self.compute().json()["ct600_returns"]
        a, b = self.boxes(rets[0]), self.boxes(rets[1])
        self.assertEqual(float(a[510]) - float(a[475]), 100.0)
        self.assertEqual(float(b[510]) - float(b[475]), 7.0)

    def test_clearing_one_return_leaves_the_other(self):
        self.client.put(f"/api/v1/periods/{self.pid}/details", {"ct600_entries": {"480": "1"}, "ct600_entries_2": {"480": "2"}},
                        content_type="application/json")
        self.client.put(f"/api/v1/periods/{self.pid}/details", {"ct600_entries_2": {"480": ""}}, content_type="application/json")
        d = self.client.get(f"/api/v1/periods/{self.pid}/details").json()
        self.assertEqual(d["ct600_entries"], {"480": "1"})
        self.assertEqual(d["ct600_entries_2"], {})

    def test_calculated_box_is_refused_for_the_second_return_too(self):
        r = self.client.put(f"/api/v1/periods/{self.pid}/details", {"ct600_entries_2": {"475": "1"}}, content_type="application/json")
        self.assertEqual(r.status_code, 400)

    def test_twelve_month_period_still_gives_one_return(self):
        r = self.client.post("/api/v1/companies", {
            "name": "M Ltd", "number": "87654321", "utr": "1234567891", "registered_address": "x",
            "incorporation_date": "2025-12-01", "directors": ["A"], "standard": "FRS105",
            "associated_companies": 0}, content_type="application/json")
        r = self.client.post(f"/api/v1/companies/{r.json()['id']}/periods",
                             {"start": "2026-01-01", "end": "2026-12-31", "is_first_period": True}, content_type="application/json")
        pid = r.json()["id"]
        self.client.put(f"/api/v1/periods/{pid}/trial-balance",
                        {"lines": [{"code": "B076", "debit": "1000"}, {"code": "P001", "credit": "1000"}]}, content_type="application/json")
        j = self.client.post(f"/api/v1/periods/{pid}/tax-computation", {}, content_type="application/json").json()
        self.assertEqual(len(j["ct600_returns"]), 1)
        self.assertEqual(j["ct600"]["boxes"], j["ct600_returns"][0]["boxes"])
