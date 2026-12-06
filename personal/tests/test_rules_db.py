import json

from django.contrib.auth import get_user_model
from django.test import TestCase

from personal.models import RuleSet
from personal.rules import RulesNotLoaded, cgt_for, hicbc_for, nic_rules_for, rules_for, student_loan_for, blind_allowance_for
from users.models import Profile
from users.tokens import make_token

SRC = "https://www.gov.uk/example"


def staff_header():
    u, _ = get_user_model().objects.get_or_create(username="staffer2")
    Profile.objects.get_or_create(user=u, defaults={"role": "staff"})
    return {"HTTP_AUTHORIZATION": "Bearer " + make_token(u, "access")}


def sl_body(**kw):
    b = {"values": {"plan1": "25000", "plan2": "28000", "plan4": "32000", "postgraduate": "21000"}, "source": SRC, "confirmed": True}
    b.update(kw)
    return b


class StartingValuesTests(TestCase):
    def test_starting_years_are_in_the_table_and_work(self):
        self.assertEqual(rules_for(2025).personal_allowance, 12570)
        self.assertEqual(rules_for(2025).scottish_bands[-1][1], None)
        self.assertEqual(nic_rules_for(2024).class2_compulsory, False)
        self.assertEqual(student_loan_for(2024)["plan2"], 27295)
        self.assertEqual(blind_allowance_for(2023), 2870)
        self.assertEqual(hicbc_for(2025)[0], 60000)
        self.assertEqual(cgt_for(2025)["exempt"], 3000)

    def test_missing_year_is_blocked_not_guessed(self):
        with self.assertRaises(RulesNotLoaded):
            rules_for(2021)
        with self.assertRaises(RulesNotLoaded):
            nic_rules_for(2022)

    def test_unconfirmed_row_blocks_the_calculation(self):
        RuleSet.objects.filter(kind="income_tax", start_year=2025).update(confirmed=False)
        with self.assertRaises(RulesNotLoaded) as cm:
            rules_for(2025)
        self.assertIn("not confirmed", str(cm.exception))


