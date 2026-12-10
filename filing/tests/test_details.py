import json

from django.test import TestCase

from filing.models import Company, Period


class DetailsTests(TestCase):
    def setUp(self):
        c = Company.objects.create(name="A Ltd", number="12345678", utr="1234567890", registered_address="x",
                                   incorporation_date="2020-01-01", directors=["Ann", "Bob"], standard="FRS105")
        self.prior = Period.objects.create(company=c, start="2023-04-01", end="2024-03-31", standard="FRS105")
        self.p = Period.objects.create(company=c, start="2024-04-01", end="2025-03-31", standard="FRS105", prior_period=self.prior)
        self.url = f"/api/v1/periods/{self.p.id}/details"

    def put(self, body):
        return self.client.put(self.url, json.dumps(body), content_type="application/json")

    def test_defaults_come_from_company_record(self):
        j = self.client.get(self.url).json()
        self.assertEqual([d["name"] for d in j["directors"]], ["Ann", "Bob"])
        self.assertTrue(j["directors_from_company_record"])
        self.assertEqual(j["trading_status"], "")
        self.assertEqual(j["comparative"], {"start": "2023-04-01", "end": "2024-03-31"})

    def test_comparative_is_none_without_prior_period(self):
        self.p.prior_period = None; self.p.save()
        self.assertIsNone(self.client.get(self.url).json()["comparative"])

    def test_save_and_read_back(self):
        r = self.put({"accountant_name": "Z & Co", "accountant_address": "1 High St", "trading_status": "trading",
                      "directors": [{"name": "Ann", "appointed": "2020-01-01", "resigned": ""},
                                    {"name": "Bob", "appointed": "2024-06-01", "resigned": "2025-01-31"}]})
        self.assertEqual(r.status_code, 200, r.content)
        j = self.client.get(self.url).json()
        self.assertEqual(j["accountant_name"], "Z & Co")
        self.assertEqual(j["trading_status"], "trading")
        self.assertEqual(j["directors"][1]["resigned"], "2025-01-31")
        self.assertFalse(j["directors_from_company_record"])

    def test_bad_trading_status_refused(self):
        self.assertEqual(self.put({"trading_status": "maybe"}).status_code, 400)

    def test_director_rules(self):
        bad = [
            [{"name": "", "appointed": "", "resigned": ""}],
            [{"name": "Ann"}, {"name": "Ann"}],
            [{"name": "Ann", "appointed": "not-a-date"}],
            [{"name": "Ann", "appointed": "2025-04-01"}],       # after period end
            [{"name": "Ann", "resigned": "2024-03-31"}],        # before period start
            [{"name": "Ann", "appointed": "2024-08-01", "resigned": "2024-07-01"}],
        ]
        for rows in bad:
            self.assertEqual(self.put({"directors": rows}).status_code, 400, rows)

    def test_partial_update_keeps_other_fields(self):
        self.put({"accountant_name": "Z & Co", "trading_status": "dormant"})
        self.put({"accountant_address": "2 Low Rd"})
        j = self.client.get(self.url).json()
        self.assertEqual((j["accountant_name"], j["trading_status"], j["accountant_address"]), ("Z & Co", "dormant", "2 Low Rd"))

    def test_contents_default_ticked_and_saved(self):
        j = self.client.get(self.url).json()
        self.assertEqual(set(j["contents"]), {"cover_sheet", "table_of_contents", "company_information", "directors_report",
                                               "accountants_report", "detailed_income_statement", "draft_watermark", "show_comparatives"})
        # ticked from the start, as in IRIS: everything except the accountants' report and the draft watermark
        self.assertEqual(sorted(k for k, v in j["contents"].items() if v),
                         ["company_information", "cover_sheet", "detailed_income_statement", "directors_report", "show_comparatives", "table_of_contents"])
        r = self.put({"contents": {"cover_sheet": True, "draft_watermark": True, "directors_report": False}})
        self.assertEqual(r.status_code, 200, r.content)
        j = self.client.get(self.url).json()
        self.assertTrue(j["contents"]["cover_sheet"])
        self.assertTrue(j["contents"]["draft_watermark"])
        self.assertFalse(j["contents"]["directors_report"])

    def test_contents_rejects_unknown_or_non_boolean(self):
        self.assertEqual(self.put({"contents": {"made_up": True}}).status_code, 400)
        self.assertEqual(self.put({"contents": {"cover_sheet": "yes"}}).status_code, 400)
        self.assertEqual(self.put({"contents": ["cover_sheet"]}).status_code, 400)

    def test_new_details_fields_round_trip(self):
        r = self.put({"trading_status": "never_traded", "wound_up": True, "incorporated_in": "scotland", "company_secretary": "S Ec"})
        self.assertEqual(r.status_code, 200, r.content)
        j = self.client.get(self.url).json()
        self.assertEqual((j["trading_status"], j["wound_up"], j["incorporated_in"], j["company_secretary"]),
                         ("never_traded", True, "scotland", "S Ec"))

    def test_new_details_fields_validated(self):
        self.assertEqual(self.put({"incorporated_in": "mars"}).status_code, 400)
        self.assertEqual(self.put({"wound_up": "yes"}).status_code, 400)
        self.assertEqual(self.put({"directors": [{"name": "Ann", "gender": "x"}]}).status_code, 400)

    def test_gender_and_added_director_saved(self):
        self.put({"directors": [{"name": "Ann", "gender": "female"}, {"name": "Cy", "appointed": "2024-05-01"}]})
        j = self.client.get(self.url).json()
        self.assertEqual([d["name"] for d in j["directors"]], ["Ann", "Cy"])
        self.assertEqual(j["directors"][0]["gender"], "female")

    def test_standard_can_be_changed_per_period(self):
        self.assertEqual(self.client.get(self.url).json()["standard"], "FRS105")
        self.assertEqual(self.put({"standard": "FRS102_1A"}).status_code, 200)
        self.p.refresh_from_db()
        self.assertEqual(self.p.standard, "FRS102_1A")
        self.assertEqual(self.put({"standard": "FRS999"}).status_code, 400)

    def test_signing_director_can_be_a_director_added_here(self):
        self.put({"directors": [{"name": "Ann"}, {"name": "Cy"}]})
        r = self.client.put(f"/api/v1/periods/{self.p.id}/accounts-notes", json.dumps({"signing_director": "Cy"}),
                            content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        r = self.client.put(f"/api/v1/periods/{self.p.id}/accounts-notes", json.dumps({"signing_director": "Bob"}),
                            content_type="application/json")
        self.assertEqual(r.status_code, 400)

    def test_manual_status_saved_and_validated(self):
        self.assertEqual(self.client.get(self.url).json()["manual_status"], "")
        self.assertEqual(self.put({"manual_status": "approved"}).status_code, 200)
        self.assertEqual(self.client.get(self.url).json()["manual_status"], "approved")
        self.assertEqual(self.put({"manual_status": "done"}).status_code, 400)

    def test_wording_saved_validated_and_merged(self):
        self.assertEqual(self.client.get(self.url).json()["wording"]["cover_sheet"], "")
        self.assertEqual(self.put({"wording": {"cover_sheet": " Hello "}}).status_code, 200)
        self.assertEqual(self.put({"wording": {"directors_report": "Dir text"}}).status_code, 200)
        w = self.client.get(self.url).json()["wording"]
        self.assertEqual((w["cover_sheet"], w["directors_report"], w["accountants_report"]), ("Hello", "Dir text", ""))
        self.assertEqual(self.put({"wording": {"nope": "x"}}).status_code, 400)
        self.assertEqual(self.put({"wording": {"cover_sheet": 5}}).status_code, 400)
        self.assertEqual(self.put({"wording": {"cover_sheet": "x" * 5001}}).status_code, 400)

    def test_comparative_period_can_be_changed(self):
        j = self.client.get(self.url).json()
        self.assertEqual([o["id"] for o in j["prior_options"]], [self.prior.id])
        self.assertEqual(self.put({"prior_period_id": None}).status_code, 200)
        self.assertIsNone(self.client.get(self.url).json()["comparative"])
        self.assertEqual(self.put({"prior_period_id": self.prior.id}).status_code, 200)
        self.p.refresh_from_db()
        self.assertEqual(self.p.prior_period_id, self.prior.id)
        self.assertFalse(self.p.is_first_period)

    def test_comparative_must_be_earlier_period_of_same_company(self):
        other = Company.objects.create(name="B Ltd", number="87654321", utr="1234567890", registered_address="x",
                                       incorporation_date="2020-01-01", directors=["Z"], standard="FRS105")
        op = Period.objects.create(company=other, start="2023-04-01", end="2024-03-31", standard="FRS105")
        self.assertEqual(self.put({"prior_period_id": op.id}).status_code, 400)
        self.assertEqual(self.put({"prior_period_id": self.p.id}).status_code, 400)
        self.assertEqual(self.put({"prior_period_id": 99999}).status_code, 400)
        self.assertEqual(self.put({"prior_period_id": True}).status_code, 400)


    def test_tax_return_record_saves_text_and_date(self):
        r = self.put({"filing_record": {"hmrc_return_accepted_at": "2026-08-04T12:01", "hmrc_irmark": "ABC123"}})
        self.assertEqual(r.status_code, 200, r.content)
        fr = r.json()["filing_record"]
        self.assertEqual((fr["hmrc_return_accepted_at"], fr["hmrc_irmark"]), ("2026-08-04T12:01", "ABC123"))

    def test_receipt_text_saves_and_is_length_limited(self):
        r = self.put({"filing_record": {"hmrc_receipt": "Your return was received."}})
        self.assertEqual(r.json()["filing_record"]["hmrc_receipt"], "Your return was received.")
        self.assertEqual(self.put({"filing_record": {"hmrc_receipt": "x" * 4001}}).status_code, 400)

    def test_irmark_is_not_read_as_a_date_but_is_length_limited(self):
        self.assertEqual(self.put({"filing_record": {"hmrc_irmark": "x" * 61}}).status_code, 400)
        self.assertEqual(self.put({"filing_record": {"hmrc_return_accepted_at": "not a date"}}).status_code, 400)

    def test_ct600_box_typed_by_hand_is_saved_and_can_be_cleared(self):
        r = self.put({"ct600_entries": {"480": "1200.50", "943": "X"}})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["ct600_entries"], {"480": "1200.50", "943": "X"})
        r = self.put({"ct600_entries": {"480": ""}})
        self.assertEqual(r.json()["ct600_entries"], {"943": "X"})

    def test_ct600_calculated_box_cannot_be_typed_by_hand(self):
        for box in ("315", "345", "380", "475", "1"):
            self.assertEqual(self.put({"ct600_entries": {box: "5"}}).status_code, 400, box)

    def test_ct600_entry_is_checked(self):
        self.assertEqual(self.put({"ct600_entries": {"abc": "5"}}).status_code, 400)
        self.assertEqual(self.put({"ct600_entries": {"1000": "5"}}).status_code, 400)
        self.assertEqual(self.put({"ct600_entries": {"480": "1.234"}}).status_code, 400)
        self.assertEqual(self.put({"ct600_entries": {"480": "x" * 201}}).status_code, 400)
        self.assertEqual(self.put({"ct600_entries": ["480"]}).status_code, 400)


