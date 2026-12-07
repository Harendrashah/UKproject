import json

from django.test import TestCase

from filing.models import AccountsNotes, Company, Period
from filing.views import micro_thresholds
import datetime


class NotesScreensTests(TestCase):
    def setUp(self):
        c = Company.objects.create(name="A Ltd", number="12345678", utr="1234567890", registered_address="1 High St",
                                   incorporation_date="2020-01-01", directors=["Ann"], standard="FRS105")
        self.prior = Period.objects.create(company=c, start="2023-04-01", end="2024-03-31", standard="FRS105")
        self.p = Period.objects.create(company=c, start="2024-04-01", end="2025-03-31", standard="FRS105", prior_period=self.prior)
        self.url = f"/api/v1/periods/{self.p.id}/accounts-notes"

    def put(self, body):
        return self.client.put(self.url, json.dumps(body), content_type="application/json")

    def titles(self):
        return {n["key"]: n for n in self.client.get(self.url).json()["note_list"]}

    def test_fresh_list_has_statutory_numbered_and_rest_empty(self):
        t = self.titles()
        self.assertEqual(t["statutory"]["number"], 1)
        self.assertEqual(t["directors_advances"]["content"], "Nothing entered")
        self.assertIsNone(t["directors_advances"]["number"])
        self.assertEqual(t["employees"]["content"], "Nothing entered")

    def test_previous_period_employees_are_offered_never_copied_in(self):
        AccountsNotes.objects.create(period=self.prior, average_employees=3)
        j = self.client.get(self.url).json()
        self.assertEqual(j["note_list"][3]["content"], "Note copied from previous period. Please review.")
        self.assertEqual(j["employees_comparative_suggested"], 3)
        self.assertIsNone(j["average_employees"])            # nothing was stored for this period

    def test_save_and_delete_a_note(self):
        r = self.put({"entries": {"directors_advances": {"advances": "Loan of 500 at 2%", "guarantees": ""}}})
        self.assertEqual(r.status_code, 200, r.content)
        t = self.titles()
        self.assertEqual(t["directors_advances"]["content"], "Entered")
        self.assertEqual(t["directors_advances"]["number"], 2)
        self.put({"entries": {"directors_advances": None}})
        self.assertEqual(self.titles()["directors_advances"]["content"], "Nothing entered")

    def test_entries_are_checked(self):
        self.assertEqual(self.put({"entries": {"made_up": {}}}).status_code, 400)
        self.assertEqual(self.put({"entries": {"commitments": {"capital": 5}}}).status_code, 400)
        self.assertEqual(self.put({"entries": {"commitments": {"nope": "x"}}}).status_code, 400)
        self.assertEqual(self.put({"entries": {"statutory": {"limited_by_guarantee": "yes"}}}).status_code, 400)
        self.assertEqual(self.put({"entries": {"commitments": {"capital": "x" * 3001}}}).status_code, 400)
        self.assertEqual(self.put({"entries": {"employees_comparative": -1}}).status_code, 400)

    def test_saving_one_note_keeps_the_others(self):
        self.put({"entries": {"commitments": {"capital": "Contracted 1000"}}})
        self.put({"entries": {"statutory": {"limited_by_guarantee": True}}})
        e = self.client.get(self.url).json()["entries"]
        self.assertEqual(e["commitments"]["capital"], "Contracted 1000")
        self.assertTrue(e["statutory"]["limited_by_guarantee"])


class MicroThresholdAndFilingRecordTests(TestCase):
    def setUp(self):
        c = Company.objects.create(name="A Ltd", number="12345678", utr="1234567890", registered_address="x",
                                   incorporation_date="2020-01-01", directors=["Ann"], standard="FRS105")
        self.p = Period.objects.create(company=c, start="2025-04-01", end="2026-03-31", standard="FRS105")
        self.url = f"/api/v1/periods/{self.p.id}/details"

    def test_limits_follow_the_year_the_period_begins(self):
        self.assertEqual(micro_thresholds(datetime.date(2025, 4, 5))["turnover"], 632000)
        self.assertEqual(micro_thresholds(datetime.date(2025, 4, 5))["balance_sheet"], 316000)
        self.assertEqual(micro_thresholds(datetime.date(2025, 4, 6))["turnover"], 1000000)
        self.assertEqual(micro_thresholds(datetime.date(2025, 4, 6))["balance_sheet"], 500000)
        # a 1 April 2025 start is before the change, as the 360 Fabrications screen shows
        self.assertEqual(self.client.get(self.url).json()["micro_thresholds"]["turnover"], 632000)

    def test_filing_record_saved_and_checked(self):
        put = lambda b: self.client.put(self.url, json.dumps(b), content_type="application/json")
        r = put({"filing_record": {"companies_house_accepted_at": "2026-08-04T13:00"}})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["filing_record"]["companies_house_accepted_at"], "2026-08-04T13:00")
        self.assertEqual(put({"filing_record": {"companies_house_accepted_at": "not a date"}}).status_code, 400)
        self.assertEqual(put({"filing_record": {"other": "x"}}).status_code, 400)
        put({"filing_record": {"hmrc_attached_at": "2026-07-12T17:50"}})
        fr = self.client.get(self.url).json()["filing_record"]
        self.assertEqual((fr["companies_house_accepted_at"], fr["hmrc_attached_at"]), ("2026-08-04T13:00", "2026-07-12T17:50"))
