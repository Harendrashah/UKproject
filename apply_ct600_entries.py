"""Lets a person type values into the CT600 boxes the system does not calculate, and saves them per period."""
import os, re

def edit(path, pairs, marker):
    s = open(path).read()
    if marker in s:
        return False
    for old, new in pairs:
        assert s.count(old) == 1, (path, old[:70], s.count(old))
        s = s.replace(old, new)
    open(path, "w").write(s)
    return True

done = []

# ---- model + migration ----
done.append(edit("filing/models.py", [(
    "    filing_record = models.JSONField(default=dict, blank=True)                 # filing outcomes recorded by hand (nothing is sent from here yet)\n",
    "    filing_record = models.JSONField(default=dict, blank=True)                 # filing outcomes recorded by hand (nothing is sent from here yet)\n"
    "    ct600_entries = models.JSONField(default=dict, blank=True)                 # CT600 boxes typed by hand: {\"480\": \"1200.00\"}; calculated boxes are never stored here\n")],
    "ct600_entries"))
mig = "filing/migrations/0012_perioddetails_ct600_entries.py"
if not os.path.exists(mig):
    open(mig, "w").write('''from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("filing", "0011_accountant")]
    operations = [
        migrations.AddField(model_name="perioddetails", name="ct600_entries",
                            field=models.JSONField(blank=True, default=dict)),
    ]
''')
    done.append(True)

# ---- views ----
done.append(edit("filing/views.py", [
 ('FILING_RECORD_TEXT_KEYS = {"hmrc_irmark": 60, "hmrc_receipt": 4000}',
  'CT600_CALCULATED_BOXES = ({1, 2, 3, 30, 35, 80, 145, 155, 160, 165, 235, 300, 315, 326, 329, 430, 435, 440, 475} | set(range(330, 426)))\n'
  'FILING_RECORD_TEXT_KEYS = {"hmrc_irmark": 60, "hmrc_receipt": 4000}'),
 ('''            "filing_record": {k: ((d.filing_record if d else {}) or {}).get(k, "") for k in FILING_RECORD_KEYS},''',
  '''            "filing_record": {k: ((d.filing_record if d else {}) or {}).get(k, "") for k in FILING_RECORD_KEYS},
            "ct600_entries": dict((d.ct600_entries if d else {}) or {}),'''),
 ('''    if "directors" in d:
        if not isinstance(d["directors"], list):''',
  '''    if "ct600_entries" in d:
        ent = d["ct600_entries"]
        if not isinstance(ent, dict):
            return Response({"detail": "ct600_entries must be an object of box number and value."}, status=400)
        cur = dict((det.ct600_entries if det else {}) or {})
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
                cur[str(box)] = v
            else:
                cur.pop(str(box), None)
        vals["ct600_entries"] = cur
    if "directors" in d:
        if not isinstance(d["directors"], list):'''),
], "CT600_CALCULATED_BOXES"))
s = open("filing/views.py").read()
if not re.search(r"^import re\b", s, re.M):
    first = s.index("\nfrom ") + 1
    open("filing/views.py", "w").write(s[:first] + "import re\n" + s[first:])

