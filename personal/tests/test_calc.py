from decimal import Decimal as D
from django.test import SimpleTestCase
from personal.calc import CalcError, compute_income_tax as calc
from personal.rules import RulesNotLoaded

Y = 2025


def tax(ns=0, sv=0, dv=0, region="england_ni", paid=0, year=Y):
    return calc(year, region, D(ns), D(sv), D(dv), D(paid))


class IncomeTaxTests(SimpleTestCase):
    def test_S01_employee_paye_only(self):
        r = tax(30000, paid="3486")
        self.assertEqual(r.taxable["non_savings"], D("17430"))
        self.assertEqual(r.total_tax, D("3486"))          # 20% of 17,430
        self.assertEqual(r.balance, D("0.00"))

    def test_higher_rate(self):
        self.assertEqual(tax(60000).total_tax, D("11432"))   # 37,700 x 20% + 9,730 x 40%

    def test_overpaid_and_due(self):
        self.assertEqual(tax(30000, paid=4000).balance, D("-514.00"))
        self.assertEqual(tax(30000, paid=3000).balance, D("486.00"))
        self.assertEqual(tax(30000, paid=4000).as_dict()["balance_type"], "overpaid")

    def test_S08_personal_allowance_taper(self):
        self.assertEqual(tax(100000).total_tax, D("27432"))
        r = tax(110000)
        self.assertEqual(r.personal_allowance["allowed"], D("7570"))     # 12,570 - 5,000
        self.assertEqual(r.total_tax, D("33432"))

    def test_allowance_gone_at_125140_and_additional_rate(self):
        r = tax(125140)
        self.assertEqual(r.personal_allowance["allowed"], D("0"))
        self.assertEqual(r.total_tax, D("42516"))
        self.assertEqual(tax(130000).total_tax, D("44703"))              # + 4,860 x 45%

    def test_S02_dividends_allowance_then_rate(self):
        r = tax(30000, dv=5000)
        # NS 3,486 + (5,000 - 500 allowance) x 8.75%
        self.assertEqual(r.total_tax, D("3879.75"))

    def test_dividends_in_higher_band(self):
        r = tax(50000, dv=10000)   # NS taxable 37,430; dividends 10,000 straddle the 37,700 limit
        # NS: 37,430 x 20% = 7,486. Dividends: 500 allowance (37,430-37,930), then 9,500:
        # 37,930-37,700 is already above the basic limit -> all 9,500 at 33.75%
        self.assertEqual(r.total_tax, D("7486") + D("9500") * D("0.3375"))

    def test_savings_inside_allowance_and_starting_rate(self):
        r = tax(10000, sv=3000)    # PA covers 10,000 + 2,570 of interest; 430 left inside the starting rate band
        self.assertEqual(r.taxable["savings"], D("430"))
        self.assertEqual(r.total_tax, D("0"))

    def test_savings_starting_rate_partly_used_then_psa(self):
        r = tax(15000, sv=4000)    # NS taxable 2,430 -> starting band 2,570; PSA 1,000; 430 at 20%
        self.assertEqual(r.total_tax, D("486") + D("86"))
        bands = {c["band"]: c["amount"] for c in r.charges if c["class"] == "savings"}
        self.assertEqual(bands, {"starting_rate": D("2570"), "personal_savings_allowance": D("1000"), "basic": D("430")})

    def test_higher_rate_taxpayer_psa_is_500(self):
        r = tax(55000, sv=2000)    # higher: 500 at 0%, 1,500 at 40%
        self.assertEqual(r.total_tax, D("9432") + D("600"))

    def test_additional_rate_taxpayer_has_no_psa(self):
        r = tax(200000, sv=1000)
        self.assertNotIn("personal_savings_allowance", [c["band"] for c in r.charges])

    def test_S11_scottish_taxpayer(self):
        r = tax(30000, region="scotland")
        self.assertEqual(r.total_tax, D("3482.82"))   # 2,827x19% + 12,094x20% + 2,509x21%
        self.assertEqual([c["band"] for c in r.charges], ["starter", "basic", "intermediate"])

    def test_scottish_higher_and_top(self):
        # 2025-26: taxable 62,430 is the top of the 42% band
        r = tax(75000, region="scotland")    # taxable 62,430
        by = {c["band"]: c["amount"] for c in r.charges}
        self.assertEqual(by["higher"], D("31338"))      # 62,430 - 31,092
        self.assertNotIn("advanced", by)
        top = tax(300000, region="scotland")
        self.assertIn("top", [c["band"] for c in top.charges])

    def test_scottish_dividends_use_uk_rates(self):
        r = tax(30000, dv=5000, region="scotland")
        self.assertEqual(r.total_tax, D("3482.82") + D("393.75"))

    def test_wales_same_rates_as_england_for_2025_26(self):
        self.assertEqual(tax(60000, region="wales").total_tax, tax(60000).total_tax)

    def test_earlier_year_uses_its_own_rules(self):
        # 2023-24 dividend allowance was £1,000, not £500
        self.assertEqual(tax(30000, dv=5000, year=2023).total_tax, D("3486") + D("4000") * D("0.0875"))

    def test_S13_year_without_rules_is_blocked_not_guessed(self):
        with self.assertRaises(RulesNotLoaded):
            tax(30000, year=2021)

    def test_S19_proposed_change_not_applied(self):
        # no row exists for 2026 so nothing proposed can leak in
        with self.assertRaises(RulesNotLoaded):
            tax(30000, year=2026)

    def test_nil_return(self):
        r = tax(0)
        self.assertEqual((r.total_tax, r.balance), (D("0"), D("0.00")))

    def test_bad_input_blocked(self):
        for bad in (dict(ns=-1), dict(region="mars")):
            with self.assertRaises(CalcError):
                tax(**bad)
        with self.assertRaises(CalcError):
            calc(Y, "england_ni", 30000.0, D(0), D(0))
