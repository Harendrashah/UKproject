from django.test import SimpleTestCase, TestCase
from personal.entries import check_entries, valid_nino


class EntryTests(SimpleTestCase):
    def codes(self, rows):
        return [i.code for i in check_entries(rows)[0]]

    def test_totals_by_group(self):
        _, t = check_entries([
            {"type": "employment_pay", "amount": "30000", "tax_deducted": "3486"},
            {"type": "employment_expenses", "amount": "500"},
            {"type": "savings_interest", "amount": "100"}, {"type": "dividends", "amount": "200"}])
        self.assertEqual((str(t["non_savings"]), str(t["savings"]), str(t["dividends"]), str(t["tax_paid"])),
                         ("29500.00", "100.00", "200.00", "3486.00"))

    def test_checks(self):
        self.assertEqual(self.codes([{"type": "employment_pay", "amount": "100", "tax_deducted": "150"}]), ["DI_TAX_EXCEEDS_INCOME"])
        self.assertEqual(self.codes([{"type": "dividends", "amount": "100", "tax_deducted": "5"}]), ["DI_TAX_NOT_ALLOWED"])
        self.assertEqual(self.codes([{"type": "nope", "amount": "1"}]), ["DI_BAD_TYPE"])
        self.assertEqual(self.codes([{"type": "pension", "amount": "1.005"}]), ["DI_BAD_AMOUNT"])
        self.assertEqual(self.codes([{"type": "pension", "amount": "-5"}]), ["DI_NEGATIVE"])
        self.assertIn("DI_EXPENSES_EXCEED_INCOME", self.codes([{"type": "employment_expenses", "amount": "5"}]))

    def test_nino(self):
        self.assertTrue(valid_nino("AB123456C"))
        for bad in ("AB12345C", "DQ123456C", "AB123456E", "BG123456A", "ab123456c", "QQ123456C"):
            self.assertFalse(valid_nino(bad), bad)


class PersonalAPITests(TestCase):
    def setUp(self):
        r = self.client.post("/api/v1/taxpayers", {
            "name": "Sam Taxpayer", "date_of_birth": "1985-03-02", "address": "1 High St, Leeds",
            "utr": "1234567890", "nino": "ab 12 34 56 c", "marital_status": "single"}, content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        self.tp = r.json()["id"]
        self.assertEqual(r.json()["nino"], "AB123456C")
        r = self.client.post(f"/api/v1/taxpayers/{self.tp}/tax-years", {"start_year": 2025, "region": "england_ni"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        self.ty = r.json()["id"]

    def save(self, entries):
        return self.client.put(f"/api/v1/tax-years/{self.ty}/data", {"entries": entries}, content_type="application/json")

    def calc(self):
        return self.client.post(f"/api/v1/tax-years/{self.ty}/calculate")

    def test_end_to_end_S01(self):
        self.assertEqual(self.save([{"type": "employment_pay", "description": "Acme Ltd", "amount": "30000", "tax_deducted": "3486"}]).json()["issues"], [])
        j = self.calc().json()
        self.assertEqual((j["total_tax"], j["balance"], j["balance_type"]), ("3486.00", "0.00", "nil"))
        d = self.client.get(f"/api/v1/tax-years/{self.ty}").json()
        self.assertEqual(d["entries"][0]["description"], "Acme Ltd")

    def test_bad_entries_blocked(self):
        r = self.save([{"type": "employment_pay", "amount": "100", "tax_deducted": "500"}])
        self.assertEqual(r.json()["issues"][0]["code"], "DI_TAX_EXCEEDS_INCOME")
        c = self.calc()
        self.assertEqual(c.status_code, 422)
        self.assertEqual(self.client.get(f"/api/v1/tax-years/{self.ty}").json()["tax_year"]["status"], "needs_attention")

    def test_S17_mtd_year_blocked(self):
        r = self.client.post(f"/api/v1/taxpayers/{self.tp}/tax-years", {"start_year": 2024, "mtd_in_scope": True},
                             content_type="application/json")
        ty = r.json()["id"]
        self.client.put(f"/api/v1/tax-years/{ty}/data", {"entries": [{"type": "employment_pay", "amount": "1"}]}, content_type="application/json")
        c = self.client.post(f"/api/v1/tax-years/{ty}/calculate")
        self.assertEqual(c.status_code, 422)
        self.assertIn("Making Tax Digital", c.json()["detail"])

    def test_year_without_rules_blocked_and_duplicates_rejected(self):
        r = self.client.post(f"/api/v1/taxpayers/{self.tp}/tax-years", {"start_year": 2021}, content_type="application/json")
        ty = r.json()["id"]
        self.client.put(f"/api/v1/tax-years/{ty}/data", {"entries": [{"type": "employment_pay", "amount": "1"}]}, content_type="application/json")
        c = self.client.post(f"/api/v1/tax-years/{ty}/calculate")
        self.assertEqual(c.status_code, 422)
        self.assertIn("not loaded", c.json()["detail"])
        dup = self.client.post(f"/api/v1/taxpayers/{self.tp}/tax-years", {"start_year": 2025}, content_type="application/json")
        self.assertEqual(dup.status_code, 400)

    def test_taxpayer_validation_and_duplicate_nino(self):
        base = {"name": "X", "date_of_birth": "1990-01-01", "address": "a", "utr": "1234567890", "nino": "AB123456C"}
        self.assertEqual(self.client.post("/api/v1/taxpayers", base, content_type="application/json").status_code, 400)  # duplicate NINO
        self.assertEqual(self.client.post("/api/v1/taxpayers", {**base, "nino": "BAD"}, content_type="application/json").status_code, 400)
        self.assertEqual(self.client.post("/api/v1/taxpayers", {**base, "nino": "CE123456A", "utr": "12"}, content_type="application/json").status_code, 400)
