from decimal import Decimal as D

from django.test import TestCase

from filing.management.commands.seed_chart import Command
from filing.models import Account
from filing.review import review_trial_balance


def row(code, debit="0", credit="0", prior=None):
    return {"code": code, "name": "", "debit": D(debit), "credit": D(credit), "prior_year": None if prior is None else D(prior)}


class ReviewTests(TestCase):
    def setUp(self):
        Command().handle()
        self.accounts = {a.code: a for a in Account.objects.all()}

    def codes(self, rows):
        return [f["code"] for f in review_trial_balance(rows, self.accounts)]

    def test_clean_trial_balance_has_nothing_to_warn_about(self):
        rows = [row("1000", "10000"), row("1200", "42700"), row("3000", credit="100"), row("4000", credit="50000"),
                row("6000", "5000"), row("6100", "2000"), row("2000", credit="500")]
        found = review_trial_balance(rows, self.accounts)
        self.assertEqual([f for f in found if f["level"] == "warn"], [])

    def test_unusual_side(self):
        found = review_trial_balance([row("1200", credit="300"), row("4000", "500")], self.accounts)
        msgs = [f["message"] for f in found if f["code"] == "UNUSUAL_SIDE"]
        self.assertEqual(len(msgs), 2)
        self.assertIn("1200", msgs[0] + msgs[1])
        self.assertIn("300.00", "".join(msgs))      # message shows the amount

    def test_directors_loan_overdrawn_vs_normal(self):
        self.assertIn("DIRECTORS_LOAN_OVERDRAWN", self.codes([row("2100", "800")]))
        self.assertNotIn("DIRECTORS_LOAN_OVERDRAWN", self.codes([row("2100", credit="800")]))

    def test_add_back_reminder_for_entertaining(self):
        self.assertIn("ADD_BACK", self.codes([row("6200", "500")]))

    def test_depreciation_rules(self):
        self.assertIn("NO_DEPRECIATION", self.codes([row("1000", "5000"), row("4000", credit="1")]))
        self.assertIn("DEPRECIATION_NO_ASSETS", self.codes([row("6100", "200"), row("4000", credit="1")]))

    def test_no_activity_and_no_turnover(self):
        self.assertIn("NO_ACTIVITY", self.codes([row("1200", "100"), row("3000", credit="100")]))
        self.assertIn("NO_TURNOVER", self.codes([row("6000", "100"), row("1200", credit="100")]))

    def test_big_change_needs_both_percent_and_amount(self):
        # 10,000 -> 20,000 : +100% and +10,000  -> flagged
        self.assertIn("BIG_CHANGE", self.codes([row("1200", "20000", prior="10000")]))
        # 100 -> 400 : +300% but only 300 pounds  -> not flagged
        self.assertNotIn("BIG_CHANGE", self.codes([row("1200", "400", prior="100")]))
        # 100,000 -> 110,000 : only 10%  -> not flagged
        self.assertNotIn("BIG_CHANGE", self.codes([row("1200", "110000", prior="100000")]))

    def test_missing_heading_is_a_warning(self):
        Account.objects.filter(code="6200").update(heading_frs105="")
        accounts = {a.code: a for a in Account.objects.all()}
        found = review_trial_balance([row("6200", "10")], accounts)
        self.assertIn("NO_HEADING", [f["code"] for f in found])

    def test_endpoint(self):
        r = self.client.post("/api/v1/companies", {"name": "A Ltd", "number": "12345678", "utr": "1234567890",
            "registered_address": "x", "incorporation_date": "2020-01-01", "directors": ["D"], "standard": "FRS105"},
            content_type="application/json")
        pid = self.client.post(f"/api/v1/companies/{r.json()['id']}/periods",
            {"start": "2024-04-01", "end": "2025-03-31", "is_first_period": True}, content_type="application/json").json()["id"]
        self.assertEqual(self.client.get(f"/api/v1/periods/{pid}/review").status_code, 422)     # no TB yet
        self.client.put(f"/api/v1/periods/{pid}/trial-balance", {"lines": [
            {"code": "1200", "credit": "300"}, {"code": "4000", "debit": "300"}]}, content_type="application/json")
        j = self.client.get(f"/api/v1/periods/{pid}/review").json()
        self.assertEqual(j["warnings"], 2)