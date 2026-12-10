"""CT600 main-form preview built from the tax computation (CT.9).

Box numbers come from HMRC's CT600 (2026) Version 3 form.
Only boxes whose number and label were read from the form are numbered here.
Blocked (not guessed): periods split in two CT periods, because profit per CT period is not split yet.
"""
from decimal import Decimal as D

TWO = D("0.01")


class Ct600Error(Exception):
    pass


def build_ct600(period, bridge, charges, turnover):
    if len(charges) != 1:
        raise Ct600Error("This period is split into more than one CT accounting period. A separate CT600 is needed for each, "
                         "and profit per CT period is not split yet, so this case is blocked.")
    c = charges[0]
    d = c.as_dict()
    parts = d["parts"]
    if len(parts) > 2:
        raise Ct600Error("More than two financial-year rows are not supported on this preview, so this case is blocked.")
    trading = bridge.adjusted_profit.quantize(TWO)
    losses = bridge.losses_used.quantize(TWO)
    net_trading = (trading - losses).quantize(TWO)
    m = lambda v: str(D(v).quantize(TWO))
    money = lambda box, label, v: {"box": box, "label": label, "value": m(v), "kind": "money"}
    text = lambda box, label, v: {"box": box, "label": label, "value": str(v), "kind": "text"}
    boxes = [
        money(145, "Total turnover from trade", turnover),
        money(155, "Trading profits", max(trading, D("0"))),
        money(160, "Trading losses brought forward set against trading profits", losses),
        money(165, "Net trading profits (155 minus 160)", max(net_trading, D("0"))),
        money(235, "Profits before other deductions and reliefs", max(net_trading, D("0"))),
        money(300, "Profits before qualifying donations and group relief (235 minus 295)", max(net_trading, D("0"))),
        money(315, "Profits chargeable to Corporation Tax", bridge.taxable_profit),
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
        money(475, "Net Corporation Tax liability (440 minus 470)", c.tax),
    ]
    flags = ["Box numbers were checked against HMRC's CT600 (2026) Version 3 form. Each financial year has its own block of boxes: "
             "the first year uses 330 to 345, the second year uses 380 to 395. Deductions in boxes 240 to 290 are not entered.",
             "REVIEW: all profit is treated as trading profit. Non-trade income (e.g. bank interest) is not separated yet.",
             "Nil or loss: this CT600 must still be filed (CT.10)." if bridge.taxable_profit == 0 else
             "Supplementary pages are not produced; only the supported main-form boxes are shown."]
    return {"form": "CT600 Version 3", "period": {"start": str(c.start), "end": str(c.end)}, "boxes": boxes, "flags": flags}