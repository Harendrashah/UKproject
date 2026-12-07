from decimal import Decimal as D
from django.test import TestCase
from rest_framework.test import APIClient
from personal.calc import CalcError
from personal.other_taxes import nic, payments_on_account, se_profit, student_loan


class OtherTaxTests(TestCase):
    def test_trading_allowance_partial(self):
        p, d = se_profit(2025, D("3000"), D("0"), True)
        self.assertEqual(p, D("2000"))

    def test_trading_allowance_full(self):
        p, _ = se_profit(2025, D("800"), D("0"), True)
        self.assertEqual(p, D("0"))

    def test_allowance_with_expenses_blocked(self):
        with self.assertRaises(CalcError):
            se_profit(2025, D("3000"), D("100"), True)

    def test_loss_blocked(self):
        with self.assertRaises(CalcError):
            se_profit(2025, D("1000"), D("2000"), False)

    def test_class4_2024(self):
        # profit 60,000: 6% x (50,270-12,570)=2,262 ; 2% x 9,730=194.60 -> 2,456.60
        self.assertEqual(nic(2024, D("60000"))["class4"], D("2456.60"))

    def test_class4_2023_nine_percent(self):
        # 9% x 37,700 = 3,393 ; 2% x 9,730 = 194.60
        self.assertEqual(nic(2023, D("60000"))["class4"], D("3587.60"))
        self.assertEqual(nic(2023, D("60000"))["class2"], D("179.40"))

    def test_class2_not_compulsory_2025(self):
        self.assertEqual(nic(2025, D("60000"))["class2"], D("0.00"))

    def test_student_loan_plan2(self):
        # (40,000-27,295) x 9% = 1,143.45
        r = student_loan(2024, D("40000"), "plan2", False, D("0"))
        self.assertEqual(r["total"], D("1143.45"))

    def test_postgrad(self):
        r = student_loan(2025, D("40000"), "none", True, D("0"))
        self.assertEqual(r["total"], D("1140.00"))

    def test_poa(self):
        r = payments_on_account(2024, D("8000"), D("1000"), D("0"))
        self.assertTrue(r["due"]); self.assertEqual(r["each"], D("4500.00"))
        self.assertEqual(r["dates"][0], "2026-01-31")

    def test_poa_small(self):
        self.assertFalse(payments_on_account(2024, D("900"), D("0"), D("0"))["due"])

    def test_poa_80pct_source(self):
        self.assertFalse(payments_on_account(2024, D("10000"), D("0"), D("8500"))["due"])


class OtherApiTests(TestCase):
    def test_flow(self):
        c = APIClient()
        t = c.post("/api/v1/taxpayers", {"name": "Sam", "date_of_birth": "1985-03-02", "address": "1 High St", "utr": "1234567890", "nino": "AB123456C", "marital_status": "single"}, format="json").json()
        ty = c.post(f"/api/v1/taxpayers/{t['id']}/tax-years",
                    {"start_year": 2024, "region": "england_ni", "student_loan_plan": "plan2"}, format="json")
        self.assertEqual(ty.status_code, 201, ty.content)
        tid = ty.json()["id"]
        c.put(f"/api/v1/tax-years/{tid}/data", {"entries": [
            {"type": "self_employment_turnover", "amount": "60000"}]}, format="json")
        r = c.post(f"/api/v1/tax-years/{tid}/calculate")
        self.assertEqual(r.status_code, 200, r.content)
        j = r.json()
        self.assertEqual(j["nic"]["class4"], "2456.60")
        self.assertEqual(j["student_loan"]["total"], "2943.45")   # (60000-27295) x 9%
        self.assertEqual(j["self_employment"]["profit"], "60000.00")
        self.assertIn("next_year_poa", j)
