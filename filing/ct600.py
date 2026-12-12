"""CT600 main-form preview built from the tax computation (CT.9).

Box numbers come from HMRC's CT600 (2026) Version 3 form.
Only boxes whose number and label were read from the form are numbered here.
Blocked (not guessed): periods split in two CT periods, because profit per CT period is not split yet.
"""
from decimal import Decimal as D

TWO = D("0.01")


class Ct600Error(Exception):
    pass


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


def build_ct600(period, bridge, charges, turnover, entries=None, index=0):
    if not 0 <= index < len(charges):
        raise Ct600Error("There is no such CT accounting period.")
    c = charges[index]
    multi = len(charges) > 1
    if multi and (bridge.losses_used or bridge.capital_allowances or bridge.balancing_charges):
        raise Ct600Error("Losses, capital allowances and balancing charges in a period split into two CT periods are not worked out for each CT period, "
                         "so this case is blocked.")
    d = c.as_dict()
    parts = d["parts"]
    if len(parts) > 2:
        raise Ct600Error("More than two financial-year rows are not supported on this preview, so this case is blocked.")
    if multi:
        days = [(ch.end - ch.start).days + 1 for ch in charges]
        first_turnover = (turnover * D(days[0]) / D(sum(days))).quantize(TWO)
        turnover_here = first_turnover if index == 0 else turnover - first_turnover
        trading = c.taxable_profits.quantize(TWO)
        losses = D("0.00")
        taxable_here = c.taxable_profits
    else:
        turnover_here = turnover
        trading = bridge.adjusted_profit.quantize(TWO)
        losses = bridge.losses_used.quantize(TWO)
        taxable_here = bridge.taxable_profit
    net_trading = (trading - losses).quantize(TWO)
    m = lambda v: str(D(v).quantize(TWO))
    money = lambda box, label, v: {"box": box, "label": label, "value": m(v), "kind": "money"}
    text = lambda box, label, v: {"box": box, "label": label, "value": str(v), "kind": "text"}
    boxes = [
        money(145, "Total turnover from trade", turnover_here),
        money(155, "Trading profits", max(trading, D("0"))),
        money(160, "Trading losses brought forward set against trading profits", losses),
        money(165, "Net trading profits (155 minus 160)", max(net_trading, D("0"))),
        money(235, "Profits before other deductions and reliefs", max(net_trading, D("0"))),
        money(300, "Profits before qualifying donations and group relief (235 minus 295)", max(net_trading, D("0"))),
        money(315, "Profits chargeable to Corporation Tax", taxable_here),
        text(326, "Number of associated companies in this period", d["associated_companies"]),
    ]
    if any(p["method"] in ("small", "marginal") for p in parts):
        boxes.append(text(329, "Tick: chargeable at the small profits rate or entitled to marginal relief", "Yes"))
    fy = lambda iso: int(iso[:4]) if int(iso[5:7]) >= 4 else int(iso[:4]) - 1
    rate = lambda p: p["rate"].split("%")[0].split(" ")[0]       # "25% less marginal relief" -> "25"
    row_boxes = [(330, 335, 340, 345), (380, 385, 390, 395)]   # first and second financial year, as on the 2026 form
    total_gross = D("0")
    for p, (b_fy, b_amt, b_rate, b_tax) in zip(parts, row_boxes):
        boxes.append(text(b_fy, "Financial year (yyyy)", fy(p["start"])))
        boxes.append(money(b_amt, "Amount of profit", p["profits"]))
        boxes.append({"box": b_rate, "label": "Rate (%)", "value": rate(p), "kind": "text"})
        boxes.append(money(b_tax, "Tax", p["gross_tax"]))
        total_gross += D(p["gross_tax"])
    mr = sum((D(p["marginal_relief"]) for p in parts), D("0"))
    boxes += [
        money(430, "Corporation Tax chargeable", total_gross),
        money(435, "Marginal relief", mr),
        money(440, "Net Corporation Tax liability (430 minus 435)", total_gross - mr),
    ]
    totals, total_notes = build_totals(entries, total_gross - mr)
    boxes += [money(b, label, v) for b, label, v in totals]
    flags = ["Box numbers were checked against HMRC's CT600 (2026) Version 3 form. Each financial year has its own block of boxes: "
             "the first year uses 330 to 345, the second year uses 380 to 395. Deductions in boxes 240 to 290 are not entered.",
             "REVIEW: all profit is treated as trading profit. Non-trade income (e.g. bank interest) is not separated yet.",
             "Nil or loss: this CT600 must still be filed (CT.10)." if taxable_here == 0 else
             "Supplementary pages are not produced; only the supported main-form boxes are shown."]
    flags += ["Boxes 470 to 528 are worked out from box 440 and the boxes typed by hand. A box that has not been typed counts as 0. "
              "Boxes 530 to 615 (credits, tax already paid, tax outstanding) are not worked out."] + total_notes
    if multi:
        flags.append(f"REVIEW: this is CT accounting period {index + 1} of {len(charges)}. A separate CT600 is filed for each. Profit and turnover are shared "
                     "between the periods by the number of days in each.")
    return {"form": "CT600 Version 3", "period": {"start": str(c.start), "end": str(c.end)}, "index": index, "count": len(charges),
            "boxes": boxes, "flags": flags}