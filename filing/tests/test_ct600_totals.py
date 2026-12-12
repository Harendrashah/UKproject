import datetime as d
from decimal import Decimal as D
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from filing.bridge import Bridge
from filing.ct600 import Ct600Error, build_ct600, build_totals
from filing.tax import compute_for_period_of_account as comp


def bridge(adj, losses, taxable):
    return Bridge(D("0"), [], [], D("0"), D("0"), D(adj), D(losses), D("0"), D(taxable))


def boxes_of(entries):
    ch = comp(d.date(2024, 4, 1), d.date(2025, 3, 31), D("100000"), 0, D("0"))
    r = build_ct600(None, bridge("100000", "0", "100000"), ch, D("1"), entries)
    return {x["box"]: x["value"] for x in r["boxes"]}, r


class TotalsTests(SimpleTestCase):
    def test_nothing_typed_totals_follow_box_440(self):
        b, _ = boxes_of({})
        for box in (470, 500):
            self.assertEqual(b[box], "0.00")
        for box in (475, 510, 525, 528):
            self.assertEqual(b[box], "22750.00")

    def test_reliefs_and_other_taxes(self):
        b, _ = boxes_of({"450": "1000", "480": "250.50", "490": "100", "515": "50"})
        self.assertEqual(b[470], "1000.00")
        self.assertEqual(b[475], "21750.00")
        self.assertEqual(b[500], "100.00")
        self.assertEqual(b[510], "22100.50")
        self.assertEqual(b[525], "22050.50")
        self.assertEqual(b[528], "22050.50")

    def test_coronavirus_overpayment_and_restitution(self):
        b, _ = boxes_of({"471": "300", "472": "100", "527": "10"})
        self.assertEqual(b[526], "200.00")
        self.assertEqual(b[528], "22960.00")

    def test_relief_cannot_take_tax_below_zero(self):
        b, _ = boxes_of({"450": "99999"})
        self.assertEqual(b[475], "0.00")

    def test_negative_total_is_not_guessed(self):
        out, notes = build_totals({"515": "999999"}, D("100"))
        self.assertNotIn(525, [x[0] for x in out])
        self.assertNotIn(528, [x[0] for x in out])
        self.assertTrue(notes)

    def test_text_in_an_amount_box_blocks(self):
        with self.assertRaises(Ct600Error):
            build_totals({"480": "abc"}, D("100"))

    def test_flag_mentions_totals(self):
        _, r = boxes_of({})
        self.assertTrue(any("Boxes 470 to 528" in f for f in r["flags"]))


class Ct600TurnoverAPITests(TestCase):
    def test_turnover_comes_from_the_turnover_heading_of_the_full_chart(self):
        call_command("seed_full_chart", verbosity=0)
        r = self.client.post("/api/v1/companies", {
            "name": "T Ltd", "number": "12345678", "utr": "1234567890", "registered_address": "x",
            "incorporation_date": "2024-01-01", "directors": ["A"], "standard": "FRS105",
            "associated_companies": 0}, content_type="application/json")
        cid = r.json()["id"]
        r = self.client.post(f"/api/v1/companies/{cid}/periods",
                             {"start": "2025-04-01", "end": "2026-03-31", "is_first_period": True},
                             content_type="application/json")
        pid = r.json()["id"]
        lines = [{"code": "B076", "debit": "80000"}, {"code": "P001", "credit": "50000"},
                 {"code": "P002", "credit": "30000"}]
        self.client.put(f"/api/v1/periods/{pid}/trial-balance", {"lines": lines}, content_type="application/json")
        r = self.client.post(f"/api/v1/periods/{pid}/tax-computation", {}, content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        b = {x["box"]: x["value"] for x in r.json()["ct600"]["boxes"]}
        self.assertEqual(b[145], "80000.00")