class RulesApiTests(TestCase):
    url = "/api/v1/rules/student_loan/2026"

    def put(self, body, url=None, **extra):
        return self.client.put(url or self.url, json.dumps(body), content_type="application/json", **extra)

    def test_index_lists_kinds_and_years(self):
        j = self.client.get("/api/v1/rules").json()
        self.assertTrue(j["can_edit"])
        self.assertEqual({k["kind"] for k in j["kinds"]}, {"income_tax", "nic", "student_loan", "blind_allowance", "hicbc", "cgt"})
        self.assertEqual([y["year"] for y in j["years"]["income_tax"]], [2025, 2024, 2023])

    def test_admin_adds_a_new_year_and_the_calculation_uses_it(self):
        self.assertEqual(self.put(sl_body()).status_code, 200)
        self.assertEqual(student_loan_for(2026)["plan1"], 25000)
        self.assertEqual(student_loan_for(2025)["plan1"], 26065)     # other years are untouched

    def test_new_year_for_income_tax_is_used_for_that_year_only(self):
        v = RuleSet.objects.get(kind="income_tax", start_year=2025).values
        v = dict(v, personal_allowance="13000.00")
        r = self.put({"values": v, "source": SRC, "confirmed": True}, "/api/v1/rules/income_tax/2026")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(rules_for(2026).personal_allowance, 13000)
        self.assertEqual(rules_for(2025).personal_allowance, 12570)

    def test_changing_a_year_keeps_the_old_version(self):
        self.put(sl_body())
        self.put(sl_body(values={"plan1": "26000", "plan2": "28000", "plan4": "32000", "postgraduate": "21000"}))
        row = RuleSet.objects.get(kind="student_loan", start_year=2026)
        self.assertEqual(row.version, 2)
        self.assertEqual(row.history[0]["values"]["plan1"], "25000.00")
        self.assertEqual(self.client.get(self.url).json()["history"][0]["version"], 1)

    def test_unconfirmed_save_is_stored_but_blocks_use(self):
        self.put(sl_body(confirmed=False))
        with self.assertRaises(RulesNotLoaded):
            student_loan_for(2026)

    def test_bad_values_are_refused(self):
        bad = [sl_body(values={"plan1": "abc", "plan2": "1", "plan4": "1", "postgraduate": "1"}),
               sl_body(values={"plan1": "-5", "plan2": "1", "plan4": "1", "postgraduate": "1"}),
               sl_body(values={"plan1": "1.234", "plan2": "1", "plan4": "1", "postgraduate": "1"}),
               sl_body(values={"plan1": "1"}),
               sl_body(source="not a link"), sl_body(source=""), sl_body(confirmed="yes")]
        for b in bad:
            self.assertEqual(self.put(b).status_code, 400, b)
        self.assertFalse(RuleSet.objects.filter(kind="student_loan", start_year=2026).exists())

    def test_rate_checks(self):
        v = dict(RuleSet.objects.get(kind="cgt", start_year=2025).values)
        for bad in ({"lower": "1.5"}, {"lower": "-0.1"}, {"lower": "0.12345"}):
            r = self.put({"values": dict(v, **bad), "source": SRC, "confirmed": True}, "/api/v1/rules/cgt/2026")
            self.assertEqual(r.status_code, 400, bad)

    def test_income_tax_cross_checks_and_bands(self):
        v = dict(RuleSet.objects.get(kind="income_tax", start_year=2025).values)
        url = "/api/v1/rules/income_tax/2026"
        ok = lambda vals: self.put({"values": vals, "source": SRC, "confirmed": True}, url).status_code
        self.assertEqual(ok(dict(v, ruk_basic="0.50")), 400)                       # basic above higher
        self.assertEqual(ok(dict(v, additional_start="1000")), 400)                # additional below basic limit
        b = [dict(x) for x in v["scottish_bands"]]
        self.assertEqual(ok(dict(v, scottish_bands=b[:-1] + [dict(b[-1], upper="999999")])), 400)   # last band must be open
        self.assertEqual(ok(dict(v, scottish_bands=[dict(b[0], upper=None)] + b[1:])), 400)         # only last can be open
        swapped = b[:]; swapped[0], swapped[1] = swapped[1], swapped[0]
        self.assertEqual(ok(dict(v, scottish_bands=swapped)), 400)                 # limits must go up
        self.assertEqual(ok(v), 200)

    def test_nic_lower_must_be_below_upper(self):
        v = dict(RuleSet.objects.get(kind="nic", start_year=2025).values, class4_lower="60000")
        r = self.put({"values": v, "source": SRC, "confirmed": True}, "/api/v1/rules/nic/2026")
        self.assertEqual(r.status_code, 400)

    def test_staff_can_read_but_not_change(self):
        s = staff_header()
        self.assertEqual(self.client.get("/api/v1/rules", **s).status_code, 200)
        self.assertFalse(self.client.get("/api/v1/rules", **s).json()["can_edit"])
        self.assertEqual(self.put(sl_body(), **s).status_code, 403)
        self.assertFalse(RuleSet.objects.filter(kind="student_loan", start_year=2026).exists())

    def test_unknown_kind_and_year_range(self):
        self.assertEqual(self.client.get("/api/v1/rules/nope/2025").status_code, 404)
        self.assertEqual(self.put(sl_body(), "/api/v1/rules/student_loan/1999").status_code, 400)
        self.assertEqual(self.client.get("/api/v1/rules/student_loan/2010").status_code, 404)

class LoadCheckedRatesTests(TestCase):
    def run_cmd(self):
        from io import StringIO
        from django.core.management import call_command
        out = StringIO()
        call_command("load_checked_rates", stdout=out)
        return out.getvalue()

    def test_rows_are_added_unconfirmed_and_block_use(self):
        self.assertIn("11 rate rows added", self.run_cmd())
        self.assertFalse(RuleSet.objects.filter(updated_by="load_checked_rates", confirmed=True).exists())
        with self.assertRaises(RulesNotLoaded):
            rules_for(2026)
        with self.assertRaises(RulesNotLoaded):
            student_loan_for(2022)

    def test_second_run_changes_nothing_and_existing_rows_are_kept(self):
        RuleSet.objects.create(kind="hicbc", start_year=2022, values={"threshold": "1.00", "per_step": "1.00"}, source=SRC, confirmed=True)
        self.run_cmd()
        self.assertEqual(RuleSet.objects.get(kind="hicbc", start_year=2022).values["threshold"], "1.00")
        self.assertIn("0 rate rows added", self.run_cmd())

    def test_confirming_a_loaded_row_makes_it_usable(self):
        self.run_cmd()
        RuleSet.objects.filter(kind__in=("student_loan", "hicbc"), start_year=2022).update(confirmed=True)
        self.assertEqual(student_loan_for(2022)["plan1"], 20195)
        self.assertEqual(hicbc_for(2022), (50000, 100))