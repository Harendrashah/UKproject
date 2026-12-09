"""Adds the HMRC tax-return record (accepted time and IRmark) and enables the two download buttons."""
import os

def sub(path, old, new):
    s = open(path).read()
    if new in s:
        return False
    assert s.count(old) == 1, (path, old[:60], s.count(old))
    open(path, "w").write(s.replace(old, new))
    return True

changed = []
v = "filing/views.py"
changed.append(sub(v, 'FILING_RECORD_KEYS = ("companies_house_accepted_at", "hmrc_attached_at")',
 'FILING_RECORD_KEYS = ("companies_house_accepted_at", "hmrc_attached_at", "hmrc_return_accepted_at", "hmrc_irmark")\nFILING_RECORD_TEXT_KEYS = ("hmrc_irmark",)   # typed text, not a date and time'))
changed.append(sub(v, '''            v = (v or "")
            if v:
                try:''', '''            v = (v or "")
            if k in FILING_RECORD_TEXT_KEYS:
                v = str(v).strip()
                if len(v) > 60:
                    return Response({"detail": f"{k} can be at most 60 characters."}, status=400)
            elif v:
                try:'''))
f = "frontend/pages/periods/[id].vue"
changed.append(sub(f, '<button disabled title="PDF output is not built yet">Download accounts (PDF)</button>', '<button @click="openPdf">Download accounts (PDF)</button>'))
changed.append(sub(f, '<button disabled title="iXBRL output is not built yet">Download accounts (HTML/XBRL)</button>', '<button @click="downloadIxbrl">Download accounts (HTML/XBRL)</button>'))
changed.append(sub(f, "const filing = reactive({ ch: '', hmrc: '', msg: null })", "const filing = reactive({ ch: '', hmrc: '', ret: '', irmark: '', msg: null })\nfunction openPdf() { viewFormat.value = 'pdf'; tab.value = 'view' }"))
changed.append(sub(f, "body: { filing_record: { companies_house_accepted_at: filing.ch, hmrc_attached_at: filing.hmrc } } })", "body: { filing_record: { companies_house_accepted_at: filing.ch, hmrc_attached_at: filing.hmrc, hmrc_return_accepted_at: filing.ret, hmrc_irmark: filing.irmark } } })"))
changed.append(sub(f, "filing.hmrc = (det.filing_record.hmrc_attached_at || '').slice(0, 16)", "filing.hmrc = (det.filing_record.hmrc_attached_at || '').slice(0, 16)\n  filing.ret = (det.filing_record.hmrc_return_accepted_at || '').slice(0, 16); filing.irmark = det.filing_record.hmrc_irmark || ''"))
changed.append(sub(f, '''        <p v-else class="muted" style="margin:4px 0">Not recorded as attached to a company tax return.</p>''', '''        <p v-else class="muted" style="margin:4px 0">Not recorded as attached to a company tax return.</p>
        <p v-if="det.filing_record.hmrc_return_accepted_at" style="margin:4px 0"><b>The tax return was accepted by HMRC on {{ fmtWhen(det.filing_record.hmrc_return_accepted_at) }}.</b><template v-if="det.filing_record.hmrc_irmark"> IRmark: {{ det.filing_record.hmrc_irmark }}.</template></p>'''))
changed.append(sub(f, '''            <div><label>Attached to company tax return</label><input type="datetime-local" v-model="filing.hmrc"></div>''', '''            <div><label>Attached to company tax return</label><input type="datetime-local" v-model="filing.hmrc"></div>
            <div><label>Tax return accepted by HMRC</label><input type="datetime-local" v-model="filing.ret"></div>
            <div><label>IRmark from the HMRC receipt</label><input v-model="filing.irmark" maxlength="60"></div>'''))
t = "filing/tests/test_details.py"
s = open(t).read()
if "test_tax_return_record_saves_text_and_date" not in s:
    anchor = "\n\nclass DeleteAccountsTests(TestCase):"
    assert s.count(anchor) == 1
    new = '''
    def test_tax_return_record_saves_text_and_date(self):
        r = self.put({"filing_record": {"hmrc_return_accepted_at": "2026-08-04T12:01", "hmrc_irmark": "ABC123"}})
        self.assertEqual(r.status_code, 200, r.content)
        fr = r.json()["filing_record"]
        self.assertEqual((fr["hmrc_return_accepted_at"], fr["hmrc_irmark"]), ("2026-08-04T12:01", "ABC123"))

    def test_irmark_is_not_read_as_a_date_but_is_length_limited(self):
        self.assertEqual(self.put({"filing_record": {"hmrc_irmark": "x" * 61}}).status_code, 400)
        self.assertEqual(self.put({"filing_record": {"hmrc_return_accepted_at": "not a date"}}).status_code, 400)
'''
    open(t, "w").write(s.replace(anchor, "\n" + new.rstrip("\n") + "\n" + anchor)); changed.append(True)
print("Applied." if any(changed) else "Already applied.")