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
        self.assertEqual({k["kind"] for k in j["kinds"]}, {"income_tax", "nic", "student_loan", "blind_allowance", "hicbc", "cgt", "corporation_tax", "allowances"})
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



class CorporationTaxRatesTests(TestCase):
    """Corporation Tax rates come from the rates table, per financial year, and an Admin can change them without code edits."""

    def put(self, year, values, confirmed=True):
        body = json.dumps({"values": values, "source": SRC, "confirmed": confirmed})
        return self.client.put(f"/api/v1/rules/corporation_tax/{year}", body, content_type="application/json")

    def charge(self, start, end, ttp):
        from decimal import Decimal as D
        from filing.tax import compute_charge
        return compute_charge(start, end, D(ttp), 0, D("0")).tax

    def test_starting_rows_are_there(self):
        self.assertTrue(RuleSet.objects.filter(kind="corporation_tax", start_year=2022, confirmed=True).exists())
        row = RuleSet.objects.get(kind="corporation_tax", start_year=2023)
        self.assertEqual(row.values["main_rate"], "0.25")
        self.assertEqual(row.values["upper_limit"], "250000.00")

    def test_new_year_changes_tax_and_old_year_keeps_its_rate(self):
        from datetime import date
        from decimal import Decimal as D
        before = self.charge(date(2026, 4, 1), date(2027, 3, 31), "300000")
        self.assertEqual(before, D("75000.00"))
        r = self.put(2026, {"flat": True, "main_rate": "0.30"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.charge(date(2026, 4, 1), date(2027, 3, 31), "300000"), D("90000.00"))
        self.assertEqual(self.charge(date(2025, 4, 1), date(2026, 3, 31), "300000"), D("75000.00"))

    def test_unconfirmed_row_blocks_the_calculation(self):
        from datetime import date
        from filing.tax import TaxError
        self.put(2026, {"flat": True, "main_rate": "0.30"}, confirmed=False)
        with self.assertRaises(TaxError):
            self.charge(date(2026, 4, 1), date(2027, 3, 31), "1000")

    def test_bad_rows_refused(self):
        full = {"flat": False, "main_rate": "0.25", "small_rate": "0.19", "lower_limit": "50000", "upper_limit": "250000", "mr_fraction": "0.015"}
        for bad in ({"small_rate": "0.30"}, {"lower_limit": "300000"}, {"main_rate": "1.5"}, {"mr_fraction": "x"}):
            self.assertEqual(self.put(2026, dict(full, **bad)).status_code, 400, bad)
        self.assertEqual(self.put(2026, full).status_code, 200)

    def test_staff_cannot_change(self):
        body = json.dumps({"values": {"flat": True, "main_rate": "0.3"}, "source": SRC, "confirmed": True})
        r = self.client.put("/api/v1/rules/corporation_tax/2026", body, content_type="application/json", **staff_header())
        self.assertEqual(r.status_code, 403)\


class AllowancesAndPlan5Tests(TestCase):
    """Allowances, limits and student loan rates are rows per tax year, not code, and Plan 5 is blocked until its threshold is entered."""

    def put(self, kind, year, values, confirmed=True):
        body = json.dumps({"values": values, "source": SRC, "confirmed": confirmed})
        return self.client.put(f"/api/v1/rules/{kind}/{year}", body, content_type="application/json")

    def test_starting_rows_keep_the_old_values(self):
        v = RuleSet.objects.get(kind="allowances", start_year=2025).values
        self.assertEqual((v["trading_allowance"], v["marriage_transfer"], v["class2_weeks"]), ("1000.00", "1260.00", 52))

    def test_changing_one_year_leaves_other_years_alone(self):
        from decimal import Decimal as D
        from personal.other_taxes import se_profit
        v = dict(RuleSet.objects.get(kind="allowances", start_year=2025).values, trading_allowance="2000")
        self.assertEqual(self.put("allowances", 2026, v).status_code, 200)
        self.assertEqual(se_profit(2026, D("5000"), D("0"), True)[0], D("3000"))
        self.assertEqual(se_profit(2025, D("5000"), D("0"), True)[0], D("4000"))

    def test_year_without_a_row_is_blocked(self):
        from decimal import Decimal as D
        from personal.other_taxes import se_profit
        with self.assertRaises(RulesNotLoaded):
            se_profit(2031, D("5000"), D("0"), True)

    def test_bad_allowance_values_refused(self):
        v = dict(RuleSet.objects.get(kind="allowances", start_year=2025).values)
        for bad in ({"class2_weeks": 0}, {"class2_weeks": 54}, {"class2_weeks": "x"}, {"sl_rate": "1.5"}, {"trading_allowance": "-1"}):
            self.assertEqual(self.put("allowances", 2026, dict(v, **bad)).status_code, 400, bad)

    def test_plan5_blocked_until_threshold_entered_then_used(self):
        from decimal import Decimal as D
        from personal.calc import CalcError
        from personal.other_taxes import student_loan
        with self.assertRaises(CalcError):
            student_loan(2025, D("40000"), "plan5", False, D("0"))
        v = dict(RuleSet.objects.get(kind="student_loan", start_year=2025).values, plan5="25000")
        self.assertEqual(self.put("student_loan", 2025, v).status_code, 200)
        r = student_loan(2025, D("40000"), "plan5", False, D("0"))
        self.assertEqual(r["total"], D("1350.00"))


class CgtMixedRatesTests(TestCase):
    """Capital Gains Tax with gains at different rates in one year (2024-25 and residential property)."""

    def cgt(self, year, income, gains, losses, after=False, res="0", early="0"):
        from decimal import Decimal as D
        from personal.other_taxes import cgt
        return cgt(year, D(income), D("37700"), D(gains), D(losses), after, D(res), D(early))

    def test_hmrc_example_2024_25_higher_rate_taxpayer(self):
        from decimal import Decimal as D
        # HMRC SA108 notes: 5,000 before 30 Oct (20%) and 5,000 after (24%), exempt amount 3,000 -> 1,000 + 480
        r = self.cgt(2024, "50000", "5000", "0", True, early="5000")
        self.assertEqual(r["tax"], D("1480.00"))

    def test_basic_band_goes_to_the_lowest_rate_gains_first(self):
        from decimal import Decimal as D
        # room 7,700. Exempt 3,000 comes off the 24% gains first: after = 2,000, early = 5,000.
        # early 5,000 x 10% = 500, then 2,000 x 18% = 360
        r = self.cgt(2024, "30000", "5000", "0", True, early="5000")
        self.assertEqual(r["tax"], D("860.00"))
        self.assertEqual(r["at_higher"], D("0"))

    def test_other_assets_need_a_statement_when_rates_changed_mid_year(self):
        from personal.calc import CalcError
        with self.assertRaises(CalcError):
            self.cgt(2024, "20000", "10000", "0", False)

    def test_earlier_rates_need_a_saved_pair(self):
        from personal.calc import CalcError
        with self.assertRaises(CalcError):
            self.cgt(2025, "20000", "0", "0", False, early="1000")

    def test_residential_property_uses_its_own_rates_and_year_without_row_is_blocked(self):
        from decimal import Decimal as D
        body = json.dumps({"values": {"exempt": "6000", "lower": "0.10", "higher": "0.20", "res_lower": "0.18", "res_higher": "0.28"},
                           "source": SRC, "confirmed": True})
        self.assertEqual(self.client.put("/api/v1/rules/cgt/2023", body, content_type="application/json").status_code, 200)
        # taxable income 50,000 (no basic band left): 16,000 residential - 6,000 exempt = 10,000 x 28%
        self.assertEqual(self.cgt(2023, "50000", "0", "0", False, res="16000")["tax"], D("2800.00"))
        with self.assertRaises(RulesNotLoaded):
            self.cgt(2020, "50000", "1000", "0")

    def test_bad_pairs_refused(self):
        v = {"exempt": "3000", "lower": "0.18", "higher": "0.24", "res_lower": "0.18"}
        body = json.dumps({"values": v, "source": SRC, "confirmed": True})
        self.assertEqual(self.client.put("/api/v1/rules/cgt/2027", body, content_type="application/json").status_code, 400)


class CgtLossesBroughtForwardTests(TestCase):
    def run_cgt(self, gains, losses="0", bf="0", income="50000"):
        from decimal import Decimal as D
        from personal.other_taxes import cgt
        return cgt(2024, D(income), D("37700"), D(gains), D(losses), True, D("0"), D("0"), D(bf))

    def test_brought_forward_losses_only_bring_gain_down_to_the_exempt_amount(self):
        from decimal import Decimal as D
        # gains 10,000, exempt 3,000: only 7,000 of the 20,000 brought forward is used, 13,000 carried on
        r = self.run_cgt("10000", bf="20000")
        self.assertEqual(r["losses_bf_used"], D("7000"))
        self.assertEqual(r["loss_carried_forward"], D("13000"))
        self.assertEqual(r["tax"], D("0.00"))

    def test_losses_of_the_year_are_used_first_in_full(self):
        from decimal import Decimal as D
        # gains 10,000, losses of the year 8,000 -> 2,000 left, below the exempt amount, so no brought forward loss is used
        r = self.run_cgt("10000", losses="8000", bf="5000")
        self.assertEqual(r["losses_bf_used"], D("0"))
        self.assertEqual(r["loss_carried_forward"], D("5000"))

    def test_partly_used_brought_forward_loss_leaves_taxable_gain(self):
        from decimal import Decimal as D
        # gains 20,000, bf 5,000, exempt 3,000: 5,000 used, 12,000 taxed at 24%
        r = self.run_cgt("20000", bf="5000")
        self.assertEqual(r["losses_bf_used"], D("5000"))
        self.assertEqual(r["tax"], D("2880.00"))

    def test_negative_brought_forward_loss_is_refused(self):
        from personal.calc import CalcError
        with self.assertRaises(CalcError):
            self.run_cgt("1000", bf="-1")
