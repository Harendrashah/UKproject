"""Inline XBRL (iXBRL) output for FRS 105 micro-entity accounts.

Element names were read from the FRC 2025 Taxonomy Suite v1.0.0 (FRS-102 entry point, which is the entry point used for
FRS 105 accounts; the accounting standard is stated with the Micro-entities member). They were checked by loading the
taxonomy and validating a generated file with Arelle. Nothing here is guessed: a heading with no tag below blocks output.

REVIEW: whether Companies House and HMRC accept the 2025 suite for a given period, and the exact fact set they require,
must be confirmed against their current filing technical notes before filing.
"""
from datetime import date, timedelta
from decimal import Decimal as D
from xml.sax.saxutils import escape

NS_CORE = "http://xbrl.frc.org.uk/fr/2025-01-01/core"
NS_BUS = "http://xbrl.frc.org.uk/cd/2025-01-01/business"
SCHEMA_REF = "https://xbrl.frc.org.uk/FRS-102/2025-01-01/FRS-102-2025-01-01.xsd"
ENTITY_SCHEME = "http://www.companieshouse.gov.uk/"

# FRS 105 heading key -> taxonomy element. "dim" adds a maturity dimension member.
PL_TAGS = {
    "turnover": "core:TurnoverRevenue",
    "other_income": "core:OtherOperatingIncome",
    "raw_materials": "core:RawMaterialsConsumablesUsed",
    "staff_costs": "core:StaffCostsEmployeeBenefitsExpense",
    "depreciation": "core:DepreciationAmortisationImpairmentExpense",
    "other_charges": "core:OtherOperatingExpensesFormat2",
    "tax": "core:TaxTaxCreditOnProfitOrLossOnOrdinaryActivities",
}
BS_TAGS = {
    "called_up_unpaid": ("core:CalledUpShareCapitalNotPaidNotExpressedAsCurrentAsset", None),
    "fixed_assets": ("core:FixedAssets", None),
    "current_assets": ("core:CurrentAssets", None),
    "prepayments": ("core:PrepaymentsAccruedIncomeNotExpressedWithinCurrentAssetSubtotal", None),
    "creditors_within_1yr": ("core:Creditors", "core:WithinOneYear"),
    "creditors_after_1yr": ("core:Creditors", "core:AfterOneYear"),
    "provisions": ("core:ProvisionsForLiabilitiesBalanceSheetSubtotal", None),
    "accruals_deferred_income": ("core:AccruedLiabilitiesDeferredIncome", None),
}
TOTAL_TAGS = {
    "net_current_assets": "core:NetCurrentAssetsLiabilities",
    "total_assets_less_current_liabilities": "core:TotalAssetsLessCurrentLiabilities",
    "net_assets": "core:NetAssetsLiabilities",
    "capital_and_reserves": "core:Equity",
}


class IxbrlError(ValueError):
    pass


def _fmt(v):
    return f"{abs(v):,.2f}"


def _shown(v):
    return f"({_fmt(v)})" if v < 0 else _fmt(v)


class _Contexts:
    def __init__(self, cur_start, cur_end, prior):
        self.items = {}
        self.cur_start, self.cur_end, self.prior = cur_start, cur_end, prior

    def get(self, kind, which, dim=None):
        """kind: duration | instant. which: cur | pri. dim: (dimension, member) or None."""
        key = (kind, which, dim)
        if key not in self.items:
            self.items[key] = f"c{len(self.items) + 1}"
        return self.items[key]

    def xml(self, number):
        out = []
        for (kind, which, dim), cid in self.items.items():
            if which == "cur":
                s, e = self.cur_start, self.cur_end
            else:
                s, e = self.prior
            period = (f"<xbrli:startDate>{s}</xbrli:startDate><xbrli:endDate>{e}</xbrli:endDate>" if kind == "duration"
                      else f"<xbrli:instant>{e}</xbrli:instant>")
            seg = ""
            if dim:
                seg = (f"<xbrli:segment><xbrldi:explicitMember dimension=\"{dim[0]}\">{dim[1]}</xbrldi:explicitMember></xbrli:segment>")
            out.append(f"<xbrli:context id=\"{cid}\"><xbrli:entity><xbrli:identifier scheme=\"{ENTITY_SCHEME}\">{escape(number)}</xbrli:identifier>"
                       f"{seg}</xbrli:entity><xbrli:period>{period}</xbrli:period></xbrli:context>")
        return "".join(out)


