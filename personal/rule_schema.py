"""What each kind of tax rule contains, how a row is checked, and how it is turned into what the calculations use."""
from decimal import Decimal as D, InvalidOperation

from .rules import NicRules, YearRules

MONEY_MAX = D("1000000000")

# (key, label, type)  type: money | rate | bool | bands
KINDS = {
    "income_tax": ("Income tax", [
        ("personal_allowance", "Personal allowance £", "money"), ("taper_start", "Allowance reduces above income of £", "money"),
        ("basic_limit", "Top of basic rate band £ (taxable income)", "money"), ("additional_start", "Additional rate starts above £", "money"),
        ("ruk_basic", "Basic rate", "rate"), ("ruk_higher", "Higher rate", "rate"), ("ruk_additional", "Additional rate", "rate"),
        ("starting_rate_band", "Starting rate for savings band £", "money"),
        ("psa_basic", "Personal savings allowance, basic £", "money"), ("psa_higher", "Personal savings allowance, higher £", "money"),
        ("psa_additional", "Personal savings allowance, additional £", "money"),
        ("dividend_allowance", "Dividend allowance £", "money"),
        ("div_ordinary", "Dividend ordinary rate", "rate"), ("div_upper", "Dividend upper rate", "rate"), ("div_additional", "Dividend additional rate", "rate"),
        ("scottish_bands", "Scottish bands (upper limit of taxable income; empty for the top band)", "bands")]),
    "nic": ("National Insurance (self-employed)", [
        ("class4_lower", "Class 4 lower limit £", "money"), ("class4_upper", "Class 4 upper limit £", "money"),
        ("class4_main_rate", "Class 4 main rate", "rate"), ("class4_upper_rate", "Class 4 rate above the upper limit", "rate"),
        ("class2_weekly", "Class 2 weekly rate £", "money"), ("class2_small_profits", "Class 2 small profits threshold £", "money"),
        ("class2_compulsory", "Class 2 is compulsory", "bool")]),
    "student_loan": ("Student loan thresholds", [
        ("plan1", "Plan 1 annual threshold £", "money"), ("plan2", "Plan 2 annual threshold £", "money"),
        ("plan4", "Plan 4 annual threshold £", "money"), ("postgraduate", "Postgraduate annual threshold £", "money")]),
    "blind_allowance": ("Blind Person's Allowance", [("amount", "Allowance £", "money")]),
    "hicbc": ("High Income Child Benefit Charge", [
        ("threshold", "Charge starts at adjusted net income of £", "money"), ("per_step", "1% of Child Benefit for each £ over the threshold", "money")]),
    "cgt": ("Capital Gains Tax", [
        ("exempt", "Annual exempt amount £", "money"), ("lower", "Rate within the basic band", "rate"), ("higher", "Rate above the basic band", "rate")]),
}


class RuleError(ValueError):
    pass


def _dec(v, label):
    if isinstance(v, bool) or v is None or str(v).strip() == "":
        raise RuleError(f"{label}: enter a number.")
    try:
        d = D(str(v).replace(",", "").strip())
    except InvalidOperation:
        raise RuleError(f"{label}: '{v}' is not a number.")
    if not d.is_finite():
        raise RuleError(f"{label}: '{v}' is not a number.")
    return d


