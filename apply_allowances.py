import os

def edit(p, pairs):
    s = open(p).read()
    for a, b in pairs:
        assert s.count(a) == 1, f"{p}: yo text ek palta pani milena ya dui palta milyo:\n{a[:70]}"
        s = s.replace(a, b)
    open(p, "w").write(s)
    print("done", p)

# ---------- personal/rule_schema.py
edit("personal/rule_schema.py", [
('# (key, label, type)  type: money | rate | bool | bands',
 '# (key, label, type)  type: money | rate | int | bool | bands\nOPTIONAL = {("student_loan", "plan5")}   # may be left empty; using it then blocks the case'),
('("plan4", "Plan 4 annual threshold £", "money"), ("postgraduate", "Postgraduate annual threshold £", "money")]),',
 '("plan4", "Plan 4 annual threshold £", "money"), ("plan5", "Plan 5 annual threshold £ (leave empty if not entered yet)", "money"),\n        ("postgraduate", "Postgraduate annual threshold £", "money")]),\n    "allowances": ("Other allowances and limits", [\n        ("trading_allowance", "Trading allowance £", "money"), ("property_allowance", "Property allowance £", "money"),\n        ("marriage_transfer", "Marriage Allowance amount transferred £", "money"),\n        ("marriage_reduction_rate", "Marriage Allowance tax reduction rate", "rate"),\n        ("poa_min", "No payments on account if the relevant amount is below £", "money"),\n        ("poa_source_limit", "No payments on account if more than this share was collected at source", "rate"),\n        ("sl_rate", "Student loan repayment rate (Plans 1, 2, 4, 5)", "rate"),\n        ("sl_rate_postgrad", "Postgraduate loan repayment rate", "rate"),\n        ("class2_weeks", "Weeks of Class 2 in a year", "int")]),'),
('''    for key, label, typ in fields:
        v = values.get(key)
        if typ == "money":''',
'''    for key, label, typ in fields:
        v = values.get(key)
        if (kind, key) in OPTIONAL and (v is None or str(v).strip() == ""):
            out[key] = None
            continue
        if typ == "int":
            d = _dec(v, label)
            if d != d.to_integral_value() or d < 1 or d > 53:
                raise RuleError(f"{label}: enter a whole number from 1 to 53.")
            out[key] = int(d)
        elif typ == "money":'''),
('''    if kind == "hicbc" and D(out["per_step"]) <= 0:''',
'''    if kind == "allowances":
        for k in ("marriage_reduction_rate", "poa_source_limit", "sl_rate", "sl_rate_postgrad"):
            if D(out[k]) > 1:
                raise RuleError("Rates must be 1 or less (for example 0.09 for 9%).")
    if kind == "hicbc" and D(out["per_step"]) <= 0:'''),
('''        return {k: d(k) for k in ("plan1", "plan2", "plan4", "postgraduate")}''',
'''        out = {k: d(k) for k in ("plan1", "plan2", "plan4", "postgraduate")}
        out["plan5"] = None if v.get("plan5") in (None, "") else d("plan5")
        return out
    if kind == "allowances":
        out = {k: d(k) for k in ("trading_allowance", "property_allowance", "marriage_transfer", "marriage_reduction_rate",
                                 "poa_min", "poa_source_limit", "sl_rate", "sl_rate_postgrad")}
        out["class2_weeks"] = int(v["class2_weeks"])
        return out'''),
])

# ---------- personal/rules.py
s = open("personal/rules.py").read()
a = s.index("CLASS2_WEEKS = 52"); b = s.index("# 2024-25 is supported only")
s = s[:a] + s[b:]
marker = "def blind_allowance_for(start_year):"
assert s.count(marker) == 1
s = s.replace(marker, '''def allowances_for(start_year):
    row = _row("allowances", start_year, "Allowances and limits")
    if row is None:
        raise RulesNotLoaded(f"Allowances and limits (trading and property allowance, Marriage Allowance, payments on account, student loan rates) "
                             f"for {start_year}-{str(start_year + 1)[2:]} are not loaded yet, so this case is blocked.")
    from .rule_schema import build
    return build("allowances", start_year, row)


def blind_allowance_for(start_year):''')
open("personal/rules.py", "w").write(s)
print("done personal/rules.py")

# ---------- personal/calc.py
edit("personal/calc.py", [
("from .rules import MARRIAGE_REDUCTION_RATE, MARRIAGE_TRANSFER, blind_allowance_for, rules_for",
 "from .rules import allowances_for, blind_allowance_for, rules_for"),
('''        pa = max(D("0"), pa - MARRIAGE_TRANSFER)
        extras["marriage_allowance_transferred_out"] = MARRIAGE_TRANSFER
        notes.append("Marriage Allowance: £1,260 of the personal allowance is transferred to the partner.")''',
'''        mt = allowances_for(start_year)["marriage_transfer"]
        pa = max(D("0"), pa - mt)
        extras["marriage_allowance_transferred_out"] = mt
        notes.append(f"Marriage Allowance: £{mt:,.0f} of the personal allowance is transferred to the partner.")'''),
('''        red = min(total_tax, MARRIAGE_TRANSFER * MARRIAGE_REDUCTION_RATE)''',
'''        al = allowances_for(start_year)
        red = min(total_tax, al["marriage_transfer"] * al["marriage_reduction_rate"])'''),
('''        notes.append("Marriage Allowance: tax reduction of 20% of £1,260 (up to £252), limited to the tax due. "''',
'''        notes.append(f"Marriage Allowance: tax reduction of {al['marriage_reduction_rate']:.0%} of £{al['marriage_transfer']:,.0f} (up to £{al['marriage_transfer'] * al['marriage_reduction_rate']:,.0f}), limited to the tax due. "'''),
])

