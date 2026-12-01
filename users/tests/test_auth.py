from django.contrib.auth import get_user_model
from django.test import TestCase
from django.test.client import Client

from users.models import AuditLog, Profile
from users.tokens import make_token

User = get_user_model()
PW = "Tr1cky-Pass-9x!"


def make_user(name, role="staff", password=PW, active=True):
    u = User.objects.create_user(username=name, password=password, is_active=active)
    Profile.objects.create(user=u, role=role)
    return u


class AuthBase(TestCase):
    def setUp(self):
        self.c = Client()           # plain client: NOT signed in

    def call(self, method, path, body=None, user=None, token=None):
        h = {}
        if user is not None:
            h["HTTP_AUTHORIZATION"] = "Bearer " + make_token(user, "access")
        if token is not None:
            h["HTTP_AUTHORIZATION"] = "Bearer " + token
        f = getattr(self.c, method)
        if body is None:
            return f(path, **h)
        return f(path, body, content_type="application/json", **h)


class LoginTests(AuthBase):
    def test_everything_needs_a_login(self):
        self.assertEqual(self.call("get", "/api/v1/companies").status_code, 401)
        self.assertEqual(self.call("get", "/api/v1/taxpayers").status_code, 401)
        self.assertEqual(self.call("post", "/api/v1/tax/charge", {}).status_code, 401)

    def test_login_then_use_api(self):
        make_user("sam")
        r = self.call("post", "/api/v1/auth/login", {"username": "sam", "password": PW})
        self.assertEqual(r.status_code, 200, r.content)
        j = r.json()
        self.assertEqual(j["user"]["role"], "staff")
        ok = self.call("get", "/api/v1/companies", token=j["access"])
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(self.call("get", "/api/v1/auth/me", token=j["access"]).json()["username"], "sam")

    def test_wrong_password_and_unknown_user_look_the_same(self):
        make_user("sam")
        a = self.call("post", "/api/v1/auth/login", {"username": "sam", "password": "nope"})
        b = self.call("post", "/api/v1/auth/login", {"username": "ghost", "password": "nope"})
        self.assertEqual((a.status_code, a.json()), (b.status_code, b.json()))
        self.assertEqual(a.status_code, 401)

    def test_lockout_after_five_failures_even_with_right_password(self):
        make_user("sam")
        for _ in range(5):
            self.call("post", "/api/v1/auth/login", {"username": "sam", "password": "bad"})
        r = self.call("post", "/api/v1/auth/login", {"username": "sam", "password": PW})
        self.assertEqual(r.status_code, 429)

    def test_disabled_user_cannot_login_or_use_old_token(self):
        u = make_user("sam")
        old = make_token(u, "access")
        u.is_active = False
        u.save()
        self.assertEqual(self.call("post", "/api/v1/auth/login", {"username": "sam", "password": PW}).status_code, 401)
        self.assertEqual(self.call("get", "/api/v1/companies", token=old).status_code, 401)


class TokenTests(AuthBase):
    def test_refresh_token_is_not_an_access_token_and_back(self):
        u = make_user("sam")
        self.assertEqual(self.call("get", "/api/v1/companies", token=make_token(u, "refresh")).status_code, 401)
        r = self.call("post", "/api/v1/auth/refresh", {"refresh": make_token(u, "access")})
        self.assertEqual(r.status_code, 401)
        r = self.call("post", "/api/v1/auth/refresh", {"refresh": make_token(u, "refresh")})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.call("get", "/api/v1/companies", token=r.json()["access"]).status_code, 200)

    def test_expired_and_forged_tokens_are_refused(self):
        u = make_user("sam")
        self.assertEqual(self.call("get", "/api/v1/companies", token=make_token(u, "access", seconds=-10)).status_code, 401)
        self.assertEqual(self.call("get", "/api/v1/companies", token="not.a.token").status_code, 401)
        good = make_token(u, "access")
        self.assertEqual(self.call("get", "/api/v1/companies", token=good[:-3] + "abc").status_code, 401)


