"""Adds a printable CT600 'Tax Return' page (Print / Save as PDF) next to the computation document."""
f = "frontend/pages/periods/[id].vue"
s = open(f).read()
if "printCt600" in s:
    print("Already applied."); raise SystemExit

def rep(old, new):
    global s
    assert s.count(old) == 1, old[:70]
    s = s.replace(old, new)

rep("function printAccounts() { window.print() }",
"""const printTarget = ref('')
async function printPaper(target) {
  printTarget.value = target
  await nextTick()
  window.print()
  printTarget.value = ''
}
function printAccounts() { window.print() }
function printComputation() { printPaper('comp') }
function printCt600() { printPaper('ct600') }""")

# computation button and paper
rep('''              <button class="primary" @click="printAccounts">Print / Save as PDF</button></div>
            <div class="paper"><div class="page comp">''',
'''              <button class="primary" @click="printComputation">Print / Save as PDF</button></div>
            <div class="paper" :class="{ skip: printTarget && printTarget !== 'comp' }"><div class="page comp">''')

old_ct = '''          <div v-if="taxResult.ct600" style="margin-top:20px">
            <h2>CT600 preview</h2>
            <div v-if="taxResult.ct600.blocked" class="msg bad">{{ taxResult.ct600.blocked }}</div>
            <template v-else>
              <p class="small muted" style="margin:0">{{ taxResult.ct600.form }} · {{ taxResult.ct600.period.start }} to {{ taxResult.ct600.period.end }}</p>
              <table><thead><tr><th style="width:70px">Box</th><th>Label</th><th class="r">£</th></tr></thead>
                <tbody><tr v-for="(b, k) in taxResult.ct600.boxes" :key="k"><td>{{ b.box ?? '–' }}</td><td>{{ b.label }}</td><td class="r">{{ b.kind === 'money' ? gbp(b.value) : b.value }}</td></tr></tbody></table>
              <div v-for="n in taxResult.ct600.flags" :key="n" class="msg warn small">{{ n }}</div>
            </template>
          </div>'''
new_ct = '''          <div v-if="taxResult.ct600" style="margin-top:20px">
            <h2>Tax return (CT600)</h2>
            <div v-if="taxResult.ct600.blocked" class="msg bad">{{ taxResult.ct600.blocked }}</div>
            <template v-else>
              <div style="display:flex;gap:8px;margin:6px 0">
                <button class="primary" @click="printCt600">Download PDF</button>
              </div>
              <div v-for="n in taxResult.ct600.flags" :key="n" class="msg warn small">{{ n }}</div>
              <div class="paper" :class="{ skip: printTarget !== 'ct600' && printTarget !== '' }"><div class="page comp">
                <h3 style="margin:0">Company Tax Return ({{ taxResult.ct600.form }})</h3>
                <p class="small" style="margin:2px 0 10px">{{ detail.company.name }} · UTR {{ detail.company.utr }} · {{ taxResult.ct600.period.start }} to {{ taxResult.ct600.period.end }}</p>
                <table><thead><tr><th style="width:60px">Box</th><th>Description</th><th class="r">Value</th></tr></thead>
                  <tbody><tr v-for="(b, k) in taxResult.ct600.boxes" :key="k"><td class="bx">{{ b.box ?? '' }}</td><td>{{ b.label }}</td><td class="r">{{ b.kind === 'money' ? gbp(b.value) : b.value }}</td></tr></tbody></table>
                <p class="small muted" style="margin-top:12px">Preview prepared from the saved computation. It has not been sent to HMRC.</p>
              </div></div>
            </template>
          </div>'''
rep(old_ct, new_ct)

rep("  .paper, .paper * { visibility: visible; }",
    "  .paper.skip, .paper.skip * { display: none !important; }\n  .paper, .paper * { visibility: visible; }")
open(f, "w").write(s); print("Applied.")