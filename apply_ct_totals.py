import pathlib, sys

CT = pathlib.Path("filing/ct600.py")
VIEWS = pathlib.Path("filing/views.py")
FORM = pathlib.Path("frontend/components/Ct600Form.vue")
PAGE = pathlib.Path("frontend/pages/periods/[id].vue")

HELPERS = '''

def _hand(entries, box):
    """A box typed by hand, as Decimal. Not typed means 0. Text that is not an amount blocks the totals."""
    v = ((entries or {}).get(str(box)) or "").strip().replace(",", "").replace("£", "")
    if not v:
        return D("0")
    try:
        return D(v)
    except Exception:
        raise Ct600Error(f"Box {box} must be an amount to work out the totals (it says {v!r}).")


def build_totals(entries, box_440):
    """Boxes 470 to 528 worked out from box 440 and the boxes typed by hand. Boxes not typed count as 0."""
    h = lambda *bs: sum((_hand(entries, b) for b in bs), D("0"))
    b470 = h(445, 450, 465)
    b475 = max(box_440 - b470, D("0"))
    b500 = h(490, 495, 496, 497)
    b510 = b475 + h(480) + b500 + h(501, 502, 505)
    notes = []
    out = [(470, "Total reliefs and deduction in terms of tax (445 + 450 + 465)", b470),
           (475, "Net Corporation Tax liability (440 minus 470)", b475),
           (500, "CFC tax, bank levy, bank surcharge and RPDT payable (490 + 495 + 496 + 497)", b500),
           (510, "Tax chargeable (475 + 480 + 500 + 501 + 502 + 505)", b510)]
    b525 = b510 - h(515)
    b526 = h(471, 474) - h(472, 473)
    if b525 < 0 or b526 < 0:
        notes.append("REVIEW: box 515 is more than box 510, or the coronavirus amounts give a negative total. Boxes 525 and 528 are not worked out; "
                     "enter the repayment boxes by hand.")
    else:
        out += [(525, "Self-assessment of tax payable before restitution tax and coronavirus overpayments (510 minus 515)", b525),
                (526, "Coronavirus support schemes overpayment now due (471 + 474 minus 472 and 473)", b526),
                (528, "Self-assessment of tax payable (525 + 526 + 527)", b525 + b526 + h(527))]
    return out, notes
'''

def sub(path, old, new, marker):
    t = path.read_text()
    if marker in t:
        return True
    if t.count(old) != 1:
        sys.exit(f"Anchor not found exactly once in {path}: {old[:70]!r}")
    path.write_text(t.replace(old, new))
    return False

r = []
r.append(sub(CT, "\n\ndef build_ct600(period, bridge, charges, turnover):", HELPERS + "\n\ndef build_ct600(period, bridge, charges, turnover, entries=None):", "def build_totals"))
r.append(sub(CT,
 '        money(475, "Net Corporation Tax liability (440 minus 470)", c.tax),\n    ]\n',
 '    ]\n    totals, total_notes = build_totals(entries, total_gross - mr)\n'
 '    boxes += [money(b, label, v) for b, label, v in totals]\n', "total_notes = build_totals"))
r.append(sub(CT,
 '    return {"form": "CT600 Version 3", "period"',
 '    flags += ["Boxes 470 to 528 are worked out from box 440 and the boxes typed by hand. A box that has not been typed counts as 0. "\n'
 '              "Boxes 530 to 615 (credits, tax already paid, tax outstanding) are not worked out."] + total_notes\n'
 '    return {"form": "CT600 Version 3", "period"', "] + total_notes"))

r.append(sub(VIEWS,
 "CT600_CALCULATED_BOXES = ({1, 2, 3, 30, 35, 80, 145, 155, 160, 165, 235, 300, 315, 326, 329, 430, 435, 440, 475} | set(range(330, 426)))",
 "CT600_CALCULATED_BOXES = ({1, 2, 3, 30, 35, 80, 145, 155, 160, 165, 235, 300, 315, 326, 329, 430, 435, 440, 470, 475, 500, 510, 525, 526, 528} | set(range(330, 426)))",
 "470, 475, 500, 510"))
r.append(sub(VIEWS,
 '    sales = [r for r in services.rows_of(tb) if str(r["code"]).startswith("4")]\n',
 '    sales = [r for r in services.rows_of(tb)\n'
 '             if getattr(accounts.get(str(r["code"])), "heading_frs105", None) == "turnover"]\n', "heading_frs105\", None) == \"turnover\""))
r.append(sub(VIEWS,
 "        ct600 = build_ct600(period, bridge, charges, turnover)\n",
 "        from .models import PeriodDetails\n"
 "        det = PeriodDetails.objects.filter(period=period).first()\n"
 "        ct600 = build_ct600(period, bridge, charges, turnover, (det.ct600_entries if det else {}) or {})\n", "turnover, (det.ct600_entries"))
r.append(sub(VIEWS, "    # CT600 preview: turnover = sales accounts (codes starting with 4)\n",
 "    # CT600 preview: turnover = accounts under the Turnover heading\n", "accounts under the Turnover heading"))

r.append(sub(FORM, "const CALC = new Set([1, 2, 3, 30, 35, 80, 145, 155, 160, 165, 235, 300, 315, 326, 329, 430, 435, 440, 475])",
 "const CALC = new Set([1, 2, 3, 30, 35, 80, 145, 155, 160, 165, 235, 300, 315, 326, 329, 430, 435, 440, 470, 475, 500, 510, 525, 526, 528])",
 "440, 470, 475, 500"))
r.append(sub(PAGE,
 "so boxes 235 to 475 above are not recalculated.",
 "so boxes 235 to 440 above are not recalculated. The totals in boxes 470 to 528 use what you type here the next time you press Calculate tax.",
 "boxes 235 to 440 above"))
print("Already applied." if all(r) else "Applied.")