"""Adds the HMRC receipt text to the filing record and a Review & File panel with a receipt download."""
def edit(path, pairs, marker):
    s = open(path).read()
    if marker in s:
        return False
    for old, new in pairs:
        assert s.count(old) == 1, (path, old[:70], s.count(old))
        s = s.replace(old, new)
    open(path, "w").write(s)
    return True

a = edit("filing/views.py", [
 ('"hmrc_return_accepted_at", "hmrc_irmark")\nFILING_RECORD_TEXT_KEYS = ("hmrc_irmark",)   # typed text, not a date and time',
  '"hmrc_return_accepted_at", "hmrc_irmark", "hmrc_receipt")\nFILING_RECORD_TEXT_KEYS = {"hmrc_irmark": 60, "hmrc_receipt": 4000}   # typed text with a maximum length, not a date and time'),
 ('''                if len(v) > 60:
                    return Response({"detail": f"{k} can be at most 60 characters."}, status=400)''',
  '''                if len(v) > FILING_RECORD_TEXT_KEYS[k]:
                    return Response({"detail": f"{k} can be at most {FILING_RECORD_TEXT_KEYS[k]} characters."}, status=400)'''),
], "hmrc_receipt")

f = "frontend/pages/periods/[id].vue"
b = edit(f, [
 ("const filing = reactive({ ch: '', hmrc: '', ret: '', irmark: '', msg: null })",
  "const filing = reactive({ ch: '', hmrc: '', ret: '', irmark: '', receipt: '', msg: null })\nfunction downloadReceipt() {\n  const text = `HMRC receipt\\nAccepted: ${det.filing_record.hmrc_return_accepted_at}\\nIRmark: ${det.filing_record.hmrc_irmark || ''}\\n\\n${det.filing_record.hmrc_receipt || ''}\\n`\n  const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }))\n  const el = document.createElement('a'); el.href = url; el.download = `hmrc-receipt-${pid}.txt`; el.click(); URL.revokeObjectURL(url)\n}"),
 ("hmrc_return_accepted_at: filing.ret, hmrc_irmark: filing.irmark } } })",
  "hmrc_return_accepted_at: filing.ret, hmrc_irmark: filing.irmark, hmrc_receipt: filing.receipt } } })"),
 ("filing.irmark = det.filing_record.hmrc_irmark || ''",
  "filing.irmark = det.filing_record.hmrc_irmark || ''; filing.receipt = det.filing_record.hmrc_receipt || ''"),
 ('''<template v-if="det.filing_record.hmrc_irmark"> IRmark: {{ det.filing_record.hmrc_irmark }}.</template></p>''',
  '''<template v-if="det.filing_record.hmrc_irmark"> IRmark: {{ det.filing_record.hmrc_irmark }}.</template></p>
        <div v-if="det.filing_record.hmrc_return_accepted_at" class="card" style="margin:8px 0">
          <h3 style="margin:0 0 4px">Review &amp; File</h3>
          <p class="small muted" style="margin:0 0 6px">Recorded by hand<template v-if="det.filing_record.recorded_by"> by {{ det.filing_record.recorded_by }}</template>. Nothing was sent from this system.</p>
          <pre v-if="det.filing_record.hmrc_receipt" style="white-space:pre-wrap;margin:0 0 6px">{{ det.filing_record.hmrc_receipt }}</pre>
          <button @click="downloadReceipt">Download receipt</button>
        </div>'''),
 ('''            <div><label>IRmark from the HMRC receipt</label><input v-model="filing.irmark" maxlength="60"></div>''',
  '''            <div><label>IRmark from the HMRC receipt</label><input v-model="filing.irmark" maxlength="60"></div>
            <div><label>HMRC receipt text</label><textarea v-model="filing.receipt" rows="4" maxlength="4000"></textarea></div>'''),
], "downloadReceipt")

c = edit("filing/tests/test_details.py", [
 ('''    def test_irmark_is_not_read_as_a_date_but_is_length_limited(self):''',
  '''    def test_receipt_text_saves_and_is_length_limited(self):
        r = self.put({"filing_record": {"hmrc_receipt": "Your return was received."}})
        self.assertEqual(r.json()["filing_record"]["hmrc_receipt"], "Your return was received.")
        self.assertEqual(self.put({"filing_record": {"hmrc_receipt": "x" * 4001}}).status_code, 400)

    def test_irmark_is_not_read_as_a_date_but_is_length_limited(self):'''),
], "test_receipt_text_saves")
print("Applied." if (a or b or c) else "Already applied.")  