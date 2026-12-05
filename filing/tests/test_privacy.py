import json

from django.contrib.auth import get_user_model
from django.test import TestCase

from filing.models import Company, Period
from personal.models import TaxYear, Taxpayer
from users.models import Profile
from users.tokens import make_token


def staff_header():
    u, _ = get_user_model().objects.get_or_create(username="staffer")
    Profile.objects.get_or_create(user=u, defaults={"role": "staff"})
    return {"HTTP_AUTHORIZATION": "Bearer " + make_token(u, "access")}


class PrivacyTests(TestCase):
    def setUp(self):
        mk = lambda n, num, **kw: Company.objects.create(name=n, number=num, utr="1234567890", registered_address="x",
                                                         incorporation_date="2020-01-01", directors=["A"], standard="FRS105", **kw)
        self.pub = mk("Public Ltd", "11111111", client_code="PUB001")
        self.priv = mk("Secret Ltd", "22222222", client_code="SEC001", privacy="private")
        self.pp = Period.objects.create(company=self.priv, start="2024-04-01", end="2025-03-31", standard="FRS105")
        self.tp = Taxpayer.objects.create(name="Secret Person", date_of_birth="1980-01-01", address="x", utr="1234567890",
                                          nino="AB123456C", privacy="private")
        self.ty = TaxYear.objects.create(taxpayer=self.tp, start_year=2024)
        self.s = staff_header()

    def test_staff_does_not_see_private_clients_in_lists(self):
        names = [r["name"] for r in self.client.get("/api/v1/clients", **self.s).json()["results"]]
        self.assertEqual(names, ["Public Ltd"])
        self.assertEqual([c["name"] for c in self.client.get("/api/v1/companies", **self.s).json()], ["Public Ltd"])
        self.assertEqual(self.client.get("/api/v1/taxpayers", **self.s).json(), [])

    def test_admin_sees_everything(self):
        names = {r["name"] for r in self.client.get("/api/v1/clients").json()["results"]}
        self.assertEqual(names, {"Public Ltd", "Secret Ltd", "Secret Person"})

    def test_staff_gets_404_on_every_private_route(self):
        for u in (f"/api/v1/companies/{self.priv.id}", f"/api/v1/companies/{self.priv.id}/periods",
                  f"/api/v1/periods/{self.pp.id}", f"/api/v1/periods/{self.pp.id}/details",
                  f"/api/v1/periods/{self.pp.id}/accounts-notes", f"/api/v1/taxpayers/{self.tp.id}/tax-years",
                  f"/api/v1/tax-years/{self.ty.id}"):
            self.assertEqual(self.client.get(u, **self.s).status_code, 404, u)
        r = self.client.put(f"/api/v1/periods/{self.pp.id}/details", json.dumps({"accountant_name": "x"}),
                            content_type="application/json", **self.s)
        self.assertEqual(r.status_code, 404)

    def test_staff_can_still_use_public_clients(self):
        self.assertEqual(self.client.get(f"/api/v1/companies/{self.pub.id}", **self.s).status_code, 200)

    def test_home_hides_private_work_from_staff(self):
        d = self.client.get("/api/v1/home", **self.s).json()
        self.assertEqual(d["recent_accounts"], [])
        self.assertEqual((d["clients"]["companies"], d["clients"]["people"]), (1, 0))
        self.assertIsNone(d["self_assessment"])
        a = self.client.get("/api/v1/home").json()
        self.assertEqual(len(a["recent_accounts"]), 1)
        self.assertEqual(a["clients"]["people"], 1)

    def test_only_admin_can_change_privacy(self):
        r = self.client.patch(f"/api/v1/companies/{self.pub.id}", json.dumps({"privacy": "private"}),
                              content_type="application/json", **self.s)
        self.assertEqual(r.status_code, 403)
        self.pub.refresh_from_db()
        self.assertEqual(self.pub.privacy, "public")

    def test_staff_can_still_edit_contact_on_public_client(self):
        r = self.client.patch(f"/api/v1/companies/{self.pub.id}", json.dumps({"email": "a@b.com"}),
                              content_type="application/json", **self.s)
        self.assertEqual(r.status_code, 200, r.content)

    def test_making_client_private_hides_it_from_staff(self):
        self.client.patch(f"/api/v1/companies/{self.pub.id}", json.dumps({"privacy": "private"}), content_type="application/json")
        self.assertEqual(self.client.get(f"/api/v1/companies/{self.pub.id}", **self.s).status_code, 404)