class DeleteAccountsTests(TestCase):
    def setUp(self):
        c = Company.objects.create(name="A Ltd", number="12345678", utr="1234567890", registered_address="x",
                                   incorporation_date="2020-01-01", directors=["Ann"], standard="FRS105")
        self.prior = Period.objects.create(company=c, start="2023-04-01", end="2024-03-31", standard="FRS105")
        self.p = Period.objects.create(company=c, start="2024-04-01", end="2025-03-31", standard="FRS105", prior_period=self.prior)
        self.url = f"/api/v1/periods/{self.p.id}/delete"

    def post(self, body, url=None):
        return self.client.post(url or self.url, json.dumps(body), content_type="application/json")

    def test_needs_typed_confirmation(self):
        self.assertEqual(self.post({}).status_code, 400)
        self.assertEqual(self.post({"confirm": "yes"}).status_code, 400)
        self.assertTrue(Period.objects.filter(pk=self.p.id).exists())

    def test_deletes_with_correct_confirmation(self):
        r = self.post({"confirm": "2025-03-31"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(Period.objects.filter(pk=self.p.id).exists())
        self.assertTrue(Period.objects.filter(pk=self.prior.id).exists())

    def test_refused_when_a_later_period_uses_it_as_comparative(self):
        r = self.post({"confirm": "2024-03-31"}, f"/api/v1/periods/{self.prior.id}/delete")
        self.assertEqual(r.status_code, 409)
        self.assertTrue(Period.objects.filter(pk=self.prior.id).exists())

    def test_refused_when_declared(self):
        from filing.models import Declaration, TrialBalance
        tb = TrialBalance.objects.create(period=self.p, version=1)
        Declaration.objects.create(period=self.p, trial_balance=tb, name="Ann", role="director", wording="w")
        self.assertEqual(self.post({"confirm": "2025-03-31"}).status_code, 409)
        self.assertTrue(Period.objects.filter(pk=self.p.id).exists())

    def test_staff_cannot_delete(self):
        from django.contrib.auth import get_user_model
        from users.models import Profile
        from users.tokens import make_token
        u = get_user_model().objects.create(username="staffer")
        Profile.objects.create(user=u, role="staff")
        r = self.client.post(self.url, json.dumps({"confirm": "2025-03-31"}), content_type="application/json",
                             HTTP_AUTHORIZATION="Bearer " + make_token(u, "access"))
        self.assertEqual(r.status_code, 403)
        self.assertTrue(Period.objects.filter(pk=self.p.id).exists())
