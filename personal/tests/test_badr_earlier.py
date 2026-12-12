from decimal import Decimal as D
from unittest import mock

from django.test import SimpleTestCase

from personal.calc import CalcError
from personal.entries import check_entries
from personal.other_taxes import cgt


def rules():
    return {"exempt": D("3000"), "lower": D("0.18"), "higher": D("0.24"), "res": None, "early": None,
            "badr": (D("0.14"), D("1000000"))}


def run(badr_gains, earlier):
    with mock.patch("personal.other_taxes.R.cgt_for", return_value=rules()):
        return cgt(2025, D("50000"), D("37700"), D("0"), D("0"), True, D("0"), D("0"), D("0"), D(badr_gains), D(earlier))


class BadrEarlierTests(SimpleTestCase):
    def test_earlier_claims_plus_this_year_within_limit_is_fine(self):
        self.assertEqual(run("20000", "500000")["tax"], D("2380.00"))

    def test_earlier_claims_plus_this_year_above_limit_blocks(self):
        with self.assertRaises(CalcError) as cm:
            run("600000", "500000")
        self.assertIn("lifetime limit", str(cm.exception))

    def test_exactly_at_the_limit_is_allowed(self):
        run("500000", "500000")

    def test_earlier_claim_alone_changes_nothing(self):
        self.assertEqual(run("0", "900000")["tax"], D("0.00"))

    def test_negative_earlier_amount_is_refused(self):
        with self.assertRaises(CalcError):
            run("1000", "-1")

    def test_entry_type_is_summed_and_not_counted_as_income(self):
        issues, totals = check_entries([
            {"type": "capital_gains_badr_earlier", "description": "2022 sale", "amount": "250000"},
            {"type": "capital_gains_badr_earlier", "description": "2023 sale", "amount": "100000"}])
        self.assertEqual(issues, [])
        self.assertEqual(totals["cgt_badr_earlier"], D("350000.00"))
        self.assertEqual(totals["dividends"], D("0.00"))
        self.assertEqual(totals["cgt_gains_badr"], D("0.00"))
