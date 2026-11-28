from django.test import SimpleTestCase


class TaxAPITests(SimpleTestCase):
    def post(self, body):
        return self.client.post("/api/v1/tax/charge", body, content_type="application/json")

    def test_associated_companies_example(self):
        r = self.post({"start": "2025-04-01", "end": "2026-03-31",
                       "taxable_profits": "50000", "associated_companies": 2})
        self.assertEqual(r.status_code, 200, r.content)
        j = r.json()
        self.assertEqual(j["total_tax"], "12000.00")
        self.assertEqual(j["computations"][0]["parts"][0]["method"], "marginal")

    def test_18_month_gives_two_computations(self):
        r = self.post({"start": "2025-01-01", "end": "2026-06-30", "taxable_profits": "181000"})
        self.assertEqual(len(r.json()["computations"]), 2)

    def test_bad_input_is_blocked_not_guessed(self):
        self.assertEqual(self.post({"start": "2025-04-01", "end": "2026-03-31",
                                    "taxable_profits": "10.005"}).status_code, 422)
        self.assertEqual(self.post({"start": "2024-01-01", "end": "2026-12-31",
                                    "taxable_profits": "1"}).status_code, 422)
        self.assertEqual(self.post({"start": "2025-04-01", "end": "2026-03-31",
                                    "taxable_profits": "1", "associated_companies": -1}).status_code, 400)
