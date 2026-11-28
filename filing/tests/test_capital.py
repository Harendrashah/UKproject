from datetime import date
from decimal import Decimal as D
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from filing.capital import compute_capital_allowances as cca
from filing.tax import TaxError

FY26 = (date(2026, 4, 1), date(2027, 3, 31))


def pool(r, name):
    return next(p for p in r.pools if p.name == name)


class CapitalTests(SimpleTestCase):
    def test_T08_additions_disposal_wda_pool_carries_forward(self):
        r = cca(*FY26, opening_main=D("10000"),
                additions=[{"date": date(2026, 6, 1), "amount": D("5000"), "pool": "main", "type": "wda_only"}],
                disposals=[{"date": date(2026, 9, 1), "proceeds": D("2000"), "pool": "main", "original_cost": D("3000")}])
        p = pool(r, "main")
        self.assertEqual(p.balance, D("13000"))                  # 10,000 + 5,000 - 2,000
        self.assertEqual(p.allowance, D("1820.00"))              # 14%
        self.assertEqual(p.closing, D("11180.00"))               # opening + additions - disposals - WDA
        self.assertEqual(r.total_allowances, D("1820.00"))

    def test_T08_hybrid_rate_across_april_2026(self):
        # 1 Oct 2025 - 30 Sep 2026: 182 days at 18%, 183 days at 14%, 365-day year
        r = cca(date(2025, 10, 1), date(2026, 9, 30), opening_main=D("10000"))
        p = pool(r, "main")
        self.assertEqual(p.allowance, D("1599.45"))              # 10,000 x (0.18x182 + 0.14x183)/365
        self.assertEqual(p.closing, D("8400.55"))
        self.assertTrue(any("HYBRID_WDA" in f for f in r.flags))

    def test_special_rate_pool_6_percent(self):
        r = cca(*FY26, opening_special=D("10000"))
        self.assertEqual(pool(r, "special").allowance, D("600.00"))

    def test_short_period_scales_wda(self):
        # 1 Apr 2026 - 30 Sep 2026 = 183 days: 10,000 x 14% x 183/365
        r = cca(date(2026, 4, 1), date(2026, 9, 30), opening_main=D("10000"))
        self.assertEqual(pool(r, "main").allowance, D("701.92"))

    def test_aia_full_claim(self):
        r = cca(*FY26, additions=[{"date": date(2026, 5, 1), "amount": D("300000"), "pool": "main", "type": "aia"}])
        self.assertEqual(r.aia_claimed, D("300000"))
        self.assertEqual(r.total_allowances, D("300000.00"))
        self.assertEqual(pool(r, "main").closing, D("0.00"))

    def test_aia_above_limit_flows_to_pool_and_gets_wda(self):
        r = cca(*FY26, additions=[{"date": date(2026, 5, 1), "amount": D("1200000"), "pool": "main", "type": "aia"}])
        self.assertEqual(r.aia_claimed, D("1000000"))
        p = pool(r, "main")
        self.assertEqual(p.additions, D("200000"))
        self.assertEqual(p.allowance, D("28000.00"))             # 14% of 200,000
        self.assertEqual(r.total_allowances, D("1028000.00"))
        self.assertTrue(any("AIA_EXHAUSTED" in f for f in r.flags))

    def test_aia_limit_scales_for_short_period(self):
        r = cca(date(2026, 4, 1), date(2026, 9, 30),
                additions=[{"date": date(2026, 5, 1), "amount": D("600000"), "pool": "main", "type": "aia"}])
        self.assertEqual(r.aia_limit, D("1000000") * 183 / 365)
        self.assertEqual(r.aia_claimed, D("1000000") * 183 / 365)

    def test_aia_needs_override_with_associated_companies(self):
        add = [{"date": date(2026, 5, 1), "amount": D("1"), "pool": "main", "type": "aia"}]
        with self.assertRaises(TaxError):
            cca(*FY26, additions=add, associated=1)
        r = cca(*FY26, additions=add, associated=1, aia_limit_override=D("500000"))
        self.assertEqual(r.aia_claimed, D("1"))

    def test_full_expensing_100_percent(self):
        r = cca(*FY26, additions=[{"date": date(2026, 6, 1), "amount": D("50000"), "pool": "main", "type": "full_expensing"}])
        self.assertEqual(r.fya_claimed, D("50000"))
        self.assertEqual(r.total_allowances, D("50000.00"))

    def test_fya_40_remainder_gets_wda(self):
        r = cca(*FY26, additions=[{"date": date(2026, 6, 1), "amount": D("100000"), "pool": "main", "type": "fya_40"}])
        self.assertEqual(r.fya_claimed, D("40000"))
        p = pool(r, "main")
        self.assertEqual(p.allowance, D("8400.00"))              # 14% of the 60,000 remainder
        self.assertEqual(p.closing, D("51600.00"))
        self.assertEqual(r.total_allowances, D("48400.00"))

    def test_T09_proposed_50_percent_fya_not_applied_and_pre_2026_blocked(self):
        # nothing in the table gives 50% to main-pool FYA; and 40% is not available before 1 Jan 2026
        with self.assertRaises(TaxError):
            cca(date(2025, 4, 1), date(2026, 3, 31),
                additions=[{"date": date(2025, 6, 1), "amount": D("1000"), "pool": "main", "type": "fya_40"}])

    def test_balancing_charge(self):
        r = cca(*FY26, opening_main=D("5000"),
                disposals=[{"date": date(2026, 7, 1), "proceeds": D("8000"), "pool": "main", "original_cost": D("9000")}])
        p = pool(r, "main")
        self.assertEqual(p.balancing_charge, D("3000.00"))
        self.assertEqual((p.allowance, p.closing), (D("0.00"), D("0.00")))
        self.assertEqual(r.balancing_charges, D("3000.00"))

    def test_small_pool_written_off(self):
        r = cca(*FY26, opening_main=D("900"))
        p = pool(r, "main")
        self.assertEqual((p.method, p.allowance, p.closing), ("small_pool", D("900.00"), D("0.00")))

    def test_disposal_proceeds_capped_at_cost(self):
        r = cca(*FY26, opening_main=D("10000"),
                disposals=[{"date": date(2026, 7, 1), "proceeds": D("5000"), "pool": "main", "original_cost": D("4000")}])
        self.assertEqual(pool(r, "main").disposals, D("4000"))
        self.assertTrue(any("CHARGEABLE_GAIN" in f for f in r.flags))

    def test_blocks_instead_of_guessing(self):
        bad = [
            dict(additions=[{"date": date(2025, 1, 1), "amount": D("1"), "pool": "main", "type": "aia"}]),      # outside period
            dict(additions=[{"date": date(2026, 5, 1), "amount": D("1"), "pool": "special", "type": "full_expensing"}]),
            dict(additions=[{"date": date(2026, 5, 1), "amount": D("1"), "pool": "main", "type": "magic"}]),
            dict(disposals=[{"date": date(2026, 5, 1), "proceeds": D("1"), "pool": "main", "previously_claimed_fya": True}]),
        ]
        for kw in bad:
            with self.assertRaises(TaxError):
                cca(*FY26, **kw)
        with self.assertRaises(TaxError):   # 18 months
            cca(date(2026, 1, 1), date(2027, 6, 30))
        with self.assertRaises(TaxError):   # floats
            cca(*FY26, opening_main=1000.0)