# ---- component ----
c = "frontend/components/Ct600Form.vue"
done.append(edit(c, [
 ("  info: { type: Object, default: () => ({}) },     // { name, number, utr, start, end, attached }\n})",
  "  info: { type: Object, default: () => ({}) },     // { name, number, utr, start, end, attached }\n"
  "  entries: { type: Object, default: () => ({}) },  // boxes typed by hand: box number -> text\n"
  "  editable: { type: Boolean, default: false },     // show inputs for the boxes the system does not calculate\n})\n"
  "const emit = defineEmits(['change'])\n"
  "const CALC = new Set([1, 2, 3, 30, 35, 80, 145, 155, 160, 165, 235, 300, 315, 326, 329, 430, 435, 440, 475])\n"
  "for (let b = 330; b <= 425; b++) CALC.add(b)\n"
  "const isCalc = (b) => CALC.has(b)\n"
  "const change = (b, v, money) => emit('change', b, money ? String(v).replace(/[£,\\s]/g, '') : v)"),
 ("  const v = props.values[b]\n  return v === undefined || v === null ? '' : String(v)\n}",
  "  const v = isCalc(b) ? props.values[b] : props.entries[b]\n  return v === undefined || v === null ? '' : String(v)\n}"),
 ("  const iso = b === 30 ? (props.info || {}).start : b === 35 ? (props.info || {}).end : ''",
  "  const iso = b === 30 ? (props.info || {}).start : b === 35 ? (props.info || {}).end : (props.entries[b] || '')"),
 ('''                <span v-if="r.a" class="grp"><i class="bn">{{ r.a }}</i><span class="pd"><em>£</em><b v-for="(c, k) in cells(val(r.a)).pounds" :key="k">{{ c }}</b></span></span>''',
  '''                <span v-if="r.a" class="grp"><i class="bn">{{ r.a }}</i><input v-if="editable" class="hand" :value="val(r.a)" placeholder="0.00" @input="change(r.a, $event.target.value, true)"><span v-else class="pd" :class="{ hd: val(r.a) }"><em>£</em><b v-for="(c, k) in cells(val(r.a)).pounds" :key="k">{{ c }}</b></span></span>'''),
 ('''                <span v-if="r.c" class="grp"><i class="bn">{{ r.c }}</i><span class="pd"><em>£</em><b v-for="(c, k) in cells(val(r.c)).pounds" :key="k">{{ c }}</b></span></span>''',
  '''                <span v-if="r.c" class="grp"><i class="bn">{{ r.c }}</i><input v-if="editable" class="hand" :value="val(r.c)" placeholder="0.00" @input="change(r.c, $event.target.value, true)"><span v-else class="pd" :class="{ hd: val(r.c) }"><em>£</em><b v-for="(c, k) in cells(val(r.c)).pounds" :key="k">{{ c }}</b></span></span>'''),
 ('''              <div v-if="r.t === 'money'" class="pd"><em>£</em>''',
  '''              <input v-if="editable && !isCalc(r.b) && r.t === 'money'" class="hand" :value="val(r.b)" placeholder="0.00" @input="change(r.b, $event.target.value, true)">
              <input v-else-if="editable && !isCalc(r.b) && r.t === 'tick'" type="checkbox" :checked="ticked(r.b)" @change="change(r.b, $event.target.checked ? 'X' : '')">
              <input v-else-if="editable && !isCalc(r.b) && r.t === 'date'" type="date" class="hand" :value="val(r.b)" @input="change(r.b, $event.target.value)">
              <input v-else-if="editable && !isCalc(r.b)" class="hand wide" :value="val(r.b)" @input="change(r.b, $event.target.value)">
              <div v-else-if="r.t === 'money'" class="pd" :class="{ hd: !isCalc(r.b) && val(r.b) }"><em>£</em>'''),
 ('''<div v-else-if="r.t === 'tick'" class="tk">''', '''<div v-else-if="r.t === 'tick'" class="tk" :class="{ hd: !isCalc(r.b) && val(r.b) }">'''),
 ('''<div v-else-if="r.t === 'num'" class="tx short">''', '''<div v-else-if="r.t === 'num'" class="tx short" :class="{ hd: !isCalc(r.b) && val(r.b) }">'''),
 ('''<div v-else class="tx">{{ val(r.b) }}</div>''', '''<div v-else class="tx" :class="{ hd: !isCalc(r.b) && val(r.b) }">{{ val(r.b) }}</div>'''),
 (".ctfoot { display: flex;", ".hand { border: 1px solid #7fc2bd; background: #fffbe6; padding: 2px 6px; height: 22px; font-size: 11px; width: 170px; box-sizing: border-box; } .hand.wide { width: 52%; }\n.hd, .hd b { background: #eaf2ff !important; }\n.ctfoot { display: flex;"),
], "isCalc"))

