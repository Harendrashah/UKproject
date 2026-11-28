"""Turn the JSON body of a capital allowances request into typed arguments."""
from datetime import date

from .checks import parse_amount


def parse_capital_input(c):
    if not isinstance(c, dict):
        raise ValueError("'capital' must be an object.")
    out = {
        "opening_main": parse_amount(c.get("opening_main")),
        "opening_special": parse_amount(c.get("opening_special")),
        "additions": [], "disposals": [],
    }
    if c.get("aia_limit_override") not in (None, ""):
        out["aia_limit_override"] = parse_amount(c["aia_limit_override"])
    for a in c.get("additions", []):
        out["additions"].append({"date": date.fromisoformat(a["date"]), "amount": parse_amount(a["amount"]),
                                 "pool": a.get("pool"), "type": a.get("type"),
                                 "description": a.get("description", "")})
    for x in c.get("disposals", []):
        item = {"date": date.fromisoformat(x["date"]), "proceeds": parse_amount(x["proceeds"]),
                "pool": x.get("pool"), "previously_claimed_fya": bool(x.get("previously_claimed_fya"))}
        if x.get("original_cost") not in (None, ""):
            item["original_cost"] = parse_amount(x["original_cost"])
        out["disposals"].append(item)
    return out
