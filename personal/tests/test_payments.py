from decimal import Decimal as D
from django.test import TestCase


class PaymentsTests(TestCase):
    def setUp(self):
        r = self.client.post("/api/v1/taxpayers", {"name": "A Person", "date_of_birth": "1985-03-02", "address": "1 High St, Leeds",
                                                    "utr": "1234567890", "nino": "AB123456C", "marital_status": "single"},
                             content_type="application/json")
        self.tp = r.json()["id"]
        r = self.client.post(f"/api/v1/taxpayers/{self.tp}/tax-years", {"start_year": 2025, "region": "england_ni"}, content_type="application/json")
        self.ty = r.json()["id"]
        self.url = f"/api/v1/tax-years/{self.ty}/payments"

    def add(self, **kw):
        body = {"paid_on": "2026-01-31", "amount": "500.00", "note": "First"}
        body.update(kw)
        return self.client.post(self.url, body, content_type="application/json")

    def test_add_list_total_and_remove(self):
        r = self.add()
        self.assertEqual(r.status_code, 200, r.content)
        self.add(paid_on="2026-07-31", amount="250.50", note="")
        j = self.client.get(self.url).json()
        self.assertEqual([p["paid_on"] for p in j["payments"]], ["2026-01-31", "2026-07-31"])
        self.assertEqual(j["total"], "750.50")
        pid = j["payments"][0]["id"]
        j = self.client.delete(f"{self.url}/{pid}").json()
        self.assertEqual(j["total"], "250.50")

    def test_bad_date_amount_and_note_are_refused(self):
        self.assertEqual(self.add(paid_on="31/01/2026").status_code, 400)
        self.assertEqual(self.add(paid_on="1999-01-01").status_code, 400)
        self.assertEqual(self.add(amount="0").status_code, 400)
        self.assertEqual(self.add(amount="-5").status_code, 400)
        self.assertEqual(self.add(amount="abc").status_code, 400)
        self.assertEqual(self.add(amount="10.123").status_code, 400)
        self.assertEqual(self.add(note="x" * 201).status_code, 400)
        self.assertEqual(self.client.get(self.url).json()["total"], "0.00")

    def test_payment_of_another_tax_year_cannot_be_removed_through_this_one(self):
        r = self.client.post(f"/api/v1/taxpayers/{self.tp}/tax-years", {"start_year": 2024, "region": "england_ni"}, content_type="application/json")
        other = r.json()["id"]
        pid = self.client.post(f"/api/v1/tax-years/{other}/payments", {"paid_on": "2025-01-31", "amount": "100"},
                               content_type="application/json").json()["payments"][0]["id"]
        self.assertEqual(self.client.delete(f"{self.url}/{pid}").status_code, 404)

    def test_calculation_takes_the_payments_off_the_balance(self):
        rows = [{"type": "employment_pay", "description": "Job", "amount": "60000", "tax_deducted": "0"}]
        self.client.put(f"/api/v1/tax-years/{self.ty}/data", {"entries": rows}, content_type="application/json")
        before = self.client.post(f"/api/v1/tax-years/{self.ty}/calculate", {}, content_type="application/json")
        self.assertEqual(before.status_code, 200, before.content)
        due = D(before.json()["balancing_payment"])
        self.add(amount="1000.00")
        self.add(paid_on="2026-07-31", amount="500.00")
        after = self.client.post(f"/api/v1/tax-years/{self.ty}/calculate", {}, content_type="application/json").json()
        self.assertEqual(D(after["payments_on_account_made"]), D("1500.00"))
        self.assertEqual(D(after["balancing_payment"]), due - D("1500.00"))
        self.assertEqual(len(after["payments"]), 2)
