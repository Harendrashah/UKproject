"""Full chart of accounts, taken from the heading list in the supplied Trial_Balance.xlsx (190 lines in 39 sections).
Each section: (section name, FRS 105 heading, tax flag, lines). A line is a plain name, or (name, heading, tax flag) when it differs from the section.
REVIEW: the heading and tax flag given to each line is a first mapping and needs sign-off by a qualified person
before real filing. Lines with an empty tax flag are treated as allowable."""

# Profit and loss sections
PL = [
    ('Turnover', 'turnover', '', ['Sales', 'Fees', 'Reimbursed expenses']),
    ('Cost of sales', 'other_charges', '', [('Purchases', 'raw_materials', ''), ('Increase/decrease in stocks', 'raw_materials', ''), 'Subcontractor costs', ('Direct labour', 'staff_costs', ''), 'Carriage', 'Discounts allowed', 'Commissions payable', 'Hire of plant & machinery', 'Other direct costs']),
    ('Distribution costs', 'other_charges', '', ['Distribution costs']),
    ('Administrative expenses - Employee costs', 'staff_costs', '', ['Wages and salaries', "Directors' salaries", 'Pensions', 'Bonuses', "Employer's NI", 'Temporary staff and recruitment', ('Staff training and welfare', 'other_charges', ''), ('Travel and subsistence', 'other_charges', ''), ('Motor expenses', 'other_charges', ''), ('Entertaining', 'other_charges', 'disallowable')]),
    ('Administrative expenses - Premises costs', 'other_charges', '', ['Rent', 'Rates', 'Service charges', 'Light and heat', 'Cleaning', 'Use of home']),
    ('Administrative expenses - General', 'other_charges', '', ['Telephone and fax', 'Internet', 'Postage', 'Stationery and printing', 'Courier services', 'Information and publications', 'Subscriptions', 'Bank charges', 'Factoring charges', 'Insurance', 'Equipment expensed', 'Equipment hire', 'Software', 'Repairs and maintenance', ('Depreciation', 'depreciation', 'depreciation'), ('Amortisation of goodwill', 'depreciation', 'depreciation'), ('Other amortisation', 'depreciation', 'depreciation'), 'Bad debts', ('Donations', 'other_charges', 'disallowable'), 'Loss/(profit) on foreign exchange transactions', 'Sundry expenses']),
    ('Administrative expenses - Legal & professional', 'other_charges', '', ['Audit fees', 'Accountancy fees', 'Solicitors fees', 'Consultancy fees', 'Management fees', 'Advertising and PR', 'Other legal and professional']),
    ('Other operating income', 'other_income', '', ['Other operating income', 'Government grants']),
    ('Exceptional items', 'other_income', 'capital', ['Profit/loss on disposal of land and buildings', 'Profit/loss on disposal of plant & machinery', 'Profit/loss on disposal of investments', 'Profit/loss on disposal of intangible fixed assets']),
    ('Income from investments', 'other_income', '', ['Income from investments']),
    ('Interest receivable', 'other_income', '', ['Interest receivable']),
    ('Interest payable', 'other_charges', '', ['Bank loans and overdrafts', 'Other loans', 'Finance leases and HP', 'Non-equity dividends']),
    ('Taxation', 'tax', 'disallowable', ['Corporation tax', 'Corporation tax - prior year adjustments', 'Deferred tax']),
]

