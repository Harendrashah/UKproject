import datetime
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from filing.models import Declaration, Period

GOOD = [
    {"code": "1200", "debit": "20000"}, {"code": "1100", "debit": "10000"},
    {"code": "2000", "credit": "12000"}, {"code": "3000", "credit": "100"},
    {"code": "3100", "credit": "17900"},
]


class APITests(TestCase):
    def setUp(self):
        call_command("seed_chart", verbosity=0)
        r = self.client.post("/api/v1/companies", {
            "name": "Test Ltd", "number": "12345678", "utr": "1234567890",
            "registered_address": "1 High St, London", "incorporation_date": "2024-01-01",
            "directors": ["A Director"], "standard": "FRS105"}, content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        self.company = r.json()["id"]
        r = self.client.post(f"/api/v1/companies/{self.company}/periods", {
            "start": "2025-04-01", "end": "2026-03-31", "is_first_period": True},
            content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        self.pid = r.json()["id"]

    def put(self, lines, pid=None):
        return self.client.put(f"/api/v1/periods/{pid or self.pid}/trial-balance",
                               {"lines": lines}, content_type="application/json")

    def proceed(self):
        return self.client.post(f"/api/v1/periods/{self.pid}/proceed",
                                {"name": "A Director", "role": "director"}, content_type="application/json")

    def test_save_good_and_proceed(self):
        r = self.put(GOOD).json()
        self.assertEqual(r["issues"], [])
        self.assertEqual(r["difference"], "0.00")
        p = self.proceed()
        self.assertEqual(p.status_code, 200, p.content)
        self.assertEqual(Period.objects.get(pk=self.pid).status, "processing")

    def test_unbalanced_saves_draft_but_blocks_proceed(self):
        r = self.put(GOOD[:-1]).json()
        self.assertEqual(r["issues"][0]["code"], "TB_UNBALANCED")
        p = self.proceed()
        self.assertEqual(p.status_code, 422)
        self.assertEqual(Period.objects.get(pk=self.pid).status, "needs_attention")

    def test_edit_after_proceed_voids_declaration(self):
        self.put(GOOD); self.proceed()
        self.put(GOOD)  # any change -> new version
        d = Declaration.objects.get()
        self.assertIsNotNone(d.voided_at)
        self.assertEqual(Period.objects.get(pk=self.pid).status, "draft")

    def upload(self, content, name="tb.csv"):
        return self.client.post(f"/api/v1/periods/{self.pid}/trial-balance/upload",
                                {"file": SimpleUploadedFile(name, content.encode())})

    def test_upload_ok(self):
        csv = "code,name,debit,credit\n1200,Bank,20000,\n1100,Debtors,10000,\n2000,Creditors,,12000\n3000,Cap,,100\n3100,RE,,17900\n"
        r = self.upload(csv)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(r.json()["saved"])

    def test_upload_unknown_and_duplicate_codes_store_nothing(self):
        csv = "code,name,debit,credit\n1200,Bank,20000,\n1200,Bank,1,\n9999,X,,20001\n"
        r = self.upload(csv)
        self.assertEqual(r.status_code, 422)
        found = {i["code"] for i in r.json()["issues"]}
        self.assertTrue({"TB_DUPLICATE_CODE", "TB_UNKNOWN_CODE"} <= found)
        self.assertEqual(Period.objects.get(pk=self.pid).trial_balances.count(), 0)

    def test_upload_rejects_excel_and_bad_columns(self):
        self.assertEqual(self.upload("x", "tb.xlsx").status_code, 422)
        self.assertEqual(self.upload("code,amount\n1200,5\n").status_code, 422)

    def test_opening_balance_mismatch_blocks_until_resolved(self):
        # prior year closing: bank 100 debit
        prior = Period.objects.create(company_id=self.company, start="2024-04-01", end="2025-03-31",
                                      standard="FRS105", is_first_period=True)
        self.put([{"code": "1200", "debit": "100"}, {"code": "3000", "credit": "100"}], pid=prior.id)
        cur = Period.objects.get(pk=self.pid)
        cur.is_first_period = False; cur.prior_period = prior; cur.save()
        lines = [{"code": "1200", "debit": "150", "prior_year": "90"}, {"code": "3000", "credit": "150"}]
        self.put(lines)
        p = self.proceed()
        self.assertEqual(p.status_code, 422)
        self.assertIn("TB_OPENING_MISMATCH", [i["code"] for i in p.json()["issues"]])
        cur.opening_resolution = "Prior-year audit adjustment agreed with accountant"; cur.save()
        self.assertEqual(self.proceed().status_code, 200)