class RoleTests(AuthBase):
    def test_staff_cannot_manage_users_or_read_audit(self):
        s = make_user("sam")
        self.assertEqual(self.call("get", "/api/v1/users", user=s).status_code, 403)
        self.assertEqual(self.call("post", "/api/v1/users", {"username": "x", "password": PW}, user=s).status_code, 403)
        self.assertEqual(self.call("get", "/api/v1/audit", user=s).status_code, 403)

    def test_admin_creates_and_edits_users(self):
        a = make_user("boss", "admin")
        r = self.call("post", "/api/v1/users", {"username": "newbie", "password": PW, "role": "staff"}, user=a)
        self.assertEqual(r.status_code, 201, r.content)
        uid = r.json()["id"]
        self.assertEqual(self.call("post", "/api/v1/users", {"username": "NEWBIE", "password": PW}, user=a).status_code, 400)
        self.assertEqual(self.call("post", "/api/v1/users", {"username": "weak", "password": "12345678"}, user=a).status_code, 400)
        self.assertEqual(self.call("post", "/api/v1/users", {"username": "r", "password": PW, "role": "owner"}, user=a).status_code, 400)
        r = self.call("patch", "/api/v1/users/%d" % uid, {"role": "admin"}, user=a)
        self.assertEqual(r.json()["role"], "admin")

    def test_admin_cannot_lock_themselves_out(self):
        a = make_user("boss", "admin")
        r = self.call("patch", "/api/v1/users/%d" % a.id, {"is_active": False}, user=a)
        self.assertEqual(r.status_code, 400)
        r = self.call("patch", "/api/v1/users/%d" % a.id, {"role": "staff"}, user=a)
        self.assertEqual(r.status_code, 400)

    def test_superuser_without_profile_counts_as_admin(self):
        u = User.objects.create_superuser("root", password=PW)
        self.assertEqual(self.call("get", "/api/v1/users", user=u).status_code, 200)

    def test_change_password(self):
        u = make_user("sam")
        self.assertEqual(self.call("post", "/api/v1/auth/change-password",
                                   {"old_password": "wrong", "new_password": "Another-Pass-7y!"}, user=u).status_code, 400)
        self.assertEqual(self.call("post", "/api/v1/auth/change-password",
                                   {"old_password": PW, "new_password": "123"}, user=u).status_code, 400)
        self.assertEqual(self.call("post", "/api/v1/auth/change-password",
                                   {"old_password": PW, "new_password": "Another-Pass-7y!"}, user=u).status_code, 200)
        self.assertEqual(self.call("post", "/api/v1/auth/login", {"username": "sam", "password": "Another-Pass-7y!"}).status_code, 200)


class AuditTests(AuthBase):
    def test_changes_and_logins_are_logged_but_reads_and_bodies_are_not(self):
        s = make_user("sam")
        self.call("post", "/api/v1/auth/login", {"username": "sam", "password": "bad"})
        self.call("post", "/api/v1/auth/login", {"username": "sam", "password": PW})
        self.call("get", "/api/v1/companies", user=s)
        self.call("post", "/api/v1/tax/charge", {"start": "2025-04-01", "end": "2026-03-31", "taxable_profits": "100"}, user=s)
        self.call("post", "/api/v1/tax/charge", {}, token="garbage")          # refused request is logged too
        events = list(AuditLog.objects.values_list("event", "username", "method", "status"))
        self.assertIn(("login_failed", "sam", "POST", 401), events)
        self.assertIn(("login_ok", "sam", "POST", 200), events)
        self.assertIn(("", "sam", "POST", 200), events)
        self.assertIn(("", "", "POST", 401), events)
        self.assertFalse(any(m == "GET" for _, _, m, _ in events))
        self.assertEqual(AuditLog.objects.filter(event="").filter(path__endswith="/auth/login").count(), 0)
        self.assertNotIn("body", [f.name for f in AuditLog._meta.get_fields()])

    def test_admin_can_read_audit(self):
        a = make_user("boss", "admin")
        self.call("post", "/api/v1/tax/charge", {}, user=a)
        r = self.call("get", "/api/v1/audit?limit=5", user=a)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()[0]["username"], "boss")
        self.assertEqual(self.call("get", "/api/v1/audit?limit=abc", user=a).status_code, 400)