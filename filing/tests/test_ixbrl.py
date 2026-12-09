import datetime
import xml.etree.ElementTree as ET

from django.test import SimpleTestCase

from filing.ixbrl import IxbrlError, build_ixbrl
from filing.tests.test_accounts import Base

IX = "{http://www.xbrl.org/2013/inlineXBRL}"
D = datetime.date


def item(k, label, a, p):
    return {"key": k, "label": label, "amount": a, "prior": p}


def sample(prior=True):
    p = (lambda x: x) if prior else (lambda x: None)
    return {"standard": "FRS105",
            "pl": [item("turnover", "Turnover", "16000.00", p("12000.00")), item("other_income", "Other income", "0.00", p("0.00")),
                   item("staff_costs", "Staff costs", "3000.00", p("0.00"))],
            "bs": [item("fixed_assets", "Fixed assets", "5000.00", p("4000.00")), item("current_assets", "Current assets", "3000.00", p("2000.00")),
                   item("creditors_within_1yr", "Creditors", "1500.00", p("1000.00")), item("creditors_after_1yr", "Creditors", "0.00", p("0.00")),
                   item("capital_reserves", "Capital", "0.00", p("0.00"))],
            "totals": {"profit": "-100.00", "net_current_assets": "1500.00", "total_assets_less_current_liabilities": "6500.00",
                       "net_assets": "6500.00", "capital_and_reserves": "6500.00"},
            "prior_totals": {"profit": "10500.00", "net_current_assets": "1000.00", "total_assets_less_current_liabilities": "5000.00",
                             "net_assets": "5000.00", "capital_and_reserves": "5000.00"} if prior else None}


class IxbrlBuildTests(SimpleTestCase):
    def build(self, acc=None, **kw):
        kw.setdefault("prior_period", (D(2024, 4, 1), D(2025, 3, 31)))
        return build_ixbrl(acc or sample(), "A & B Ltd", "12345678", D(2025, 4, 1), D(2026, 3, 31), **kw)

    def facts(self, text):
        root = ET.fromstring(text.split("\n", 1)[1])
        return [(f.get("name"), f.get("contextRef"), f.get("sign"), (f.text or "")) for f in root.iter()
                if f.tag in (IX + "nonFraction", IX + "nonNumeric")]

    def test_is_well_formed_and_tags_the_statements(self):
        names = {n for n, *_ in self.facts(self.build())}
        for n in ("core:TurnoverRevenue", "core:FixedAssets", "core:Creditors", "core:NetAssetsLiabilities", "core:Equity",
                  "core:ProfitLoss", "bus:EntityCurrentLegalOrRegisteredName", "bus:UKCompaniesHouseRegisteredNumber",
                  "bus:AccountingStandardsApplied", "bus:BalanceSheetDate"):
            self.assertIn(n, names)

    def test_name_is_escaped(self):
        self.assertIn("A &amp; B Ltd", self.build())

    def test_negative_amount_carries_sign(self):
        signed = [f for f in self.facts(self.build()) if f[0] == "core:ProfitLoss" and f[2] == "-"]
        self.assertEqual(len(signed), 1)
        self.assertEqual(signed[0][3], "100.00")

    def test_two_creditor_maturities_use_different_contexts(self):
        ctx = {f[1] for f in self.facts(self.build()) if f[0] == "core:Creditors"}
        self.assertGreaterEqual(len(ctx), 2)

    def test_filleted_has_no_profit_and_loss(self):
        names = {n for n, *_ in self.facts(self.build(accounts_type="filleted"))}
        self.assertNotIn("core:TurnoverRevenue", names)
        self.assertIn("core:NetAssetsLiabilities", names)

    def test_comparatives_without_prior_dates_are_blocked(self):
        with self.assertRaises(IxbrlError):
            self.build(prior_period=None)

    def test_overlapping_prior_period_is_blocked(self):
        with self.assertRaises(IxbrlError):
            self.build(prior_period=(D(2024, 4, 1), D(2025, 6, 30)))

    def test_no_prior_figures_needs_no_prior_dates(self):
        self.assertIn("core:TurnoverRevenue", {n for n, *_ in self.facts(self.build(sample(False), prior_period=None))})

    def test_unknown_heading_is_blocked(self):
        acc = sample()
        acc["pl"].append(item("mystery", "Mystery", "5.00", "0.00"))
        with self.assertRaises(IxbrlError):
            self.build(acc)

    def test_standard_other_than_frs105_is_blocked(self):
        acc = sample(); acc["standard"] = "FRS102_1A"
        with self.assertRaises(IxbrlError):
            self.build(acc)


class IxbrlApiTests(Base):
    def test_endpoint_returns_document_and_blockers(self):
        self.put([{"code": "1200", "debit": "500"}, {"code": "3000", "credit": "500"}])
        r = self.client.get(f"/api/v1/periods/{self.pid}/ixbrl")
        self.assertEqual(r.status_code, 200, r.content)
        j = r.json()
        self.assertIn("ix:nonFraction", j["html"])
        self.assertTrue(j["filename"].endswith("_full.xhtml"))
        self.assertTrue(j["blockers"])

    def test_bad_type_refused(self):
        self.assertEqual(self.client.get(f"/api/v1/periods/{self.pid}/ixbrl?type=zzz").status_code, 400)

    def test_no_trial_balance(self):
        self.assertEqual(self.client.get(f"/api/v1/periods/{self.pid}/ixbrl").status_code, 422)
