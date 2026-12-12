import pathlib, sys

CT = pathlib.Path("filing/ct600.py")
VIEWS = pathlib.Path("filing/views.py")
PAGE = pathlib.Path("frontend/pages/periods/[id].vue")


def sub(path, old, new, marker):
    t = path.read_text()
    if marker in t:
        return True
    if t.count(old) != 1:
        sys.exit(f"Anchor not found exactly once in {path}: {old[:70]!r}")
    path.write_text(t.replace(old, new))
    return False


r = []
# ---- ct600.py
r.append(sub(CT, "def build_ct600(period, bridge, charges, turnover, entries=None):", "def build_ct600(period, bridge, charges, turnover, entries=None, index=0):", "entries=None, index=0"))
r.append(sub(CT,
'''    if len(charges) != 1:
        raise Ct600Error("This period is split into more than one CT accounting period. A separate CT600 is needed for each, "
                         "and profit per CT period is not split yet, so this case is blocked.")
    c = charges[0]
''',
'''    if not 0 <= index < len(charges):
        raise Ct600Error("There is no such CT accounting period.")
    c = charges[index]
    multi = len(charges) > 1
    if multi and (bridge.losses_used or bridge.capital_allowances or bridge.balancing_charges):
        raise Ct600Error("Losses, capital allowances and balancing charges in a period split into two CT periods are not worked out for each CT period, "
                         "so this case is blocked.")
''', "multi = len(charges) > 1"))
r.append(sub(CT,
'''    trading = bridge.adjusted_profit.quantize(TWO)
    losses = bridge.losses_used.quantize(TWO)
''',
'''    if multi:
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
''', "turnover_here = first_turnover"))
r.append(sub(CT, 'money(145, "Total turnover from trade", turnover),', 'money(145, "Total turnover from trade", turnover_here),', "turnover_here),"))
r.append(sub(CT, 'money(315, "Profits chargeable to Corporation Tax", bridge.taxable_profit),', 'money(315, "Profits chargeable to Corporation Tax", taxable_here),', "taxable_here),"))
r.append(sub(CT, 'if bridge.taxable_profit == 0 else', 'if taxable_here == 0 else', "if taxable_here == 0 else"))
r.append(sub(CT,
'''    return {"form": "CT600 Version 3", "period": {"start": str(c.start), "end": str(c.end)}, "boxes": boxes, "flags": flags}''',
'''    if multi:
        flags.append(f"REVIEW: this is CT accounting period {index + 1} of {len(charges)}. A separate CT600 is filed for each. Profit and turnover are shared "
                     "between the periods by the number of days in each.")
    return {"form": "CT600 Version 3", "period": {"start": str(c.start), "end": str(c.end)}, "index": index, "count": len(charges),
            "boxes": boxes, "flags": flags}''', '"index": index, "count": len(charges)'))

# ---- views.py
HELPER = '''def ct600_entries_for(entries, index):
    """Boxes typed by hand for one CT600. The first return is stored as 'box', the second as '2:box'."""
    entries = entries or {}
    if index == 0:
        return {k: v for k, v in entries.items() if ":" not in k}
    pre = f"{index + 1}:"
    return {k[len(pre):]: v for k, v in entries.items() if k.startswith(pre)}


'''
r.append(sub(VIEWS, "CT600_CALCULATED_BOXES = (", HELPER + "CT600_CALCULATED_BOXES = (", "def ct600_entries_for"))
r.append(sub(VIEWS,
'''        ct600 = build_ct600(period, bridge, charges, turnover, (det.ct600_entries if det else {}) or {})
    except Ct600Error as e:
        ct600 = {"blocked": str(e)}
''',
'''        stored = (det.ct600_entries if det else {}) or {}
        ct600_returns = [build_ct600(period, bridge, charges, turnover, ct600_entries_for(stored, i), i) for i in range(len(charges))]
        ct600 = ct600_returns[0]
    except Ct600Error as e:
        ct600 = {"blocked": str(e)}
        ct600_returns = []
''', "ct600_returns = [build_ct600"))
r.append(sub(VIEWS, '        "ct600": ct600,\n', '        "ct600": ct600,\n        "ct600_returns": ct600_returns,\n', '"ct600_returns": ct600_returns'))
r.append(sub(VIEWS,
 '            "ct600_entries": dict((d.ct600_entries if d else {}) or {}),\n',
 '            "ct600_entries": ct600_entries_for(d.ct600_entries if d else {}, 0),\n            "ct600_entries_2": ct600_entries_for(d.ct600_entries if d else {}, 1),\n',
 '"ct600_entries_2": ct600_entries_for'))

