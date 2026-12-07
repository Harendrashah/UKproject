p = "filing/views.py"
s = open(p).read()


def rep(a, b):
    global s
    assert s.count(a) == 1, f"expected text found {s.count(a)} times, needs exactly 1:\n{a[:70]}"
    s = s.replace(a, b)


# 1. put the missing list back, right above the defaults
rep("# Ticked until switched off. The accountants' report and the draft watermark start unticked.",
    'CONTENT_OPTIONS = ["cover_sheet", "table_of_contents", "company_information", "directors_report",\n'
    '                   "accountants_report", "detailed_income_statement", "draft_watermark", "show_comparatives"]\n'
    "# Ticked until switched off. The accountants' report and the draft watermark start unticked.")

# 2. reading: use the defaults when nothing was saved
rep('"contents": {k: bool((d.contents if d else {}).get(k, False)) for k in CONTENT_OPTIONS},',
    '"contents": {k: bool((d.contents if d else {}).get(k, CONTENT_DEFAULTS.get(k, False))) for k in CONTENT_OPTIONS},')

# 3. saving: a missing key falls back to its default
rep('vals["contents"] = {k: bool(c.get(k, False)) for k in CONTENT_OPTIONS}',
    'vals["contents"] = {k: bool(c.get(k, CONTENT_DEFAULTS.get(k, False))) for k in CONTENT_OPTIONS}')

open(p, "w").write(s)
print("DONE")