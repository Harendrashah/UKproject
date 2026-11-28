from decimal import Decimal
from django.test import SimpleTestCase
from filing.checks import AmountError, check_lines, opening_balance_issues, parse_amount


def codes(result):
    return [i.code for i in result.issues]


class AmountTests(SimpleTestCase):
    def test_exact(self):
        self.assertEqual(parse_amount("1,234.50"), Decimal("1234.50"))
        self.assertEqual(parse_amount(""), Decimal("0.00"))
        self.assertEqual(parse_amount("0.1") + parse_amount("0.2"), Decimal("0.30"))

    def test_rejects_float_nan_and_3dp(self):
        for bad in (0.1, "NaN", "Infinity", "10.005", "abc"):
            with self.assertRaises(AmountError):
                parse_amount(bad)


class TBCheckTests(SimpleTestCase):
    # SRD worked example 6.1
    EXAMPLE = [
        {"code": "1200", "debit": "20000"}, {"code": "1100", "debit": "10000"},
        {"code": "2000", "credit": "12000"}, {"code": "3000", "credit": "100"},
        {"code": "3100", "credit": "17900"},
    ]

    def test_worked_example_balances(self):
        r = check_lines(self.EXAMPLE)
        self.assertTrue(r.ok)
        self.assertEqual(r.total_debit, Decimal("30000.00"))
        self.assertEqual(r.total_credit, Decimal("30000.00"))

    def test_unbalanced_shows_exact_difference(self):
        rows = self.EXAMPLE + [{"code": "4000", "credit": "0.01"}]
        r = check_lines(rows)
        self.assertEqual(codes(r), ["TB_UNBALANCED"])
        self.assertIn("£0.01", r.issues[0].message)
        self.assertEqual(r.difference, Decimal("-0.01"))

    def test_both_sides_duplicate_unknown_negative(self):
        rows = [{"code": "1200", "debit": "5", "credit": "5"},
                {"code": "1200", "debit": "1"},
                {"code": "9999", "credit": "-1"}]
        r = check_lines(rows, known_codes={"1200"})
        for c in ("TB_BOTH_SIDES", "TB_DUPLICATE_CODE", "TB_UNKNOWN_CODE", "TB_NEGATIVE"):
            self.assertIn(c, codes(r))

    def test_required_missing(self):
        r = check_lines(self.EXAMPLE, required_codes=["4000"])
        self.assertIn("TB_REQUIRED_MISSING", codes(r))

    def test_opening_mismatch(self):
        issues = opening_balance_issues({"1200": Decimal("100")}, {"1200": Decimal("90")})
        self.assertEqual(issues[0].code, "TB_OPENING_MISMATCH")
        self.assertEqual(opening_balance_issues({"1200": Decimal("5")}, {"1200": Decimal("5")}), [])