t = VIEWS.read_text()
if "def _apply_ct600_entries" not in t:
    start = t.index('    if "ct600_entries" in d:\n')
    end_marker = '        vals["ct600_entries"] = cur\n'
    end = t.index(end_marker, start) + len(end_marker)
    new_block = '''    if "ct600_entries" in d or "ct600_entries_2" in d:
        cur = dict((det.ct600_entries if det else {}) or {})
        for name, prefix in (("ct600_entries", ""), ("ct600_entries_2", "2:")):
            if name in d:
                bad = _apply_ct600_entries(cur, d[name], prefix, name)
                if bad is not None:
                    return bad
        vals["ct600_entries"] = cur
'''
    t = t[:start] + new_block + t[end:]
    fn = '''def _apply_ct600_entries(cur, ent, prefix, name):
    """Check boxes typed by hand and put them into cur. Returns an error Response, or None when all is well."""
    if not isinstance(ent, dict):
        return Response({"detail": f"{name} must be an object of box number and value."}, status=400)
    for k, v in ent.items():
        try:
            box = int(k)
        except (TypeError, ValueError):
            return Response({"detail": f"{k} is not a box number."}, status=400)
        if not 1 <= box <= 999:
            return Response({"detail": f"Box {box} does not exist on the CT600."}, status=400)
        if box in CT600_CALCULATED_BOXES:
            return Response({"detail": f"Box {box} is calculated by the system and cannot be typed by hand."}, status=400)
        if v is None:
            v = ""
        if not isinstance(v, str):
            return Response({"detail": f"Box {box}: the value must be text."}, status=400)
        v = v.strip()
        if len(v) > 200:
            return Response({"detail": f"Box {box}: at most 200 characters."}, status=400)
        if re.fullmatch(r"-?\\d+(\\.\\d+)?", v) and "." in v and len(v.split(".")[1]) > 2:
            return Response({"detail": f"Box {box}: an amount can have at most 2 decimal places."}, status=400)
        if v:
            cur[prefix + str(box)] = v
        else:
            cur.pop(prefix + str(box), None)
    return None


'''
    anchor = "def ct600_entries_for(entries, index):"
    t = t.replace(anchor, fn + anchor, 1)
    VIEWS.write_text(t)
    r.append(False)
else:
    r.append(True)

# ---- page
r.append(sub(PAGE, "const ctEdit = ref(false)\n",
 "const ctEdit = ref(false)\nconst ctIndex = ref(0)\n"
 "const ctReturn = computed(() => (taxResult.value?.ct600_returns?.length ? taxResult.value.ct600_returns[ctIndex.value] : null) || taxResult.value?.ct600)\n"
 "const ctStored = computed(() => (ctIndex.value === 0 ? det.ct600_entries : det.ct600_entries_2) || {})\n"
 "const ctKey = computed(() => (ctIndex.value === 0 ? 'ct600_entries' : 'ct600_entries_2'))\n", "const ctIndex = ref(0)"))
r.append(sub(PAGE, "Object.assign(ctDraft, det.ct600_entries); ctEdit.value = true", "Object.assign(ctDraft, ctStored.value); ctEdit.value = true", "Object.assign(ctDraft, ctStored.value)"))
r.append(sub(PAGE, "for (const k of new Set([...Object.keys(det.ct600_entries), ...Object.keys(ctDraft)])) body[k] = ctDraft[k] ?? ''",
 "for (const k of new Set([...Object.keys(ctStored.value), ...Object.keys(ctDraft)])) body[k] = ctDraft[k] ?? ''", "Object.keys(ctStored.value)"))