class CapitalAPITests(TestCase):
    def setUp(self):
        call_command("seed_chart", verbosity=0)
        cid = self.client.post("/api/v1/companies", {
            "name": "T Ltd", "number": "12345678", "utr": "1234567890", "registered_address": "x",
            "incorporation_date": "2024-01-01", "directors": ["A"], "standard": "FRS105"},
            content_type="application/json").json()["id"]
        self.pid = self.client.post(f"/api/v1/companies/{cid}/periods", {
            "start": "2026-04-01", "end": "2027-03-31", "is_first_period": True},
            content_type="application/json").json()["id"]
        self.client.put(f"/api/v1/periods/{self.pid}/trial-balance", {"lines": [
            {"code": "1200", "debit": "60000"}, {"code": "6100", "debit": "10000"},
            {"code": "4000", "credit": "60000"}, {"code": "3000", "credit": "10000"}]},
            content_type="application/json")

    def post(self, body):
        return self.client.post(f"/api/v1/periods/{self.pid}/tax-computation", body, content_type="application/json")

    def test_pool_calculation_feeds_the_bridge(self):
        r = self.post({"capital": {"opening_main": "10000", "additions": [
            {"date": "2026-06-01", "amount": "5000", "pool": "main", "type": "wda_only"}],
            "disposals": [{"date": "2026-09-01", "proceeds": "2000", "pool": "main", "original_cost": "3000"}]}})
        self.assertEqual(r.status_code, 200, r.content)
        j = r.json()
        self.assertEqual(j["capital_allowances_schedule"]["total_allowances"], "1820.00")
        self.assertEqual(j["bridge"]["capital_allowances"], "1820.00")
        self.assertEqual(j["bridge"]["taxable_profit"], "58180.00")   # 50,000 + 10,000 - 1,820
        self.assertEqual(j["total_tax"], "11667.70")
        self.assertFalse(any("CAPITAL_ALLOWANCES_INPUT" in f for f in j["bridge"]["flags"]))

    def test_balancing_charge_increases_taxable_profit(self):
        r = self.post({"capital": {"opening_main": "5000", "disposals": [
            {"date": "2026-07-01", "proceeds": "8000", "pool": "main", "original_cost": "9000"}]}})
        j = r.json()
        self.assertEqual(j["bridge"]["balancing_charges"], "3000.00")
        self.assertEqual(j["bridge"]["taxable_profit"], "63000.00")

    def test_both_inputs_rejected_and_bad_capital_blocked(self):
        self.assertEqual(self.post({"capital": {}, "capital_allowances": "5"}).status_code, 400)
        r = self.post({"capital": {"additions": [{"date": "2026-05-01", "amount": "1", "pool": "main", "type": "magic"}]}})
        self.assertEqual(r.status_code, 422)
