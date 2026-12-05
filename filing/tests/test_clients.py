import json

from django.test import TestCase

from filing.models import Company
from personal.models import Taxpayer


def company(name="Acme Widgets Ltd", number="12345678", **kw):
    return Company.objects.create(name=name, number=number, utr="1234567890", registered_address="1 St",
                                  incorporation_date="2022-06-01", directors=["D"], standard="FRS105", **kw)


class ClientCodeTests(TestCase):
    def post(self, **extra):
        body = {"name": "Acme Widgets Ltd", "number": "12345678", "utr": "1234567890", "registered_address": "1 St",
                "incorporation_date": "2022-06-01", "directors": ["D"], "standard": "FRS105"}
        body.update(extra)
        return self.client.post("/api/v1/companies", json.dumps(body), content_type="application/json")

    def test_code_is_made_from_name(self):
        r = self.post()
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["client_code"], "ACM001")

    def test_second_client_with_same_letters_gets_next_number(self):
        self.post()
        r = self.post(name="Acme Two Ltd", number="87654321")
        self.assertEqual(r.json()["client_code"], "ACM002")

    def test_code_cannot_be_chosen_by_the_caller(self):
        r = self.post(client_code="HACK99", privacy="private")
        self.assertEqual(r.json()["client_code"], "ACM001")
        self.assertEqual(r.json()["privacy"], "public")


class ClientListTests(TestCase):
    def setUp(self):
        company("Beta Ltd", "11111111", client_code="BET001", email="b@x.com")
        company("Alpha Ltd", "22222222", client_code="ALP001")
        company("Old Co Ltd", "33333333", client_code="OLD001", client_status="former")
        Taxpayer.objects.create(name="Carol Person", date_of_birth="1985-05-15", address="x", utr="1234567890",
                                nino="AB123456C", client_code="CAR001")

    def get(self, qs=""):
        return self.client.get("/api/v1/clients" + qs)

    def test_lists_companies_and_people_sorted_by_name_without_former(self):
        d = self.get().json()
        self.assertEqual([r["name"] for r in d["results"]], ["Alpha Ltd", "Beta Ltd", "Carol Person"])
        self.assertEqual(d["count"], 3)
        types = {r["name"]: r["client_type"] for r in d["results"]}
        self.assertEqual(types["Alpha Ltd"], "Business")
        self.assertEqual(types["Carol Person"], "Person")

    def test_all_includes_former(self):
        self.assertEqual(self.get("?status=all").json()["count"], 4)

    def test_search_by_name_code_and_email(self):
        self.assertEqual(self.get("?q=alp").json()["count"], 1)
        self.assertEqual(self.get("?q=CAR001").json()["count"], 1)
        self.assertEqual(self.get("?q=b@x").json()["count"], 1)

    def test_paging(self):
        d = self.get("?page_size=15&page=2").json()
        self.assertEqual(d["results"], [])
        self.assertEqual(d["pages"], 1)

    def test_bad_page_size_is_refused(self):
        self.assertEqual(self.get("?page_size=7").status_code, 400)
        self.assertEqual(self.get("?page=abc").status_code, 400)


class CompanyDetailTests(TestCase):
    def setUp(self):
        self.c = company("Beta Ltd", "11111111", client_code="BET001")
        self.c.periods.create(start="2024-04-01", end="2025-03-31", standard="FRS105")

    def test_detail_has_periods_with_honest_stage(self):
        d = self.client.get(f"/api/v1/companies/{self.c.id}").json()
        self.assertEqual(d["code"], "BET001")
        self.assertEqual(d["periods"][0]["accounts_stage"], "Not started")
        self.assertEqual(d["periods"][0]["tax_stage"], "Not started")

    def test_patch_contact_fields(self):
        r = self.client.patch(f"/api/v1/companies/{self.c.id}", json.dumps(
            {"email": "a@b.co", "phone": "0123", "client_status": "prospect"}), content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.c.refresh_from_db()
        self.assertEqual((self.c.email, self.c.phone, self.c.client_status), ("a@b.co", "0123", "prospect"))

    def test_patch_rejects_bad_values(self):
        for body in ({"email": "nope"}, {"client_status": "deleted"}, {"phone": "9" * 31}):
            r = self.client.patch(f"/api/v1/companies/{self.c.id}", json.dumps(body), content_type="application/json")
            self.assertEqual(r.status_code, 400, body)

    def test_patch_cannot_change_client_code(self):
        self.client.patch(f"/api/v1/companies/{self.c.id}", json.dumps({"client_code": "ZZZ"}),
                          content_type="application/json")
        self.c.refresh_from_db()
        self.assertEqual(self.c.client_code, "BET001")

    def test_admin_can_change_privacy_with_valid_value_only(self):
        r = self.client.patch(f"/api/v1/companies/{self.c.id}", json.dumps({"privacy": "private"}), content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        self.c.refresh_from_db()
        self.assertEqual(self.c.privacy, "private")
        r = self.client.patch(f"/api/v1/companies/{self.c.id}", json.dumps({"privacy": "secret"}), content_type="application/json")
        self.assertEqual(r.status_code, 400)


class HomeTests(TestCase):
    def test_empty_home(self):
        d = self.client.get("/api/v1/home").json()
        self.assertEqual(d["recent_accounts"], [])
        self.assertIsNone(d["self_assessment"])

    def test_home_lists_recent_periods_and_sa_counts(self):
        c = company("Beta Ltd", "11111111", client_code="BET001")
        c.periods.create(start="2024-04-01", end="2025-03-31", standard="FRS105")
        t = Taxpayer.objects.create(name="C P", date_of_birth="1985-05-15", address="x", utr="1234567890", nino="AB123456C")
        t.tax_years.create(start_year=2024)
        d = self.client.get("/api/v1/home").json()
        self.assertEqual(d["recent_accounts"][0]["client_code"], "BET001")
        self.assertEqual(d["self_assessment"]["label"], "2024/25")
        self.assertEqual(d["self_assessment"]["counts"], {"draft": 1})
        self.assertEqual(d["clients"], {"companies": 1, "people": 1})