r.append(sub(PAGE, "{ method: 'PUT', body: { ct600_entries: body } })", "{ method: 'PUT', body: { [ctKey.value]: body } })", "[ctKey.value]: body"))
r.append(sub(PAGE, "for (const b of (taxResult.value?.ct600?.boxes || [])) if (b.box) out[b.box] = b.value",
 "for (const b of (ctReturn.value?.boxes || [])) if (b.box) out[b.box] = b.value", "ctReturn.value?.boxes"))
r.append(sub(PAGE, "start: taxResult.value?.ct600?.period?.start, end: taxResult.value?.ct600?.period?.end,",
 "start: ctReturn.value?.period?.start, end: ctReturn.value?.period?.end,", "start: ctReturn.value?.period?.start"))
r.append(sub(PAGE, "det.ct600_entries = j.ct600_entries || {}", "det.ct600_entries = j.ct600_entries || {}; det.ct600_entries_2 = j.ct600_entries_2 || {}", "det.ct600_entries_2 = j.ct600_entries_2"))
r.append(sub(PAGE, ':entries="ctEdit ? ctDraft : det.ct600_entries"', ':entries="ctEdit ? ctDraft : ctStored"', ':entries="ctEdit ? ctDraft : ctStored"'))
r.append(sub(PAGE,
 '''              <div style="display:flex;gap:8px;margin:6px 0">
                <button class="primary" @click="printCt600">Download PDF</button>''',
 '''              <div v-if="taxResult.ct600_returns && taxResult.ct600_returns.length > 1" style="display:flex;gap:8px;margin:6px 0;align-items:center">
                <span class="small muted">This period is taxed as {{ taxResult.ct600_returns.length }} CT accounting periods. One CT600 for each:</span>
                <button v-for="(rt, i) in taxResult.ct600_returns" :key="i" :class="{ primary: ctIndex === i }" :disabled="ctEdit" @click="ctIndex = i">CT600 {{ i + 1 }}: {{ fmtDate(rt.period.start) }} to {{ fmtDate(rt.period.end) }}</button>
              </div>
              <div style="display:flex;gap:8px;margin:6px 0">
                <button class="primary" @click="printCt600">Download PDF</button>''', "This period is taxed as {{ taxResult.ct600_returns.length }}"))
r.append(sub(PAGE, '<div v-for="n in taxResult.ct600.flags" :key="n" class="msg warn small">{{ n }}</div>',
 '<div v-for="n in ctReturn.flags" :key="n" class="msg warn small">{{ n }}</div>', 'v-for="n in ctReturn.flags"'))

# ---- the old test that expected a block now expects two returns
OLD_TEST = '''    def test_two_ct_periods_blocked(self):
        ch = comp(d.date(2024, 4, 1), d.date(2025, 9, 30), D("100000"), 0, D("0"))
        with self.assertRaises(Ct600Error):
            build_ct600(None, bridge("100000", "0", "100000"), ch, D("1"))
'''
NEW_TEST = '''    def test_two_ct_periods_give_two_returns(self):
        ch = comp(d.date(2024, 4, 1), d.date(2025, 9, 30), D("100000"), 0, D("0"))
        first = build_ct600(None, bridge("100000", "0", "100000"), ch, D("1"), None, 0)
        second = build_ct600(None, bridge("100000", "0", "100000"), ch, D("1"), None, 1)
        self.assertEqual((first["index"], first["count"], second["index"]), (0, 2, 1))
        self.assertNotEqual(first["period"], second["period"])
        with self.assertRaises(Ct600Error):   # losses cannot be shared between the two periods yet
            build_ct600(None, bridge("100000", "500", "99500"), ch, D("1"))
'''
r.append(sub(pathlib.Path("filing/tests/test_ct600.py"), OLD_TEST, NEW_TEST, "test_two_ct_periods_give_two_returns"))
print("Already applied." if all(r) else "Applied.")
