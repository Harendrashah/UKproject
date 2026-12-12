import datetime as d
from decimal import Decimal as D
from django.test import SimpleTestCase
from filing.bridge import Bridge
from filing.ct600 import Ct600Error, build_ct600
from filing.tax import compute_for_period_of_account as comp


def bridge(adj, losses, taxable):
    return Bridge(D("0"), [], [], D("0"), D("0"), D(adj), D(losses), D("0"), D(taxable))


class Ct600Tests(SimpleTestCase):
    def test_marginal_company(self):
        ch = comp(d.date(2024, 4, 1), d.date(2025, 3, 31), D("100000"), 0, D("0"))
        r = build_ct600(None, bridge("120000", "20000", "100000"), ch, D("300000"))
        b = {x["box"]: x["value"] for x in r["boxes"]}
        self.assertEqual(b[145], "300000.00"); self.assertEqual(b[155], "120000.00")
        self.assertEqual(b[160], "20000.00"); self.assertEqual(b[165], "100000.00")
        self.assertEqual(b[315], "100000.00"); self.assertEqual(b[475], "22750.00")

    def test_two_ct_periods_give_two_returns(self):
        ch = comp(d.date(2024, 4, 1), d.date(2025, 9, 30), D("100000"), 0, D("0"))
        first = build_ct600(None, bridge("100000", "0", "100000"), ch, D("1"), None, 0)
        second = build_ct600(None, bridge("100000", "0", "100000"), ch, D("1"), None, 1)
        self.assertEqual((first["index"], first["count"], second["index"]), (0, 2, 1))
        self.assertNotEqual(first["period"], second["period"])
        with self.assertRaises(Ct600Error):   # losses cannot be shared between the two periods yet
            build_ct600(None, bridge("100000", "500", "99500"), ch, D("1"))

    def test_loss_shows_zero(self):
        ch = comp(d.date(2024, 4, 1), d.date(2025, 3, 31), D("0"), 0, D("0"))
        r = build_ct600(None, bridge("-5000", "0", "0"), ch, D("10000"))
        b = {x["box"]: x["value"] for x in r["boxes"]}
        self.assertEqual(b[155], "0.00"); self.assertEqual(b[475], "0.00")

    def test_marginal_relief_boxes(self):
        ch = comp(d.date(2024, 4, 1), d.date(2025, 3, 31), D("100000"), 0, D("0"))
        r = build_ct600(None, bridge("100000", "0", "100000"), ch, D("1"))
        b = {x["box"]: x["value"] for x in r["boxes"]}
        self.assertEqual(b[329], "Yes"); self.assertEqual(b[330], "2024"); self.assertEqual(b[340], "25")
        self.assertEqual(b[430], "25000.00"); self.assertEqual(b[435], "2250.00")
        self.assertEqual(b[440], "22750.00"); self.assertEqual(b[475], "22750.00")

    def test_two_financial_year_rows(self):
        ch = comp(d.date(2024, 7, 1), d.date(2025, 6, 30), D("400000"), 0, D("0"))
        r = build_ct600(None, bridge("400000", "0", "400000"), ch, D("1"))
        b = [(x["box"], x["value"]) for x in r["boxes"]]
        self.assertIn((330, "2024"), b); self.assertIn((380, "2025"), b)
        self.assertIn((345, "75068.49"), b); self.assertIn((395, "24931.51"), b)
        self.assertIn((430, "100000.00"), b)