# Balance sheet sections (assets, liabilities, then equity)
BS = [
    ('Called up share capital not paid', 'called_up_unpaid', '', ['Called up share capital not paid']),
    ('Intangible Fixed Assets - Goodwill', 'fixed_assets', '', ['Cost - b/fwd', 'Cost - additions', 'Cost - disposals', 'Cost - revaluations', 'Amortisation - b/fwd', 'Amortisation - provided in year', 'Amortisation - disposals', 'Amortisation - other increase/(decrease)']),
    ('Intangible Fixed Assets - Other', 'fixed_assets', '', ['Cost - b/fwd', 'Cost - additions', 'Cost - disposals', 'Cost - revaluations', 'Amortisation - b/fwd', 'Amortisation - provided in year', 'Amortisation - disposals', 'Amortisation - other increase/(decrease)']),
    ('Land & buildings', 'fixed_assets', '', ['Cost - b/fwd', 'Cost - additions', 'Cost - revaluation', 'Cost - disposals', 'Depn - b/fwd', 'Depn - charge for the year', 'Depn - revaluation', 'Depn - disposals']),
    ('Plant & machinery', 'fixed_assets', '', ['Cost - b/fwd', 'Cost - additions', 'Cost - revaluation', 'Cost - disposals', 'Depn - b/fwd', 'Depn - charge for the year', 'Depn - revaluation', 'Depn - disposals']),
    ('Motor vehicles', 'fixed_assets', '', ['Cost - b/fwd', 'Cost - additions', 'Cost - revaluation', 'Cost - disposals', 'Depn - b/fwd', 'Depn - charge for the year', 'Depn - revaluation', 'Depn - disposals']),
    ('Fixtures & fittings', 'fixed_assets', '', ['Cost - b/fwd', 'Cost - additions', 'Cost - revaluation', 'Cost - disposals', 'Depn - b/fwd', 'Depn - charge for the year', 'Depn - revaluation', 'Depn - disposals']),
    ('Computer equipment', 'fixed_assets', '', ['Cost - b/fwd', 'Cost - additions', 'Cost - revaluation', 'Cost - disposals', 'Depn - b/fwd', 'Depn - charge for the year', 'Depn - revaluation', 'Depn - disposals']),
    ('Investments in subsidiaries', 'fixed_assets', '', ['B/fwd', 'Additions', 'Disposals']),
    ('Other investments - listed', 'fixed_assets', '', ['B/fwd', 'Additions', 'Disposals']),
    ('Other investments - unlisted', 'fixed_assets', '', ['B/fwd', 'Additions', 'Disposals']),
    ('Stocks', 'current_assets', '', ['Raw materials and consumables', 'Work in progress', 'Finished goods']),
    ('Debtors', 'current_assets', '', ['VAT', 'Trade debtors', 'Due from group undertakings', 'Other debtors']),
    ('Current asset investments', 'current_assets', '', ['Listed', 'Unlisted']),
    ('Cash', 'current_assets', '', ['Cash at bank and in hand']),
    ('Prepayments and accrued income', 'prepayments', '', ['Prepayments', 'Accrued income']),
    ('Creditors less than 1 year', 'creditors_within_1yr', '', ['VAT', 'Overdrafts', 'Bank loans', 'Finance lease and HP contracts', 'Trade creditors', 'Due to group undertakings', 'Corporation tax', 'Other taxes and social security', 'Proposed dividends', 'Accrued preference dividends', 'Non-equity preference shares', "Directors' loans", 'Other creditors']),
    ('Creditors greater than 1 year', 'creditors_after_1yr', '', ['Bank loans', 'Finance lease and HP contracts', 'Trade creditors', 'Due to group undertakings', 'Corporation tax', 'Other taxes and social security', 'Non-equity preference shares', "Directors' loans", 'Other creditors']),
    ('Deferred tax', 'provisions', '', ['Brought forward', 'Charged to the profit & loss account']),
    ('Provisions for liabilities', 'provisions', '', ['Provisions']),
    ('Accruals and deferred income', 'accruals_deferred_income', '', ['Accruals', 'Deferred income']),
    ('Share capital', 'capital_reserves', '', ['Brought forward', 'Shares issued', 'Shares redeemed']),
    ('Share premium', 'capital_reserves', '', ['Brought forward', 'On shares issued', 'Expenses of issue']),
    ('Revaluation reserve', 'capital_reserves', '', ['Brought forward', 'Movement in year']),
    ('Capital redemption reserve', 'capital_reserves', '', ['Brought forward', 'Transfer from Share Capital']),
    ('Profit and loss account', 'capital_reserves', '', ['Brought forward', 'Equity dividends', 'Share adjustments']),
]


def _build():
    rows, n = [], {False: 0, True: 0}
    for is_bs, sections in ((False, PL), (True, BS)):
        for section, heading, flag, lines in sections:
            for line in lines:
                name, h, f = (line, heading, flag) if isinstance(line, str) else line
                n[is_bs] += 1
                rows.append((f"{'B' if is_bs else 'P'}{n[is_bs]:03d}", name, section, h, f, is_bs))
    return rows


CHART = _build()