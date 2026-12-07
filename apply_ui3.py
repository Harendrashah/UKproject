p = "frontend/pages/periods/[id].vue"
s = open(p).read()
skipped = []


def rep(name, a, b):
    global s
    n = s.count(a)
    if n != 1:
        skipped.append(f"{name}: expected text found {n} times")
        return
    s = s.replace(a, b)
    print("applied:", name)


rep("Contents: save manual_status",
    "body: { contents: det.contents, standard: det.standard } })",
    "body: { contents: det.contents, standard: det.standard, manual_status: det.manual_status } })")
rep("Contents: Status select",
    """        <dt>Status</dt><dd>{{ stage }}</dd>
      </dl>
      <h2 style="margin-top:20px">Contents to include</h2>""",
    """        <dt>Status</dt>
        <dd><select v-model="det.manual_status" style="max-width:300px" aria-label="Status of accounts"><option v-for="m in MANUAL_STATUSES" :key="m[0]" :value="m[0]">{{ m[1] }}</option></select>
          <span class="small muted" style="display:block;margin-top:4px">Your own progress note (same as on the Status tab). Filing checks: {{ stage }}.</span></dd>
      </dl>
      <h2 style="margin-top:20px">Contents to include</h2>""")
rep("View: third format option",
    """<option value="ixbrl" disabled>iXBRL (not built yet)</option>""",
    """<option value="ixbrl" disabled>iXBRL (not built yet)</option><option value="ixbrl_tagged" disabled>iXBRL with tagged facts highlighted (not built yet)</option>""")
rep("Check & File: Goto Tax Return button",
    """<button @click="tab = 'contents'">Change date of approval</button>""",
    """<button @click="tab = 'contents'">Change date of approval</button>
          <button @click="gotoTax">Goto Tax Return</button>""")
rep("Check & File: computation anchor",
    """        <h2>Corporation tax computation</h2>""", """        <h2 id="ct-computation">Corporation tax computation</h2>""")
rep("Check & File: gotoTax function",
    """// ---- manual status (your own""",
    """function gotoTax() { document.getElementById('ct-computation')?.scrollIntoView({ behavior: 'smooth' }) }
// ---- manual status (your own""")

open(p, "w").write(s)
print("DONE")
for x in skipped:
    print("SKIPPED ->", x)