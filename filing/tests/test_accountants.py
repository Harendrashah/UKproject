import json

from django.contrib.auth import get_user_model
from django.test import TestCase

from filing.models import Accountant
from users.models import Profile
from users.tokens import make_token


def staff_header():
    u, _ = get_user_model().objects.get_or_create(username="staffer3")
    Profile.objects.get_or_create(user=u, defaults={"role": "staff"})
    return {"HTTP_AUTHORIZATION": "Bearer " + make_token(u, "access")}


class AccountantListTests(TestCase):
    def post(self, body, **kw):
        return self.client.post("/api/v1/accountants", json.dumps(body), content_type="application/json", **kw)

    def test_admin_adds_and_lists_sorted(self):
        self.assertEqual(self.post({"name": "Severn Accounting", "address": "1 High St\nBristol"}).status_code, 201)
        self.post({"name": "Avon & Co", "address": ""})
        names = [a["name"] for a in self.client.get("/api/v1/accountants").json()]
        self.assertEqual(names, ["Avon & Co", "Severn Accounting"])

    def test_staff_can_read_but_not_change(self):
        s = staff_header()
        a = Accountant.objects.create(name="X Ltd", address="y")
        self.assertEqual(self.client.get("/api/v1/accountants", **s).status_code, 200)
        self.assertEqual(self.post({"name": "New"}, **s).status_code, 403)
        r = self.client.put(f"/api/v1/accountants/{a.id}", json.dumps({"name": "Z"}), content_type="application/json", **s)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.delete(f"/api/v1/accountants/{a.id}", **s).status_code, 403)
        self.assertEqual(Accountant.objects.count(), 1)

    def test_name_required_and_unique_ignoring_case(self):
        self.assertEqual(self.post({"name": "  "}).status_code, 400)
        self.post({"name": "Severn Accounting"})
        self.assertEqual(self.post({"name": "severn accounting"}).status_code, 400)

    def test_edit_and_delete(self):
        a = Accountant.objects.create(name="Old", address="a")
        r = self.client.put(f"/api/v1/accountants/{a.id}", json.dumps({"name": "New", "address": "b"}), content_type="application/json")
        self.assertEqual((r.status_code, r.json()["name"]), (200, "New"))
        self.assertEqual(self.client.delete(f"/api/v1/accountants/{a.id}").status_code, 200)
        self.assertEqual(Accountant.objects.count(), 0)

    def test_unsigned_request_is_refused(self):
        from django.test import Client
        self.assertEqual(Client().get("/api/v1/accountants").status_code, 401)
