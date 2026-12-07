import os


def edit(p, pairs):
    s = open(p).read()
    for a, b in pairs:
        assert s.count(a) == 1, f"{p}: expected text found {s.count(a)} times, needs exactly 1:\n{a[:70]}"
        s = s.replace(a, b)
    open(p, "w").write(s)
    print("done", p)


edit("personal/rule_schema.py", [
('OPTIONAL = {("student_loan", "plan5")}',
 'OPTIONAL = {("student_loan", "plan5"), ("cgt", "res_lower"), ("cgt", "res_higher"), ("cgt", "early_lower"), ("cgt", "early_higher")}'),
('''        ("exempt", "Annual exempt amount £", "money"), ("lower", "Rate within the basic band", "rate"), ("higher", "Rate above the basic band", "rate")]),''',
'''        ("exempt", "Annual exempt amount £", "money"), ("lower", "Rate within the basic band (other assets)", "rate"), ("higher", "Rate above the basic band (other assets)", "rate"),
        ("res_lower", "Residential property: rate within the basic band (empty = same as other assets)", "rate"),
        ("res_higher", "Residential property: rate above the basic band (empty = same as other assets)", "rate"),
        ("early_lower", "Other assets before the mid-year rate change: rate within the basic band (empty = no change that year)", "rate"),
        ("early_higher", "Other assets before the mid-year rate change: rate above the basic band (empty = no change that year)", "rate")]),'''),
('''    if kind == "hicbc" and D(out["per_step"]) <= 0:''',
'''    if kind == "cgt":
        for a, b in (("res_lower", "res_higher"), ("early_lower", "early_higher")):
            if (out[a] is None) != (out[b] is None):
                raise RuleError("Enter both rates of a pair, or leave both empty.")
        if D(out["lower"]) > D(out["higher"]):
            raise RuleError("The rate within the basic band cannot be higher than the rate above it.")
    if kind == "hicbc" and D(out["per_step"]) <= 0:'''),
('''        return {"exempt": d("exempt"), "lower": d("lower"), "higher": d("higher")}
    if kind == "corporation_tax":''',
'''        o = lambda k: None if v.get(k) in (None, "") else D(v[k])
        return {"exempt": d("exempt"), "lower": d("lower"), "higher": d("higher"),
                "res": None if o("res_lower") is None else (o("res_lower"), o("res_higher")),
                "early": None if o("early_lower") is None else (o("early_lower"), o("early_higher"))}
    if kind == "corporation_tax":'''),
])

s = open("personal/rules.py").read()
a = s.index("# 2024-25 is supported only")
b = s.index("def _label(y):")
s = s[:a] + s[b:]
a = s.index("def cgt_for(")
s = s[:a] + '''def cgt_for(start_year):
    row = _row("cgt", start_year, "Capital Gains Tax rates")
    if row is None:
        raise RulesNotLoaded(f"Capital Gains Tax rates for {start_year}-{str(start_year + 1)[2:]} are not loaded yet, so this case is blocked.")
    from .rule_schema import build
    return build("cgt", start_year, row)
'''
open("personal/rules.py", "w").write(s)
print("done personal/rules.py")

edit("personal/entries.py", [
('''    "capital_gains": ("Capital gains in the year (total gains, before losses)", "cgt_gain", False),''',
'''    "capital_gains": ("Capital gains in the year: other assets, not residential property (before losses)", "cgt_gain", False),
    "capital_gains_res": ("Capital gains in the year: residential property (before losses)", "cgt_gain_res", False),
    "capital_gains_early": ("Capital gains at the earlier rates: other assets sold before the mid-year rate change (2024-25: before 30 October 2024)", "cgt_gain_early", False),'''),
('    se_t = se_e = sl = ga = pn = cb = cg = cl = pi = pe = D("0.00")',
 '    se_t = se_e = sl = ga = pn = cb = cg = cg_res = cg_early = cl = pi = pe = D("0.00")'),
('''        elif group == "cgt_loss":''',
'''        elif group == "cgt_gain_res":
            cg_res += amount
        elif group == "cgt_gain_early":
            cg_early += amount
        elif group == "cgt_loss":'''),
('"cgt_gains": cg, "cgt_losses": cl,', '"cgt_gains": cg, "cgt_gains_res": cg_res, "cgt_gains_early": cg_early, "cgt_losses": cl,'),
])

edit("personal/views.py", [
('totals["cgt_gains"], totals["cgt_losses"], ty.cgt_all_after_30_oct)',
 'totals["cgt_gains"], totals["cgt_losses"], ty.cgt_all_after_30_oct,\n                 totals["cgt_gains_res"], totals["cgt_gains_early"])'),
])

