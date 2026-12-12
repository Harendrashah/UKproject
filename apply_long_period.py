import pathlib, sys

VIEWS = pathlib.Path("filing/views.py")

OLD = '''        accounts = {a.code: a for a in Account.objects.all()}
        bridge = build_bridge(services.rows_of(tb), accounts, ca, losses, d.get("overrides"),
                              balancing_charges=bc)
'''
NEW = '''        from .tax import split_into_ct_periods
        if len(split_into_ct_periods(period.start, period.end)) > 1 and (ca or bc or losses or dist):
            raise TaxError("this period is longer than 12 months, so it is taxed as two accounting periods. Capital allowances, balancing charges, "
                           "losses brought forward and exempt distributions have to be worked out for each of the two periods on their own, and that is "
                           "not built, so this case is blocked. Leave those boxes at 0, or split the accounts into two periods.")
''' + OLD

t = VIEWS.read_text()
if "taxed as two accounting periods. Capital allowances" in t:
    print("Already applied.")
else:
    if t.count(OLD) != 1:
        sys.exit("Anchor not found exactly once in filing/views.py")
    VIEWS.write_text(t.replace(OLD, NEW))
    print("Applied.")