def clean(kind, values):
    """Checks a submitted row and returns it as strings ready to store. Raises RuleError with a plain message."""
    if kind not in KINDS:
        raise RuleError("Unknown kind of rule.")
    if not isinstance(values, dict):
        raise RuleError("values must be an object.")
    out = {}
    for key, label, typ in KINDS[kind][1]:
        v = values.get(key)
        if typ == "money":
            d = _dec(v, label)
            if d < 0 or d > MONEY_MAX or d != d.quantize(D("0.01")):
                raise RuleError(f"{label}: must be 0 or more, with at most 2 decimal places.")
            out[key] = str(d.quantize(D("0.01")))
        elif typ == "rate":
            d = _dec(v, label)
            if d < 0 or d > 1 or d != d.quantize(D("0.0001")):
                raise RuleError(f"{label}: enter it as a decimal between 0 and 1 (for example 0.20 for 20%), with at most 4 decimal places.")
            out[key] = str(d.normalize() if d != 0 else D("0"))
        elif typ == "bool":
            if not isinstance(v, bool):
                raise RuleError(f"{label}: choose yes or no.")
            out[key] = v
        else:  # bands
            if not isinstance(v, list) or not v:
                raise RuleError(f"{label}: add at least one band.")
            rows, last = [], None
            for i, b in enumerate(v, start=1):
                if not isinstance(b, dict):
                    raise RuleError(f"Scottish band {i} is not valid.")
                name = str(b.get("name") or "").strip()
                if not name or len(name) > 30:
                    raise RuleError(f"Scottish band {i} needs a name of up to 30 characters.")
                rate = _dec(b.get("rate"), f"Scottish band {name} rate")
                if rate < 0 or rate > 1:
                    raise RuleError(f"Scottish band {name}: rate must be between 0 and 1.")
                up = b.get("upper")
                is_last = i == len(v)
                if up is None or str(up).strip() == "":
                    if not is_last:
                        raise RuleError(f"Scottish band {name}: only the last band can have no upper limit.")
                    upper = None
                else:
                    upper = _dec(up, f"Scottish band {name} upper limit")
                    if upper <= 0 or upper > MONEY_MAX:
                        raise RuleError(f"Scottish band {name}: upper limit must be more than 0.")
                    if is_last:
                        raise RuleError(f"Scottish band {name}: the last band must have no upper limit.")
                    if last is not None and upper <= last:
                        raise RuleError(f"Scottish band {name}: upper limits must go up from band to band.")
                    last = upper
                rows.append({"name": name, "upper": None if upper is None else str(upper), "rate": str(rate)})
            if len({r["name"] for r in rows}) != len(rows):
                raise RuleError("Scottish band names must be different.")
            out[key] = rows
    # checks across fields
    if kind == "income_tax":
        if not (D(out["ruk_basic"]) <= D(out["ruk_higher"]) <= D(out["ruk_additional"])):
            raise RuleError("The basic, higher and additional rates must go up in that order.")
        if D(out["additional_start"]) <= D(out["basic_limit"]):
            raise RuleError("The additional rate must start above the top of the basic band.")
    if kind == "nic" and D(out["class4_lower"]) >= D(out["class4_upper"]):
        raise RuleError("The Class 4 lower limit must be below the upper limit.")
    if kind == "hicbc" and D(out["per_step"]) <= 0:
        raise RuleError("The 1% step must be more than 0.")
    return out


def build(kind, year, row):
    """Turns a stored row into the object the calculations use."""
    v = row.values
    d = lambda k: D(v[k])
    if kind == "income_tax":
        notes = tuple(n for n in (row.notes or "").splitlines() if n.strip())
        return YearRules(
            start_year=year, personal_allowance=d("personal_allowance"), taper_start=d("taper_start"), basic_limit=d("basic_limit"),
            additional_start=d("additional_start"), ruk_rates=(d("ruk_basic"), d("ruk_higher"), d("ruk_additional")),
            starting_rate_band=d("starting_rate_band"), psa=(d("psa_basic"), d("psa_higher"), d("psa_additional")),
            dividend_allowance=d("dividend_allowance"), dividend_rates=(d("div_ordinary"), d("div_upper"), d("div_additional")),
            scottish_bands=tuple((b["name"], None if b["upper"] is None else D(b["upper"]), D(b["rate"])) for b in v["scottish_bands"]),
            source=row.source, status="enacted", review_notes=notes)
    if kind == "nic":
        return NicRules(year, d("class4_lower"), d("class4_upper"), d("class4_main_rate"), d("class4_upper_rate"),
                        d("class2_weekly"), d("class2_small_profits"), bool(v["class2_compulsory"]))
    if kind == "student_loan":
        return {k: d(k) for k in ("plan1", "plan2", "plan4", "postgraduate")}
    if kind == "blind_allowance":
        return d("amount")
    if kind == "hicbc":
        return (d("threshold"), d("per_step"))
    if kind == "cgt":
        return {"exempt": d("exempt"), "lower": d("lower"), "higher": d("higher")}
    raise RuleError("Unknown kind of rule.")


def from_builtin(kind, obj):
    """Values (as submitted) from a frozen starting row in rules_builtin."""
    if kind == "income_tax":
        return {"personal_allowance": obj.personal_allowance, "taper_start": obj.taper_start, "basic_limit": obj.basic_limit,
                "additional_start": obj.additional_start, "ruk_basic": obj.ruk_rates[0], "ruk_higher": obj.ruk_rates[1],
                "ruk_additional": obj.ruk_rates[2], "starting_rate_band": obj.starting_rate_band, "psa_basic": obj.psa[0],
                "psa_higher": obj.psa[1], "psa_additional": obj.psa[2], "dividend_allowance": obj.dividend_allowance,
                "div_ordinary": obj.dividend_rates[0], "div_upper": obj.dividend_rates[1], "div_additional": obj.dividend_rates[2],
                "scottish_bands": [{"name": n, "upper": u, "rate": r} for n, u, r in obj.scottish_bands]}
    if kind == "nic":
        return {k: getattr(obj, k) for k in ("class4_lower", "class4_upper", "class4_main_rate", "class4_upper_rate",
                                             "class2_weekly", "class2_small_profits", "class2_compulsory")}
    if kind == "student_loan":
        return dict(obj)
    if kind == "blind_allowance":
        return {"amount": obj}
    if kind == "hicbc":
        return {"threshold": obj[0], "per_step": obj[1]}
    if kind == "cgt":
        return dict(obj)