s = open("personal/other_taxes.py").read()
a = s.index("def cgt(")
b = s.index("def property_profit(")
new = '''def cgt(start_year, taxable_income, basic_limit, gains, losses, all_after_30_oct=False, res_gains=D("0"), early_gains=D("0")):
    """Capital Gains Tax. gains = other assets, res_gains = residential property, early_gains = other assets sold before the
    mid-year rate change (2024-25: before 30 October 2024). Order of set-off follows HMRC's SA108 notes for 2024-25:
    losses and the annual exempt amount go against the gains with the highest rates first; the unused basic rate band is
    used by the gains with the lowest rates first. Not supported: Business Asset Disposal Relief, carried interest, losses brought forward.
    taxable_income = income after the personal allowance."""
    if min(gains, losses, res_gains, early_gains) < 0:
        raise CalcError("Capital gains and losses cannot be negative.")
    total_gains = gains + res_gains + early_gains
    if total_gains == 0 and losses == 0:
        return {"tax": D("0.00"), "gains": total_gains, "losses": losses, "net_gain": D("0.00"), "exempt_used": D("0.00"),
                "taxable_gain": D("0.00"), "at_lower": D("0.00"), "at_higher": D("0.00"), "lower_rate": D("0"), "higher_rate": D("0"),
                "loss_carried_forward": D("0.00"), "lines": [], "notes": []}
    rules = R.cgt_for(start_year)
    main = (rules["lower"], rules["higher"])
    classes = []
    if gains:
        if rules["early"] is not None and not all_after_30_oct:
            raise CalcError("This year's Capital Gains Tax rates changed part-way through the year. Say that all the other-asset gains were after the "
                            "change (tick the box on the tax year), or enter the earlier ones as gains at the earlier rates. Otherwise this case is blocked.")
        classes.append({"name": "Other assets", "gains": gains, "rates": main})
    if res_gains:
        classes.append({"name": "Residential property", "gains": res_gains, "rates": rules["res"] or main})
    if early_gains:
        if rules["early"] is None:
            raise CalcError("No earlier rates are saved for this tax year, so gains at the earlier rates cannot be calculated. This case is blocked.")
        classes.append({"name": "Other assets, earlier rates", "gains": early_gains, "rates": rules["early"]})
    net = max(D("0"), total_gains - losses)
    carried = max(D("0"), losses - total_gains)
    exempt_used = min(net, rules["exempt"])
    pool = min(losses, total_gains) + exempt_used
    for c in sorted(classes, key=lambda c: (c["rates"][1], c["rates"][0]), reverse=True):
        used = min(c["gains"], pool)
        pool -= used
        c["taxable"] = c["gains"] - used
    room = max(D("0"), basic_limit - taxable_income)
    at_lower = at_higher = tax = D("0")
    lines = []
    for c in sorted(classes, key=lambda c: (c["rates"][0], c["rates"][1])):
        lo = min(c["taxable"], room)
        room -= lo
        hi = c["taxable"] - lo
        at_lower += lo
        at_higher += hi
        tax += lo * c["rates"][0] + hi * c["rates"][1]
        lines.append({"class": c["name"], "gain": str(c["gains"]), "taxable": str(c["taxable"]), "at_lower": str(lo), "at_higher": str(hi),
                      "lower_rate": str(c["rates"][0]), "higher_rate": str(c["rates"][1])})
    tax = money(tax)
    notes = ["REVIEW: Capital Gains Tax basic rate band (gains stacked on top of taxable income) and rounding to be confirmed against HMRC's "
             "calculation specification. Business Asset Disposal Relief, carried interest, losses brought forward and 60-day property reporting are not handled."]
    if carried:
        notes.append(f"Losses of £{carried:,.2f} are more than the gains and can be carried forward (not saved yet).")
    return {"tax": tax, "gains": total_gains, "losses": losses, "net_gain": net, "exempt_used": exempt_used, "taxable_gain": net - exempt_used,
            "at_lower": at_lower, "at_higher": at_higher, "lower_rate": main[0], "higher_rate": main[1],
            "loss_carried_forward": carried, "lines": lines, "notes": notes}


'''
open("personal/other_taxes.py", "w").write(s[:a] + new + s[b:])
print("done personal/other_taxes.py")

edit("frontend/pages/tax-years/[id].vue", [
('<label>Capital gains: all sold on or after 30 Oct 2024?</label>',
 '<label>Capital gains on other assets: all sold on or after 30 Oct 2024? (if not, enter the earlier ones as "at the earlier rates")</label>'),
])

p = "personal/tests/test_cgt.py"
if os.path.exists(p):
    s = open(p).read()
    s = s.replace("    def test_2024_blocked_without_flag(self):\n        with self.assertRaises(RulesNotLoaded):",
                  "    def test_2024_blocked_without_flag(self):\n        with self.assertRaises(CalcError):")
    open(p, "w").write(s)
    print("done", p)
else:
    print("skipped (file not in your folder)", p)
print("ALL DONE")