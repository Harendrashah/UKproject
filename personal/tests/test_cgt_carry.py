from django.test import TestCase


class CgtCarryForwardTests(TestCase):
    def setUp(self):
        r = self.client.post("/api/v1/taxpayers", {
            "name": "Sam Taxpayer", "date_of_birth": "1985-03-02", "address": "1 High St, Leeds",
            "utr": "1234567890", "nino": "AB123456C", "marital_status": "single"}, content_type="application/json")
        self.tp = r.json()["id"]

    def year(self, start):
        r = self.client.post(f"/api/v1/taxpayers/{self.tp}/tax-years", {"start_year": start, "region": "england_ni"}, content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()["id"]

    def run_year(self, ty, entries):
        r = self.client.put(f"/api/v1/tax-years/{ty}/data", {"entries": entries}, content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        return self.client.post(f"/api/v1/tax-years/{ty}/calculate")

    def test_unused_loss_is_saved_and_suggested_next_year_but_not_used(self):
        from personal.models import TaxYear
        y1 = self.year(2024)
        r1 = self.run_year(y1, [{"type": "employment_pay", "amount": "20000"}, {"type": "capital_gains_res", "amount": "1000"},
                                {"type": "capital_losses", "amount": "5000"}])
        self.assertEqual(r1.status_code, 200, r1.content)
        self.assertEqual(str(TaxYear.objects.get(pk=y1).cgt_loss_carried_forward), "4000.00")
        y2 = self.year(2025)
        r2 = self.run_year(y2, [{"type": "employment_pay", "amount": "20000"}, {"type": "capital_gains", "amount": "10000"}])
        self.assertEqual(r2.status_code, 200, r2.content)
        cg = r2.json()["cgt"]
        self.assertEqual(cg["suggested_losses_bf"], "4000.00")
        self.assertTrue(any("4,000.00" in n and "not used until you do" in n for n in cg["notes"]))
        self.assertEqual(cg["losses_bf_used"], "0.00")

    def test_entered_loss_that_differs_from_the_saved_one_is_flagged(self):
        y1 = self.year(2024)
        self.run_year(y1, [{"type": "employment_pay", "amount": "20000"}, {"type": "capital_losses", "amount": "4000"}])
        y2 = self.year(2025)
        r = self.run_year(y2, [{"type": "employment_pay", "amount": "20000"}, {"type": "capital_gains", "amount": "10000"},
                               {"type": "capital_losses_bf", "amount": "1000"}])
        self.assertTrue(any("Check which figure is right" in n for n in r.json()["cgt"]["notes"]))

    def test_matching_entry_gives_no_note(self):
        y1 = self.year(2024)
        self.run_year(y1, [{"type": "employment_pay", "amount": "20000"}, {"type": "capital_losses", "amount": "4000"}])
        y2 = self.year(2025)
        r = self.run_year(y2, [{"type": "employment_pay", "amount": "20000"}, {"type": "capital_gains", "amount": "10000"},
                               {"type": "capital_losses_bf", "amount": "4000"}])
        self.assertFalse(any("carries forward" in n for n in r.json()["cgt"]["notes"]))