def build_ixbrl(acc, company_name, company_number, period_start, period_end, prior_period=None, *,
                accounts_type="full", accountants_report=False, signing_director="", approved_on=None,
                average_employees=None, software="TB Filing"):
    """acc: result of filing.accounts.build_accounts. prior_period: (start, end) dates or None.
    accounts_type: full | filleted. Returns the XHTML text of the iXBRL document."""
    if acc.get("standard") != "FRS105":
        raise IxbrlError("Only FRS 105 accounts can be produced as iXBRL.")
    if not company_number:
        raise IxbrlError("The company number is needed for iXBRL.")
    has_prior = acc.get("prior_totals") is not None
    if has_prior and not prior_period:
        raise IxbrlError("There are comparative figures but no prior period dates. Link the prior period on the Details tab first.")
    if has_prior:
        ps, pe = prior_period
        if pe >= period_start:
            raise IxbrlError("The prior period must end before this period starts.")
    cx = _Contexts(str(period_start), str(period_end), (str(prior_period[0]), str(prior_period[1])) if has_prior else None)
    facts_hidden = []

    def nonfrac(name, cid, value, display=None, sign_neg=False):
        sign = ' sign="-"' if sign_neg else ""
        return (f'<ix:nonFraction name="{name}" contextRef="{cid}" unitRef="GBP" decimals="2" '
                f'format="ixt:numdotdecimal"{sign}>{_fmt(value)}</ix:nonFraction>')

    def money_cell(tag, kind, which, value, dim=None):
        cid = cx.get(kind, which, dim)
        frag = nonfrac(tag, cid, value, sign_neg=value < 0)
        return f"({frag})" if value < 0 else frag

    def row(label, tag, kind, cur, pri, dim=None, bold=False):
        cells = [f'<td class="r">{money_cell(tag, kind, "cur", cur, dim)}</td>']
        if has_prior:
            cells.append(f'<td class="r">{money_cell(tag, kind, "pri", pri, dim)}</td>')
        b = ' class="tot"' if bold else ""
        return f"<tr{b}><td>{escape(label)}</td>{''.join(cells)}</tr>"

    def head_row():
        cy = f'<th class="r">{str(period_end)[:4]}<br/>&#163;</th>'
        py = f'<th class="r">{str(prior_period[1])[:4]}<br/>&#163;</th>' if has_prior else ""
        return f"<tr><th></th>{cy}{py}</tr>"

    D0 = D("0")

    def vals(item):
        cur = D(item["amount"])
        pri = D(item["prior"]) if (has_prior and item["prior"] is not None) else D0
        return cur, pri

    # ---- profit and loss (full accounts only) ----
    pl_html = ""
    if accounts_type == "full":
        rows = []
        for item in acc["pl"]:
            cur, pri = vals(item)
            if cur == 0 and pri == 0:
                continue
            if item["key"] not in PL_TAGS:
                raise IxbrlError(f"No taxonomy element is set for the profit and loss heading '{item['label']}'.")
            rows.append(row(item["label"], PL_TAGS[item["key"]], "duration", cur, pri))
        t = acc["totals"]; pt = acc["prior_totals"] or {}
        rows.append(row("Profit or loss for the financial year", "core:ProfitLoss", "duration", D(t["profit"]), D(pt.get("profit", "0")), bold=True))
        pl_html = (f"<h2>Profit and loss account for the year ended {escape(str(period_end))}</h2>"
                   f"<table>{head_row()}{''.join(rows)}</table>")

    # ---- balance sheet ----
    rows = []
    for item in acc["bs"]:
        if item["key"] == "capital_reserves":
            continue
        cur, pri = vals(item)
        if cur == 0 and pri == 0:
            continue
        if item["key"] not in BS_TAGS:
            raise IxbrlError(f"No taxonomy element is set for the balance sheet heading '{item['label']}'.")
        tag, member = BS_TAGS[item["key"]]
        dim = ("core:MaturitiesOrExpirationPeriodsDimension", member) if member else None
        rows.append(row(item["label"], tag, "instant", cur, pri, dim))
    t = acc["totals"]; pt = acc["prior_totals"] or {}
    for key, label in (("net_current_assets", "Net current assets"),
                       ("total_assets_less_current_liabilities", "Total assets less current liabilities"),
                       ("net_assets", "Net assets"), ("capital_and_reserves", "Capital and reserves")):
        rows.append(row(label, TOTAL_TAGS[key], "instant", D(t[key]), D(pt.get(key, "0")), bold=key in ("net_assets", "capital_and_reserves")))
    bs_html = f"<h2>Balance sheet as at {escape(str(period_end))}</h2><table>{head_row()}{''.join(rows)}</table>"

    # ---- entity information and notes (facts) ----
    cd = cx.get("duration", "cur")
    ci = cx.get("instant", "cur")
    std_ctx = cx.get("duration", "cur", ("bus:AccountingStandardsDimension", "bus:Micro-entities"))
    status_member = "bus:AuditExemptWithAccountantsReport" if accountants_report else "bus:AuditExempt-NoAccountantsReport"
    status_ctx = cx.get("duration", "cur", ("bus:AccountsStatusDimension", status_member))
    type_ctx = cx.get("duration", "cur", ("bus:AccountsTypeDimension", "bus:FilletedAccounts" if accounts_type == "filleted" else "bus:FullAccounts"))
    info = [
        f'<p>Company name: <ix:nonNumeric name="bus:EntityCurrentLegalOrRegisteredName" contextRef="{cd}">{escape(company_name)}</ix:nonNumeric></p>',
        f'<p>Company number: <ix:nonNumeric name="bus:UKCompaniesHouseRegisteredNumber" contextRef="{cd}">{escape(company_number)}</ix:nonNumeric></p>',
        f'<p>Period: <ix:nonNumeric name="bus:StartDateForPeriodCoveredByReport" contextRef="{ci}">{period_start}</ix:nonNumeric> to '
        f'<ix:nonNumeric name="bus:EndDateForPeriodCoveredByReport" contextRef="{ci}">{period_end}</ix:nonNumeric></p>',
        f'<p>Balance sheet date: <ix:nonNumeric name="bus:BalanceSheetDate" contextRef="{ci}">{period_end}</ix:nonNumeric></p>',
        f'<p>Accounting standard: <ix:nonNumeric name="bus:AccountingStandardsApplied" contextRef="{std_ctx}"></ix:nonNumeric>Micro-entity (FRS 105)</p>',
        f'<p>Accounts status: <ix:nonNumeric name="bus:AccountsStatusAuditedOrUnaudited" contextRef="{status_ctx}"></ix:nonNumeric>Unaudited</p>',
        f'<p>Accounts type: <ix:nonNumeric name="bus:AccountsType" contextRef="{type_ctx}"></ix:nonNumeric>{"Filleted accounts" if accounts_type == "filleted" else "Full accounts"}</p>',
    ]
    if has_prior:
        pcd = cx.get("duration", "pri")
        info.append(f'<p>Prior period: <ix:nonNumeric name="bus:StartDateForPriorPeriod" contextRef="{ci}">{prior_period[0]}</ix:nonNumeric> to '
                    f'<ix:nonNumeric name="bus:EndDateForPriorPeriod" contextRef="{ci}">{prior_period[1]}</ix:nonNumeric></p>')
    notes = ["<h2>Notes</h2>"]
    if average_employees is not None:
        notes.append(f'<p>Average number of employees during the period: <ix:nonFraction name="core:AverageNumberEmployeesDuringPeriod" '
                     f'contextRef="{cd}" unitRef="PURE" decimals="0" format="ixt:numdotdecimal">{int(average_employees)}</ix:nonFraction></p>')
    if approved_on or signing_director:
        sign = "<p>Approved by the board"
        if approved_on:
            sign += f' on <ix:nonNumeric name="core:DateAuthorisationFinancialStatementsForIssue" contextRef="{ci}">{approved_on}</ix:nonNumeric>'
        if signing_director:
            oc = cx.get("duration", "cur", ("bus:EntityOfficersDimension", "bus:Director1"))
            sign += (f' and signed on its behalf by <ix:nonNumeric name="bus:NameEntityOfficer" contextRef="{oc}">{escape(signing_director)}</ix:nonNumeric>'
                     f'<ix:nonNumeric name="core:DirectorSigningFinancialStatements" contextRef="{oc}"></ix:nonNumeric>')
        notes.append(sign + ".</p>")
    notes.append(f'<p class="small">Produced with <ix:nonNumeric name="bus:NameProductionSoftware" contextRef="{cd}">{escape(software)}</ix:nonNumeric>.</p>')

    header = ('<ix:header><ix:references>'
              f'<link:schemaRef xlink:type="simple" xlink:href="{SCHEMA_REF}"/></ix:references>'
              f'<ix:resources>{cx.xml(company_number)}'
              '<xbrli:unit id="GBP"><xbrli:measure>iso4217:GBP</xbrli:measure></xbrli:unit>'
              '<xbrli:unit id="PURE"><xbrli:measure>xbrli:pure</xbrli:measure></xbrli:unit>'
              '</ix:resources></ix:header>')
    style = ("body{font-family:Arial,sans-serif;font-size:12px;margin:24px}table{border-collapse:collapse;width:100%;max-width:640px}"
             "td,th{padding:3px 4px}.r{text-align:right}.tot td{border-top:1px solid #000;font-weight:bold}.small{color:#555;font-size:11px}")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:ix="http://www.xbrl.org/2013/inlineXBRL" '
            'xmlns:ixt="http://www.xbrl.org/inlineXBRL/transformation/2015-02-26" '
            'xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:xbrldi="http://xbrl.org/2006/xbrldi" '
            'xmlns:link="http://www.xbrl.org/2003/linkbase" xmlns:xlink="http://www.w3.org/1999/xlink" '
            'xmlns:iso4217="http://www.xbrl.org/2003/iso4217" '
            f'xmlns:core="{NS_CORE}" xmlns:bus="{NS_BUS}">'
            f'<head><meta http-equiv="Content-Type" content="text/html; charset=UTF-8"/><title>{escape(company_name)} - accounts for the year ended {period_end}</title>'
            f'<style type="text/css">{style}</style></head><body><div style="display:none">{header}</div>'
            f'<h1>{escape(company_name)}</h1>{"".join(info)}{pl_html}{bs_html}{"".join(notes)}</body></html>\n')
