from decimal import Decimal as D
from types import SimpleNamespace as A
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from filing.bridge import BridgeError, build_bridge

ACC = {
    "1200": A(name="Bank", is_balance_sheet=True, tax_flag=""),
    "4000": A(name="Sales", is_balance_sheet=False, tax_flag="allowable"),
    "5000": A(name="Cost of sales", is_balance_sheet=False, tax_flag="allowable"),
    "6100": A(name="Depreciation", is_balance_sheet=False, tax_flag="depreciation"),
    "6200": A(name="Entertaining", is_balance_sheet=False, tax_flag="disallowable"),
    "7500": A(name="Dividends received", is_balance_sheet=False, tax_flag="non_taxable_income"),
}


class BridgeTests(SimpleTestCase):
    def test_SRD_6_2_example(self):
        # profit 25,000 + depreciation 3,000 - capital allowances 6,000 = 22,000
        lines = [{"code": "4000", "credit": "30000"}, {"code": "5000", "debit": "2000"},
                 {"code": "6100", "debit": "3000"}]
        b = build_bridge(lines, ACC, capital_allowances=D("6000"))
        self.assertEqual(b.accounting_profit, D("25000.00"))
        self.assertEqual(b.adjusted_profit, D("22000.00"))
        self.assertEqual(b.taxable_profit, D("22000.00"))

    def test_T10_depreciation_and_entertaining_no_double_counting(self):
        lines = [{"code": "4000", "credit": "20000"}, {"code": "6100", "debit": "1000"},
                 {"code": "6200", "debit": "500"}]
        b = build_bridge(lines, ACC)
        self.assertEqual(b.accounting_profit, D("18500.00"))
        self.assertEqual([(l.code, l.amount) for l in b.add_backs],
                         [("6100", D("1000.00")), ("6200", D("500.00"))])
        self.assertEqual(b.adjusted_profit, D("20000.00"))   # each counted once
        self.assertEqual(b.capital_allowances, D("0"))        # depreciation is NOT an allowance

    def test_balance_sheet_lines_ignored(self):
        b = build_bridge([{"code": "1200", "debit": "999"}, {"code": "4000", "credit": "10"}], ACC)
        self.assertEqual(b.accounting_profit, D("10.00"))

    def test_non_taxable_income_deducted(self):
        b = build_bridge([{"code": "4000", "credit": "1000"}, {"code": "7500", "credit": "200"}], ACC)
        self.assertEqual(b.adjusted_profit, D("1000.00"))

    def test_override_needs_reason_and_replaces_amount(self):
        lines = [{"code": "6200", "debit": "500"}, {"code": "4000", "credit": "5000"}]
        with self.assertRaises(BridgeError):
            build_bridge(lines, ACC, overrides=[{"code": "6200", "amount": "100", "reason": " "}])
        b = build_bridge(lines, ACC, overrides=[{"code": "6200", "amount": "100", "reason": "Staff party, 400 allowable"}])
        self.assertEqual(b.add_backs[0].amount, D("100.00"))
        self.assertTrue(b.add_backs[0].overridden)
        self.assertEqual(b.adjusted_profit, D("4600.00"))

    def test_override_on_unknown_line_is_blocked(self):
        with self.assertRaises(BridgeError):
            build_bridge([{"code": "4000", "credit": "5"}], ACC,
                         overrides=[{"code": "6200", "amount": "1", "reason": "x"}])

    def test_losses_brought_forward_used_then_carried(self):
        lines = [{"code": "4000", "credit": "10000"}]
        b = build_bridge(lines, ACC, losses_bf=D("4000"))
        self.assertEqual((b.losses_used, b.losses_carried_forward, b.taxable_profit),
                         (D("4000"), D("0"), D("6000.00")))
        b = build_bridge(lines, ACC, losses_bf=D("15000"))
        self.assertEqual((b.losses_used, b.losses_carried_forward, b.taxable_profit),
                         (D("10000.00"), D("5000.00"), D("0.00")))

    def test_trading_loss_creates_carry_forward(self):
        b = build_bridge([{"code": "5000", "debit": "3000"}], ACC, losses_bf=D("100"))
        self.assertEqual(b.taxable_profit, D("0.00"))
        self.assertEqual(b.losses_carried_forward, D("3100.00"))
        self.assertTrue(any("TRADING_LOSS" in f for f in b.flags))


class ComputationAPITests(TestCase):
    def setUp(self):
        call_command("seed_chart", verbosity=0)
        r = self.client.post("/api/v1/companies", {
            "name": "T Ltd", "number": "12345678", "utr": "1234567890", "registered_address": "x",
            "incorporation_date": "2024-01-01", "directors": ["A"], "standard": "FRS105",
            "associated_companies": 2}, content_type="application/json")
        self.cid = r.json()["id"]
        r = self.client.post(f"/api/v1/companies/{self.cid}/periods",
                             {"start": "2025-04-01", "end": "2026-03-31", "is_first_period": True},
                             content_type="application/json")
        self.pid = r.json()["id"]

    def save(self, lines):
        return self.client.put(f"/api/v1/periods/{self.pid}/trial-balance", {"lines": lines},
                               content_type="application/json")

    def test_unbalanced_tb_blocks_tax(self):
        self.save([{"code": "1200", "debit": "50000"}, {"code": "4000", "credit": "60000"}])
        r = self.client.post(f"/api/v1/periods/{self.pid}/tax-computation", {}, content_type="application/json")
        self.assertEqual(r.status_code, 422)
        self.assertIn("TB_UNBALANCED", [i["code"] for i in r.json()["issues"]])

    def test_balanced_tb_gives_tax(self):
        # Bank 60,000 Dr + dep 10,000 Dr = 70,000 Dr ; sales 60,000 Cr + capital 10,000 Cr = 70,000
        self.save([{"code": "1200", "debit": "60000"}, {"code": "6100", "debit": "10000"},
                   {"code": "4000", "credit": "60000"}, {"code": "3000", "credit": "10000"}])
        r = self.client.post(f"/api/v1/periods/{self.pid}/tax-computation", {}, content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        j = r.json()
        self.assertEqual(j["bridge"]["accounting_profit"], "50000.00")
        self.assertEqual(j["bridge"]["taxable_profit"], "60000.00")
        # 2 associated -> limits 16,666.67 / 83,333.33 ; 60,000 inside the band
        self.assertEqual(j["computations"][0]["parts"][0]["method"], "marginal")
        # 15,000 - 0.015 x (83,333.33 - 60,000) = 15,000 - 350 = 14,650
        self.assertEqual(j["total_tax"], "14650.00")

    def test_capital_allowances_input_reduces_profit(self):
        self.save([{"code": "1200", "debit": "60000"}, {"code": "6100", "debit": "10000"},
                   {"code": "4000", "credit": "60000"}, {"code": "3000", "credit": "10000"}])
        r = self.client.post(f"/api/v1/periods/{self.pid}/tax-computation",
                             {"capital_allowances": "6000", "associated_companies": 0},
                             content_type="application/json")
        self.assertEqual(r.json()["bridge"]["taxable_profit"], "54000.00")
