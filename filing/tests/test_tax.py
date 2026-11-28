from datetime import date
from decimal import Decimal as D
from django.test import SimpleTestCase
from filing.tax import (DEFAULT_RULES, RateRule, TaxError, compute_charge,
                        compute_for_period_of_account, split_into_ct_periods)

FY = (date(2025, 4, 1), date(2026, 3, 31))


class ChargeTests(SimpleTestCase):
    def tax(self, ttp, assoc=0, dist="0", period=FY):
        return compute_charge(*period, D(ttp), assoc, D(dist)).tax

    def test_small_rate_up_to_50k(self):
        self.assertEqual(self.tax("50000"), D("9500.00"))      # 19%
        self.assertEqual(self.tax("20000"), D("3800.00"))

    def test_main_rate_from_250k(self):
        self.assertEqual(self.tax("250000"), D("62500.00"))
        self.assertEqual(self.tax("300000"), D("75000.00"))

    def test_marginal_relief_100k(self):
        # 25% x 100,000 = 25,000 less 3/200 x (250,000-100,000) = 2,250 -> 22,750
        c = compute_charge(*FY, D("100000"), 0, D("0"))
        self.assertEqual(c.tax, D("22750.00"))
        self.assertEqual(c.parts[0].marginal_relief, D("2250.00"))
        self.assertEqual(c.parts[0].method, "marginal")

    def test_T07_two_associated_companies(self):
        # limits divide by 3: 16,666.67 / 83,333.33. Profit 50,000 is inside the band.
        c = compute_charge(*FY, D("50000"), 2, D("0"))
        self.assertEqual(c.parts[0].lower, D("50000") / 3)
        # 12,500 - 3/200 x (83,333.33 - 50,000) = 12,500 - 500 = 12,000
        self.assertEqual(c.tax, D("12000.00"))
        self.assertIn("ASSOCIATED_COMPANIES", c.flags[0])
        # and 19% would have been wrong
        self.assertNotEqual(c.tax, D("9500.00"))

    def test_associated_above_upper_is_main_rate(self):
        self.assertEqual(self.tax("90000", assoc=2), D("22500.00"))

    def test_augmented_profits_can_remove_small_rate(self):
        # TTP 40,000 alone would be 19%; with 30,000 distributions A=70,000 -> relief applies
        c = compute_charge(*FY, D("40000"), 0, D("30000"))
        self.assertEqual(c.parts[0].method, "marginal")
        # 10,000 - 0.015 x (250,000-70,000) x 40,000/70,000 = 10,000 - 1,542.857.. = 8,457.14
        self.assertEqual(c.tax, D("8457.14"))

    def test_short_period_scales_limits(self):
        # 6 months 1 Apr - 30 Sep 2025 = 183 days; lower limit 50,000 x 183/365
        c = compute_charge(date(2025, 4, 1), date(2025, 9, 30), D("25000"), 0, D("0"))
        self.assertEqual(c.parts[0].days, 183)
        self.assertEqual(c.parts[0].lower, D("50000") * 183 / 365)
        self.assertEqual(c.tax, D("4750.00"))  # 25,000 is under 25,068.49 -> small rate

    def test_loss_is_nil_return(self):
        c = compute_charge(*FY, D("-5000"), 0, D("0"))
        self.assertEqual(c.tax, D("0.00"))
        self.assertTrue(any("NIL_RETURN" in f for f in c.flags))

    def test_rounding_only_at_the_end(self):
        c = compute_charge(*FY, D("123456.78"), 1, D("0"))
        self.assertEqual(c.tax, c.tax.quantize(D("0.01")))

    def test_pre_april_2023_flat_19(self):
        c = compute_charge(date(2022, 4, 1), date(2023, 3, 31), D("300000"), 0, D("0"))
        self.assertEqual(c.tax, D("57000.00"))  # flat 19%, no marginal relief

    def test_period_straddling_april_2023_splits_by_financial_year(self):
        # 1 Jan - 31 Dec 2023: 90 days in FY2022 (19% flat), 275 days in FY2023
        c = compute_charge(date(2023, 1, 1), date(2023, 12, 31), D("365000"), 0, D("0"))
        self.assertEqual([p.days for p in c.parts], [90, 275])
        self.assertEqual(c.parts[0].tax, D("17100.00"))          # 90,000 x 19%
        self.assertEqual(c.parts[1].tax, D("68750.00"))          # 275,000 x 25% (above upper)
        self.assertEqual(c.tax, D("85850.00"))
        self.assertIn("SPLIT_BY_FINANCIAL_YEAR", " ".join(c.flags))

    def test_T09_unenacted_change_not_applied(self):
        # No row exists for a proposed future change, so FY2027 keeps today's enacted 19%/25%.
        c = compute_charge(date(2027, 4, 1), date(2028, 3, 31), D("10000"), 0, D("0"))
        self.assertEqual(c.tax, D("1900.00"))

    def test_before_first_rule_is_blocked(self):
        with self.assertRaises(TaxError):
            compute_charge(date(2020, 4, 1), date(2021, 3, 31), D("1000"), 0, D("0"))

    def test_new_rate_is_a_new_row_not_a_code_change(self):
        rules = DEFAULT_RULES + (RateRule(date(2027, 4, 1), main_rate=D("0.30"), small_rate=D("0.20"),
                                          lower_limit=D("50000"), upper_limit=D("250000"), mr_fraction=D("0.015")),)
        c = compute_charge(date(2027, 4, 1), date(2028, 3, 31), D("10000"), 0, D("0"), rules)
        self.assertEqual(c.tax, D("2000.00"))

    def test_rejects_float_and_over_12_months(self):
        with self.assertRaises(TaxError):
            compute_charge(*FY, 1000.0, 0, D("0"))
        with self.assertRaises(TaxError):
            compute_charge(date(2025, 4, 1), date(2026, 9, 30), D("1000"), 0, D("0"))


class CTPeriodTests(SimpleTestCase):
    def test_T05_18_month_period_gives_two_returns(self):
        cts = split_into_ct_periods(date(2025, 1, 1), date(2026, 6, 30))
        self.assertEqual(cts, [(date(2025, 1, 1), date(2025, 12, 31)), (date(2026, 1, 1), date(2026, 6, 30))])
        out = compute_for_period_of_account(date(2025, 1, 1), date(2026, 6, 30), D("181000"), 0, D("0"))
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0].taxable_profits + out[1].taxable_profits, D("181000.00"))

    def test_12_month_period_is_single(self):
        self.assertEqual(len(split_into_ct_periods(*FY)), 1)

    def test_over_24_months_blocked(self):
        with self.assertRaises(TaxError):
            split_into_ct_periods(date(2024, 1, 1), date(2026, 3, 31))
