"""CT600 main-form preview built from the tax computation (CT.9).

Box numbers come from HMRC's CT600 (2026) Version 3 (gov.uk, checked 28 Nov 2026).
Only boxes whose number AND label were read from the form are numbered here. Marginal relief rows and
the financial-year table are shown without box numbers until they are confirmed against the CT600 Guide.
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
    trading = bridge.adjusted_profit.quantize(TWO)
    losses = bridge.losses_used.quantize(TWO)
    net_trading = (trading - losses).quantize(TWO)
    boxes = [
        {"box": 145, "label": "Total turnover from trade", "value": str(turnover.quantize(TWO))},
        {"box": 155, "label": "Trading profits", "value": str(max(trading, D("0")).quantize(TWO))},
        {"box": 160, "label": "Trading losses brought forward set against trading profits", "value": str(losses)},
        {"box": 165, "label": "Net trading profits (155 minus 160)", "value": str(max(net_trading, D("0")).quantize(TWO))},
        {"box": 315, "label": "Profits chargeable to Corporation Tax", "value": str(bridge.taxable_profit.quantize(TWO))},
        {"box": 475, "label": "Net Corporation Tax liability", "value": str(c.tax)},
    ]
    rows = [{"from": p["start"], "to": p["end"], "days": p["days"], "profits": p["profits"], "rate": p["rate"],
             "tax_before_relief": p["gross_tax"], "marginal_relief": p["marginal_relief"], "tax": p["tax"]}
            for p in c.as_dict()["parts"]]
    flags = ["REVIEW: financial-year table and marginal relief boxes have no box number here yet; confirm against the CT600 Guide.",
             "REVIEW: all profit is treated as trading profit. Non-trade income (e.g. bank interest) is not separated yet.",
             "Nil or loss: this CT600 must still be filed (CT.10)." if bridge.taxable_profit == 0 else
             "Supplementary pages are not produced; only the supported main-form boxes are shown."]
    return {"form": "CT600 (2026) Version 3", "period": {"start": str(c.start), "end": str(c.end)},
            "boxes": boxes, "financial_year_rows": rows, "flags": flags}