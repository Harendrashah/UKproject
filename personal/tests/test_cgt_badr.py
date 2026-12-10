from decimal import Decimal as D
from unittest import mock

from django.test import SimpleTestCase

from personal.calc import CalcError
from personal.other_taxes import cgt
from personal.rule_schema import RuleError, clean


def rules(badr=(D("0.14"), D("1000000"))):
    return {"exempt": D("3000"), "lower": D("0.18"), "higher": D("0.24"), "res": None, "early": None, "badr": badr}


def run(badr_gains, gains="0", income="50000", badr=(D("0.14"), D("1000000"))):
    with mock.patch("personal.other_taxes.R.cgt_for", return_value=rules(badr)):
        return cgt(2025, D(income), D("37700"), D(gains), D("0"), True, D("0"), D("0"), D("0"), D(badr_gains))


class CgtBadrTests(SimpleTestCase):
    def test_relief_gain_is_taxed_at_the_relief_rate_after_the_exempt_amount(self):
        self.assertEqual(run("20000")["tax"], D("2380.00"))

    def test_relief_gain_uses_the_basic_band_first(self):
        self.assertEqual(run("10000", gains="10000", income="20000")["tax"], D("2660.00"))

    def test_no_relief_rate_saved_blocks_the_case(self):
        with self.assertRaises(CalcError):
            run("1000", badr=None)

    def test_gain_above_lifetime_limit_blocks_the_case(self):
        with self.assertRaises(CalcError):
            run("1000001")

    def test_no_relief_gain_changes_nothing(self):
        self.assertEqual(run("0", gains="10000")["tax"], run("0", gains="10000", badr=None)["tax"])


class CgtBadrRuleTests(SimpleTestCase):
    base = {"exempt": "3000", "lower": "0.18", "higher": "0.24"}

    def test_both_relief_values_empty_is_allowed(self):
        self.assertIsNone(clean("cgt", self.base)["badr_rate"])

    def test_both_relief_values_entered_is_allowed(self):
        out = clean("cgt", {**self.base, "badr_rate": "0.18", "badr_limit": "1000000"})
        self.assertEqual((out["badr_rate"], out["badr_limit"]), ("0.18", "1000000.00"))

    def test_only_one_relief_value_is_refused(self):
        with self.assertRaises(RuleError):
            clean("cgt", {**self.base, "badr_rate": "0.18"})
