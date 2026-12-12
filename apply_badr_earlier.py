import pathlib, sys

ENT = pathlib.Path("personal/entries.py")
TAX = pathlib.Path("personal/other_taxes.py")
VIEWS = pathlib.Path("personal/views.py")
PAGE = pathlib.Path("frontend/pages/tax-years/[id].vue")


def sub(path, old, new, marker):
    t = path.read_text()
    if marker in t:
        return True
    if t.count(old) != 1:
        sys.exit(f"Anchor not found exactly once in {path}: {old[:70]!r}")
    path.write_text(t.replace(old, new))
    return False


r = []
r.append(sub(ENT,
 '    "capital_losses": (',
 '    "capital_gains_badr_earlier": ("Gains already claimed with Business Asset Disposal Relief in earlier years (counts against the lifetime limit)", "cgt_badr_earlier", False),\n    "capital_losses": (',
 '"capital_gains_badr_earlier": ('))
r.append(sub(ENT, 'cl_bf = pi = pe = D("0.00")', 'cl_bf = pi = pe = cg_badr_prev = D("0.00")', "pe = cg_badr_prev"))
r.append(sub(ENT,
 '        elif group == "cgt_loss":\n',
 '        elif group == "cgt_badr_earlier":\n            cg_badr_prev += amount\n        elif group == "cgt_loss":\n',
 'group == "cgt_badr_earlier"'))
r.append(sub(ENT, '"cgt_losses": cl,', '"cgt_badr_earlier": cg_badr_prev, "cgt_losses": cl,', '"cgt_badr_earlier": cg_badr_prev'))

r.append(sub(TAX, 'losses_bf=D("0"), badr_gains=D("0")):', 'losses_bf=D("0"), badr_gains=D("0"), badr_earlier=D("0")):', 'badr_earlier=D("0")'))
r.append(sub(TAX, "losses_bf, badr_gains) < 0:", "losses_bf, badr_gains, badr_earlier) < 0:", "badr_gains, badr_earlier) < 0"))
r.append(sub(TAX,
 '        if badr_gains > rules["badr"][1]:\n'
 '            raise CalcError(f"Gains with Business Asset Disposal Relief are above the lifetime limit of £{rules[\'badr\'][1]:,.2f}. This case is blocked.")\n',
 '        if badr_gains + badr_earlier > rules["badr"][1]:\n'
 '            raise CalcError(f"Gains with Business Asset Disposal Relief this year (£{badr_gains:,.2f}) plus the amount already claimed in earlier years (£{badr_earlier:,.2f}) "\n'
 '                            f"are above the lifetime limit of £{rules[\'badr\'][1]:,.2f}. This case is blocked.")\n',
 "already claimed in earlier years"))
r.append(sub(TAX, "earlier claims against the lifetime limit are not tracked.", "earlier claims, typed in as an amount, count against the lifetime limit.", "typed in as an amount"))

r.append(sub(VIEWS, 'totals["cgt_gains_badr"])', 'totals["cgt_gains_badr"], totals["cgt_badr_earlier"])', 'totals["cgt_badr_earlier"])'))
r.append(sub(PAGE, "'capital_gains_badr', 'capital_losses'", "'capital_gains_badr', 'capital_gains_badr_earlier', 'capital_losses'", "'capital_gains_badr_earlier'"))
print("Already applied." if all(r) else "Applied.")
