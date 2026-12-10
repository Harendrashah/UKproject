"""Adds Business Asset Disposal Relief (BADR) to the Capital Gains Tax calculation."""
import os

def sub(path, old, new):
    s = open(path).read()
    if new in s:
        return False
    assert s.count(old) == 1, (path, old[:60], s.count(old))
    open(path, "w").write(s.replace(old, new))
    return True

done = []
r = "personal/rule_schema.py"
done.append(sub(r, '("cgt", "early_lower"), ("cgt", "early_higher")}', '("cgt", "early_lower"), ("cgt", "early_higher"), ("cgt", "badr_rate"), ("cgt", "badr_limit")}'))
done.append(sub(r, '''(empty = no change that year)", "rate")]),
}''', '''(empty = no change that year)", "rate"),
        ("badr_rate", "Business Asset Disposal Relief rate (empty = relief not entered for this year)", "rate"),
        ("badr_limit", "Business Asset Disposal Relief lifetime limit £ (empty = relief not entered for this year)", "money")]),
}'''))
done.append(sub(r, '''        if D(out["lower"]) > D(out["higher"]):''', '''        if (out["badr_rate"] is None) != (out["badr_limit"] is None):
            raise RuleError("Enter both the relief rate and the lifetime limit, or leave both empty.")
        if D(out["lower"]) > D(out["higher"]):'''))
done.append(sub(r, '''                "early": None if o("early_lower") is None else (o("early_lower"), o("early_higher"))}''', '''                "early": None if o("early_lower") is None else (o("early_lower"), o("early_higher")),
                "badr": None if o("badr_rate") is None else (o("badr_rate"), o("badr_limit"))}'''))
t = "personal/other_taxes.py"
done.append(sub(t, 'early_gains=D("0"), losses_bf=D("0")):', 'early_gains=D("0"), losses_bf=D("0"), badr_gains=D("0")):'))
done.append(sub(t, "Not supported: Business Asset Disposal Relief, carried interest.", "Business Asset Disposal Relief gains are taxed at the relief rate and use up the basic rate band first; earlier claims against the lifetime limit are not tracked. Not supported: carried interest."))
done.append(sub(t, "if min(gains, losses, res_gains, early_gains, losses_bf) < 0:", "if min(gains, losses, res_gains, early_gains, losses_bf, badr_gains) < 0:"))
done.append(sub(t, "total_gains = gains + res_gains + early_gains\n", "total_gains = gains + res_gains + early_gains + badr_gains\n"))
done.append(sub(t, '''    if early_gains:
        if rules["early"] is None:''', '''    if badr_gains:
        if rules["badr"] is None:
            raise CalcError("No Business Asset Disposal Relief rate is saved for this tax year, so gains with the relief cannot be calculated. This case is blocked.")
        if badr_gains > rules["badr"][1]:
            raise CalcError(f"Gains with Business Asset Disposal Relief are above the lifetime limit of £{rules['badr'][1]:,.2f}. This case is blocked.")
        classes.append({"name": "Business Asset Disposal Relief", "gains": badr_gains, "rates": (rules["badr"][0], rules["badr"][0])})
    if early_gains:
        if rules["early"] is None:'''))
done.append(sub(t, 'Business Asset Disposal Relief, carried interest, and 60-day property reporting are not handled."]', 'Earlier lifetime claims for Business Asset Disposal Relief, carried interest, and 60-day property reporting are not handled."]'))
e = "personal/entries.py"
done.append(sub(e, '''    "capital_losses": ("Capital losses in the year",''', '''    "capital_gains_badr": ("Capital gains in the year that qualify for Business Asset Disposal Relief (before losses)", "cgt_gain_badr", False),
    "capital_losses": ("Capital losses in the year",'''))
done.append(sub(e, "cg = cg_res = cg_early = cl = cl_bf", "cg = cg_res = cg_early = cg_badr = cl = cl_bf"))
done.append(sub(e, '''        elif group == "cgt_loss":
            cl += amount''', '''        elif group == "cgt_gain_badr":
            cg_badr += amount
        elif group == "cgt_loss":
            cl += amount'''))
done.append(sub(e, '"cgt_gains_early": cg_early,', '"cgt_gains_early": cg_early, "cgt_gains_badr": cg_badr,'))
done.append(sub("personal/views.py", 'totals["cgt_gains_early"], totals["cgt_losses_bf"])', 'totals["cgt_gains_early"], totals["cgt_losses_bf"], totals["cgt_gains_badr"])'))
done.append(sub("frontend/pages/tax-years/[id].vue", "'capital_gains_early', 'capital_losses',", "'capital_gains_early', 'capital_gains_badr', 'capital_losses',"))

TEST = '''from decimal import Decimal as D
from unittest import mock

from django.test import SimpleTestCase

from personal.calc import CalcError
from personal.other_taxes import cgt
from personal.rule_schema import RuleError, clean


def rules(badr=(D("0.14"), D("1000000"))):
    return {"exempt": D("3000"), "lower": D("0.18"), "higher": D("0.24"), "res": None, "early": None, "badr": badr}


def run(badr_gains, gains="0", income="50000", badr=(D("0.14"), D("1000000"))):
    with mock.patch("personal.other_taxes.R.cgt_for", return_value=rules(badr)):
        return cgt(2025, D(income), D("37700"), D(gains), D("0"), True, D("0"), D("0"), D("0"), D(badr_gains))


class CgtBadrTests(SimpleTestCase):
    def test_relief_gain_is_taxed_at_the_relief_rate_after_the_exempt_amount(self):
        self.assertEqual(run("20000")["tax"], D("2380.00"))

    def test_relief_gain_uses_the_basic_band_first(self):
        self.assertEqual(run("10000", gains="10000", income="20000")["tax"], D("2660.00"))

    def test_no_relief_rate_saved_blocks_the_case(self):
        with self.assertRaises(CalcError):
            run("1000", badr=None)

    def test_gain_above_lifetime_limit_blocks_the_case(self):
        with self.assertRaises(CalcError):
            run("1000001")

    def test_no_relief_gain_changes_nothing(self):
        self.assertEqual(run("0", gains="10000")["tax"], run("0", gains="10000", badr=None)["tax"])


class CgtBadrRuleTests(SimpleTestCase):
    base = {"exempt": "3000", "lower": "0.18", "higher": "0.24"}

    def test_both_relief_values_empty_is_allowed(self):
        self.assertIsNone(clean("cgt", self.base)["badr_rate"])

    def test_both_relief_values_entered_is_allowed(self):
        out = clean("cgt", {**self.base, "badr_rate": "0.18", "badr_limit": "1000000"})
        self.assertEqual((out["badr_rate"], out["badr_limit"]), ("0.18", "1000000.00"))

    def test_only_one_relief_value_is_refused(self):
        with self.assertRaises(RuleError):
            clean("cgt", {**self.base, "badr_rate": "0.18"})
'''
tp = "personal/tests/test_cgt_badr.py"
if not os.path.exists(tp):
    open(tp, "w").write(TEST); done.append(True)
print("Applied." if any(done) else "Already applied.")