# ---------- personal/other_taxes.py
edit("personal/other_taxes.py", [
('def se_profit(turnover, expenses, use_trading_allowance):', 'def se_profit(start_year, turnover, expenses, use_trading_allowance):'),
('    ta = R.TRADING_ALLOWANCE\n', '    ta = R.allowances_for(start_year)["trading_allowance"]\n'),
('            c2 = r.class2_weekly * R.CLASS2_WEEKS', '            c2 = r.class2_weekly * R.allowances_for(start_year)["class2_weeks"]'),
('''    th = R.student_loan_for(start_year)
    lines = []
    if plan not in (None, "", "none"):
        if plan not in ("plan1", "plan2", "plan4"):''',
'''    th = R.student_loan_for(start_year)
    al = R.allowances_for(start_year)
    rates = {"plan1": al["sl_rate"], "plan2": al["sl_rate"], "plan4": al["sl_rate"], "plan5": al["sl_rate"], "postgraduate": al["sl_rate_postgrad"]}
    lines = []
    if plan not in (None, "", "none"):
        if plan not in ("plan1", "plan2", "plan4", "plan5"):'''),
('''    out, total = [], D("0")
    for _, key in lines:''',
'''    out, total = [], D("0")
    for _, key in lines:
        if th[key] is None:
            raise CalcError(f"The {key.replace('plan', 'Plan ')} threshold for {start_year}-{str(start_year + 1)[2:]} has not been entered on the Tax rates screen, so this case is blocked.")'''),
('amt = over * R.SL_RATES[key]', 'amt = over * rates[key]'),
('"rate": R.SL_RATES[key], "repayment"', '"rate": rates[key], "repayment"'),
('''    if relevant < R.POA_MIN:
        reason = f"Relevant amount £{money(max(relevant, D('0'))):,} is below £{R.POA_MIN:,.0f}."
    elif base > 0 and deducted_at_source > base * R.POA_SOURCE_LIMIT:
        reason = "More than 80% of the tax was collected at source."''',
'''    al = R.allowances_for(start_year)
    if relevant < al["poa_min"]:
        reason = f"Relevant amount £{money(max(relevant, D('0'))):,} is below £{al['poa_min']:,.0f}."
    elif base > 0 and deducted_at_source > base * al["poa_source_limit"]:
        reason = f"More than {al['poa_source_limit']:.0%} of the tax was collected at source."'''),
('def property_profit(income, expenses, use_allowance):', 'def property_profit(start_year, income, expenses, use_allowance):'),
('    pa = R.PROPERTY_ALLOWANCE\n', '    pa = R.allowances_for(start_year)["property_allowance"]\n'),
])

# ---------- personal/views.py, serializers.py, frontend
edit("personal/views.py", [
('se_profit(totals["se_turnover"]', 'se_profit(ty.start_year, totals["se_turnover"]'),
('property_profit(totals["prop_income"]', 'property_profit(ty.start_year, totals["prop_income"]'),
])
edit("personal/serializers.py", [
('("none", "plan1", "plan2", "plan4"):', '("none", "plan1", "plan2", "plan4", "plan5"):'),
('Choose none, plan1, plan2 or plan4. Plan 5 repayments are not supported for these tax years.', 'Choose none, plan1, plan2, plan4 or plan5.'),
])
edit("frontend/pages/tax-years/[id].vue", [
('<option value="plan4">Plan 4</option>', '<option value="plan4">Plan 4</option><option value="plan5">Plan 5</option>'),
])
edit("frontend/pages/rates.vue", [
("f.type === 'money' || f.type === 'rate'\"", "f.type === 'money' || f.type === 'rate' || f.type === 'int'\""),
])

# ---------- tests that call the old signatures
for p, a, b in (("personal/tests/test_other.py", "se_profit(D(", "se_profit(2025, D("),
                ("personal/tests/test_property.py", "property_profit(D(", "property_profit(2025, D(")):
    if os.path.exists(p):
        s = open(p).read()
        open(p, "w").write(s.replace(a, b))
        print("done", p)
    else:
        print("skipped (file not in your folder)", p)

p = "personal/tests/test_rules_db.py"
s = open(p).read()
old = '"hicbc", "cgt", "corporation_tax"}'
assert s.count(old) == 1
open(p, "w").write(s.replace(old, '"hicbc", "cgt", "corporation_tax", "allowances"}'))
print("done", p)
print("Complete all")