# ---- page ----
p = "frontend/pages/periods/[id].vue"
done.append(edit(p, [
 ("filing_record: {} })\n", "filing_record: {}, ct600_entries: {} })\n"),
 ("det.filing_record = j.filing_record || {}", "det.filing_record = j.filing_record || {}; det.ct600_entries = j.ct600_entries || {}"),
 ("const ct600Values = computed(() => {",
  "const ctEdit = ref(false)\nconst ctDraft = reactive({})\nconst ctMsg = ref(null)\nfunction ctChange(b, v) { ctDraft[b] = v }\n"
  "function ctStartEdit() { for (const k of Object.keys(ctDraft)) delete ctDraft[k]; Object.assign(ctDraft, det.ct600_entries); ctEdit.value = true; ctMsg.value = null }\n"
  "async function ctSave() {\n  const body = {}\n  for (const k of new Set([...Object.keys(det.ct600_entries), ...Object.keys(ctDraft)])) body[k] = ctDraft[k] ?? ''\n"
  "  const r = await api(`/periods/${pid}/details`, { method: 'PUT', body: { ct600_entries: body } })\n"
  "  if (!r.ok) { ctMsg.value = { kind: 'bad', text: r.data.detail || errText(r.data) }; return }\n"
  "  fillDetails(r.data); ctEdit.value = false; ctMsg.value = { kind: 'ok', text: 'Saved.' }\n}\n"
  "const ct600Values = computed(() => {"),
 ('''                <button class="primary" @click="printCt600">Download PDF</button>
              </div>''',
  '''                <button class="primary" @click="printCt600">Download PDF</button>
                <button v-if="!ctEdit" @click="ctStartEdit">Enter other boxes by hand</button>
                <template v-else><button class="primary" @click="ctSave">Save boxes</button><button @click="ctEdit = false">Cancel</button></template>
              </div>
              <div v-if="ctMsg" class="msg small" :class="ctMsg.kind">{{ ctMsg.text }}</div>
              <div v-if="ctEdit" class="msg warn small">Boxes you type here are saved as they are. They are not checked and are not used in the tax calculation, so boxes 235 to 475 above are not recalculated.</div>'''),
 ('''<Ct600Form :values="ct600Values" :info="ct600Info" />''',
  '''<Ct600Form :values="ct600Values" :info="ct600Info" :entries="ctEdit ? ctDraft : det.ct600_entries" :editable="ctEdit" @change="ctChange" />'''),
], "ctSave"))

# ---- tests ----
done.append(edit("filing/tests/test_details.py", [(
    "\n\nclass DeleteAccountsTests(TestCase):",
    """
    def test_ct600_box_typed_by_hand_is_saved_and_can_be_cleared(self):
        r = self.put({"ct600_entries": {"480": "1200.50", "943": "X"}})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["ct600_entries"], {"480": "1200.50", "943": "X"})
        r = self.put({"ct600_entries": {"480": ""}})
        self.assertEqual(r.json()["ct600_entries"], {"943": "X"})

    def test_ct600_calculated_box_cannot_be_typed_by_hand(self):
        for box in ("315", "345", "380", "475", "1"):
            self.assertEqual(self.put({"ct600_entries": {box: "5"}}).status_code, 400, box)

    def test_ct600_entry_is_checked(self):
        self.assertEqual(self.put({"ct600_entries": {"abc": "5"}}).status_code, 400)
        self.assertEqual(self.put({"ct600_entries": {"1000": "5"}}).status_code, 400)
        self.assertEqual(self.put({"ct600_entries": {"480": "1.234"}}).status_code, 400)
        self.assertEqual(self.put({"ct600_entries": {"480": "x" * 201}}).status_code, 400)
        self.assertEqual(self.put({"ct600_entries": ["480"]}).status_code, 400)

\nclass DeleteAccountsTests(TestCase):""")], "test_ct600_box_typed_by_hand"))
print("Applied." if any(done) else "Already applied.")