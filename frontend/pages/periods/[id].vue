<script setup>
const route = useRoute()
const pid = route.params.id

const detail = ref(null)
const accounts = ref([])
const rows = ref([])
const dirty = ref(false)
const loadError = ref('')

const saving = ref(false)
const saveMsg = ref(null)       // { kind, text }
const issues = ref([])          // from the server, valid for the saved version
const uploading = ref(false)

const decl = reactive({ name: '', role: 'director' })
const proceedMsg = ref(null)
const proceeding = ref(false)

const tax = reactive({
  associated: 0, losses: '', distributions: '',
  mode: 'none', total: '',
  opening_main: '', opening_special: '', aia_limit_override: '',
  additions: [], disposals: [],
})
const taxResult = ref(null)
const taxError = ref(null)
const taxLoading = ref(false)

const blank = v => (v === '0.00' || v === null || v === undefined ? '' : v)

async function load() {
  const [d, a] = await Promise.all([api(`/periods/${pid}`), api('/accounts')])
  if (!d.ok) { loadError.value = errText(d.data); return }
  detail.value = d.data
  if (a.ok) accounts.value = a.data
  rows.value = d.data.lines.map(l => ({ code: l.code, name: l.name, debit: blank(l.debit), credit: blank(l.credit), prior_year: l.prior_year ?? '' }))
  if (!rows.value.length) addRow()
  issues.value = d.data.issues
  tax.associated = d.data.company.associated_companies
  dirty.value = false
}
function addRow() { rows.value.push({ code: '', name: '', debit: '', credit: '', prior_year: '' }); dirty.value = true }
function removeRow(i) { rows.value.splice(i, 1); dirty.value = true }
function pickAccount(r) {
  const a = accounts.value.find(x => x.code === r.code)
  r.name = a ? a.name : ''
  dirty.value = true
}

// ---- live totals in whole pence ----
const calc = computed(() => {
  let dr = 0, cr = 0
  const bad = []
  rows.value.forEach((r, i) => {
    const d = toPence(r.debit), c = toPence(r.credit)
    if (d === null || c === null) { bad.push(i); return }
    dr += d; cr += c
  })
  return { dr, cr, diff: dr - cr, bad }
})
const badLines = computed(() => {
  const s = new Set(calc.value.bad)
  if (!dirty.value) issues.value.forEach(i => { if (i.line) s.add(i.line - 1) })
  return s
})

function linesPayload() {
  return rows.value.filter(r => r.code || r.debit || r.credit).map(r => ({
    code: r.code, name: r.name, debit: r.debit, credit: r.credit, prior_year: r.prior_year === '' ? null : r.prior_year,
  }))
}
async function save() {
  saving.value = true; saveMsg.value = null; taxResult.value = null
  const r = await api(`/periods/${pid}/trial-balance`, { method: 'PUT', body: { lines: linesPayload() } })
  saving.value = false
  if (!r.ok) { saveMsg.value = { kind: 'bad', text: errText(r.data) }; return }
  await load()
  issues.value = r.data.issues
  saveMsg.value = r.data.issues.length
    ? { kind: 'warn', text: `Saved as version ${r.data.version}, but it has ${r.data.issues.length} problem(s) to fix before you can proceed.` }
    : { kind: 'ok', text: `Saved as version ${r.data.version}. The trial balance balances.` }
}
async function upload(ev) {
  const file = ev.target.files[0]
  if (!file) return
  uploading.value = true; saveMsg.value = null
  const fd = new FormData(); fd.append('file', file)
  const r = await api(`/periods/${pid}/trial-balance/upload`, { method: 'POST', body: fd })
  uploading.value = false
  ev.target.value = ''
  if (r.ok) {
    await load(); issues.value = r.data.issues
    saveMsg.value = { kind: r.data.issues.length ? 'warn' : 'ok', text: `Uploaded as version ${r.data.version}.` + (r.data.issues.length ? ' It has problems to fix.' : '') }
  } else {
    issues.value = r.data.issues || []
    saveMsg.value = { kind: 'bad', text: 'Upload rejected, nothing was saved. ' + (r.data.detail || 'Fix these lines in your file and upload again.') }
  }
}
function exportCsv() {
  const q = v => /[",\n]/.test(String(v ?? '')) ? '"' + String(v).replace(/"/g, '""') + '"' : String(v ?? '')
  const csv = 'code,name,debit,credit,prior_year\n' + rows.value.map(r => [r.code, r.name, r.debit, r.credit, r.prior_year].map(q).join(',')).join('\n') + '\n'
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }))
  const a = document.createElement('a'); a.href = url; a.download = 'trial-balance-export.csv'; a.click(); URL.revokeObjectURL(url)
}
function downloadTemplate() {
  const csv = 'code,name,debit,credit,prior_year\n' + accounts.value.map(a => `${a.code},${a.name},,,`).join('\n') + '\n'
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }))
  const a = document.createElement('a'); a.href = url; a.download = 'trial-balance-template.csv'; a.click(); URL.revokeObjectURL(url)
}
async function proceed() {
  proceeding.value = true; proceedMsg.value = null
  const r = await api(`/periods/${pid}/proceed`, { method: 'POST', body: { ...decl } })
  proceeding.value = false
  if (r.ok) { proceedMsg.value = { kind: 'ok', text: 'Declaration recorded. Any later change to the trial balance cancels it.' }; await load() }
  else { issues.value = r.data.issues || issues.value; proceedMsg.value = { kind: 'bad', text: r.data.detail || 'Cannot proceed yet. Fix the problems listed above.' }; await load() }
}

// ---- smart review ----
const rev = ref(null)
const revError = ref('')
const revLoading = ref(false)
async function runReview() {
  revLoading.value = true; revError.value = ''; rev.value = null
  const r = await api(`/periods/${pid}/review`)
  revLoading.value = false
  if (r.ok) rev.value = r.data
  else revError.value = r.data.detail || errText(r.data)
}

// ---- tax ----
function addAddition() { tax.additions.push({ date: '', amount: '', pool: 'main', type: 'wda_only', description: '' }) }
function addDisposal() { tax.disposals.push({ date: '', proceeds: '', original_cost: '', pool: 'main' }) }
const openingMsg = ref(null)
async function fillOpening() {
  openingMsg.value = null
  const r = await api(`/periods/${pid}/opening-values`)
  if (!r.ok) { openingMsg.value = { kind: 'bad', text: errText(r.data) }; return }
  if (!r.data.found) { openingMsg.value = { kind: 'warn', text: r.data.detail }; return }
  tax.opening_main = blank(r.data.opening_main)
  tax.opening_special = blank(r.data.opening_special)
  tax.losses = blank(r.data.losses_brought_forward)
  openingMsg.value = { kind: 'ok', text: `Filled from ${r.data.previous_period} (trial balance v${r.data.trial_balance_version}). Check the values, then calculate.` }
}
async function calculate() {
  taxLoading.value = true; taxError.value = null; taxResult.value = null
  const body = { associated_companies: Number(tax.associated) || 0 }
  if (tax.losses !== '') body.losses_brought_forward = tax.losses
  if (tax.distributions !== '') body.exempt_distributions = tax.distributions
  if (tax.mode === 'total') body.capital_allowances = tax.total || '0'
  if (tax.mode === 'pools') {
    body.capital = {
      opening_main: tax.opening_main, opening_special: tax.opening_special,
      additions: tax.additions, disposals: tax.disposals.map(d => ({ ...d, original_cost: d.original_cost || undefined })),
    }
    if (tax.aia_limit_override !== '') body.capital.aia_limit_override = tax.aia_limit_override
  }
  const r = await api(`/periods/${pid}/tax-computation`, { method: 'POST', body })
  taxLoading.value = false
  if (r.ok) taxResult.value = r.data
  else taxError.value = { text: r.data.detail || errText(r.data), issues: r.data.issues || [] }
}

// ---- accounts ----
const acc = ref(null)
const accError = ref('')
const accLoading = ref(false)
async function produceAccounts() {
  accLoading.value = true; accError.value = ''; acc.value = null
  const r = await api(`/periods/${pid}/accounts`)
  accLoading.value = false
  if (r.ok) { acc.value = r.data; fillNotes(r.data.notes) }
  else accError.value = r.data.detail || errText(r.data)
}
const notes = reactive({ average_employees: '', no_advances_to_directors: '', no_off_balance_sheet: '', audit_exemption_claimed: '',
  directors_acknowledge: '', micro_regime_applied: '', approved_on: '', signing_director: '' })
const notesMsg = ref(null)
const yesNoKeys = ['no_advances_to_directors', 'no_off_balance_sheet', 'audit_exemption_claimed', 'directors_acknowledge', 'micro_regime_applied']
function fillNotes(n) {
  notes.average_employees = n.average_employees ?? ''
  notes.approved_on = n.approved_on ?? ''
  notes.signing_director = n.signing_director ?? ''
  yesNoKeys.forEach(k => { notes[k] = n[k] === true ? 'yes' : n[k] === false ? 'no' : '' })
}
async function saveNotes() {
  notesMsg.value = null
  const body = {
    average_employees: notes.average_employees === '' ? null : Number(notes.average_employees),
    approved_on: notes.approved_on || null, signing_director: notes.signing_director,
  }
  yesNoKeys.forEach(k => { body[k] = notes[k] === 'yes' ? true : notes[k] === 'no' ? false : null })
  const r = await api(`/periods/${pid}/accounts-notes`, { method: 'PUT', body })
  if (!r.ok) { notesMsg.value = { kind: 'bad', text: r.data.detail || errText(r.data) }; return }
  notesMsg.value = { kind: 'ok', text: 'Notes saved.' }
  await produceAccounts()
}
const statusChip = s => ({ processing: 'ok', needs_attention: 'bad' }[s] || '')
onMounted(load)
</script>

<template>
  <div v-if="loadError" class="msg bad">{{ loadError }}</div>
  <template v-if="detail">
    <p class="small"><NuxtLink :to="'/companies/' + detail.company.id">← {{ detail.company.name }}</NuxtLink></p>
    <div class="row">
      <div>
        <h1>{{ detail.period.start }} to {{ detail.period.end }}</h1>
        <p class="sub">{{ detail.company.standard === 'FRS105' ? 'FRS 105' : 'FRS 102 Section 1A' }} ·
          {{ detail.version ? 'Trial balance version ' + detail.version : 'No trial balance saved yet' }}</p>
      </div>
      <span class="spacer"></span>
      <span class="chip" :class="statusChip(detail.period.status)">{{ detail.period.status.replace('_', ' ') }}</span>
    </div>

    <!-- 1. TRIAL BALANCE -->
    <div class="card">
      <div class="row" style="margin-bottom:10px">
        <h2 style="margin:0">1. Trial balance</h2><span class="spacer"></span>
        <button class="link" @click="downloadTemplate">Download CSV template</button>
        <button class="link" @click="exportCsv">Export CSV</button>
        <label class="btn" style="margin:0; color:var(--ink)">{{ uploading ? 'Uploading…' : 'Upload CSV' }}
          <input type="file" accept=".csv" style="display:none" @change="upload" :disabled="uploading"></label>
      </div>
      <p class="small muted" style="margin-top:0">Fill it in below or upload the CSV template. PDF and Excel files are not accepted.</p>

      <div style="overflow-x:auto">
        <table>
          <thead><tr><th style="min-width:200px">Account</th><th class="r" style="width:130px">Debit £</th><th class="r" style="width:130px">Credit £</th><th class="r hide-sm" style="width:130px">Prior year £</th><th style="width:36px"></th></tr></thead>
          <tbody>
            <tr v-for="(r, i) in rows" :key="i" :class="{ bad: badLines.has(i) }">
              <td><select v-model="r.code" @change="pickAccount(r)">
                <option value="">Choose account…</option>
                <option v-for="a in accounts" :key="a.code" :value="a.code">{{ a.code }} · {{ a.name }}</option>
                <option v-if="r.code && !accounts.find(a => a.code === r.code)" :value="r.code">{{ r.code }} (not in chart)</option>
              </select></td>
              <td><input class="num" inputmode="decimal" v-model="r.debit" @input="dirty = true" placeholder="0.00"></td>
              <td><input class="num" inputmode="decimal" v-model="r.credit" @input="dirty = true" placeholder="0.00"></td>
              <td class="hide-sm"><input class="num" inputmode="decimal" v-model="r.prior_year" @input="dirty = true" placeholder="optional"></td>
              <td><button class="link" title="Remove line" @click="removeRow(i)">✕</button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="row" style="margin-top:10px"><button @click="addRow">+ Add line</button></div>

      <div class="totals">
        <div><span>Total debit</span><b>{{ gbp(penceToStr(calc.dr)) }}</b></div>
        <div><span>Total credit</span><b>{{ gbp(penceToStr(calc.cr)) }}</b></div>
        <div><span>Difference</span><b :style="{ color: calc.diff === 0 && !calc.bad.length ? 'var(--ok)' : 'var(--bad)' }">
          {{ calc.bad.length ? 'Check amounts' : calc.diff === 0 ? '£0.00 · balanced' : gbp(penceToStr(calc.diff)) }}</b></div>
      </div>

      <div class="row" style="margin-top:14px">
        <button class="primary" :disabled="saving" @click="save">{{ saving ? 'Saving…' : 'Save trial balance' }}</button>
        <span v-if="dirty" class="chip warn">unsaved changes</span>
      </div>
      <div v-if="saveMsg" class="msg" :class="saveMsg.kind">{{ saveMsg.text }}</div>
      <div v-if="issues.length && !dirty" class="msg bad">
        Problems found:
        <ul><li v-for="(i, k) in issues" :key="k">{{ i.message }}</li></ul>
      </div>
    </div>

    <!-- SMART REVIEW -->
    <div class="card">
      <h2>Smart review</h2>
      <p class="small muted" style="margin-top:0">Checks the saved trial balance for things an accountant would look at first. It only points at them; it never changes a number.</p>
      <div class="row">
        <button class="primary" :disabled="revLoading || dirty || !detail.version" @click="runReview">{{ revLoading ? 'Checking…' : 'Run review' }}</button>
        <span v-if="dirty" class="small muted">Save the trial balance first.</span>
      </div>
      <div v-if="revError" class="msg bad">{{ revError }}</div>
      <template v-if="rev">
        <p class="small muted">Trial balance v{{ rev.trial_balance_version }} · {{ rev.warnings }} to look at, {{ rev.findings.length - rev.warnings }} for information</p>
        <div v-if="!rev.findings.length" class="msg ok">Nothing unusual found.</div>
        <div v-for="(f, k) in rev.findings" :key="k" class="msg small" :class="f.level === 'warn' ? 'warn' : ''">
          <b>{{ f.level === 'warn' ? 'Look at this' : 'Info' }}:</b> {{ f.message }}
        </div>
      </template>
    </div>

    <!-- 2. PROCEED -->
    <div class="card">
      <h2>2. Declaration</h2>
      <p class="small muted" style="margin-top:0">Proceed is only accepted when every check passes. Changing the trial balance afterwards cancels the declaration.</p>
      <div v-if="detail.declaration" class="msg ok">Declared by {{ detail.declaration.name }} ({{ detail.declaration.role.replace('_', ' ') }}).</div>
      <div class="grid">
        <div><label>Your name</label><input v-model="decl.name"></div>
        <div><label>You are</label><select v-model="decl.role"><option value="director">A director</option><option value="authorised_agent">An authorised agent</option></select></div>
      </div>
      <div class="row" style="margin-top:12px"><button class="primary" :disabled="proceeding || dirty || !decl.name || !detail.version" @click="proceed">{{ proceeding ? 'Checking…' : 'Proceed' }}</button>
        <span v-if="dirty" class="small muted">Save the trial balance first.</span></div>
      <div v-if="proceedMsg" class="msg" :class="proceedMsg.kind">{{ proceedMsg.text }}</div>
    </div>

    <!-- 3. TAX -->
    <div class="card">
      <h2>3. Corporation tax computation</h2>
      <div class="grid">
        <div><label>Associated companies</label><input type="number" min="0" v-model="tax.associated"></div>
        <div><label>Losses brought forward £</label><input class="num" v-model="tax.losses" placeholder="0.00"></div>
        <div><label>Exempt distributions received £</label><input class="num" v-model="tax.distributions" placeholder="0.00"></div>
      </div>

      <h2 style="margin-top:18px">Capital allowances</h2>
      <div class="tabs">
        <button :class="{ on: tax.mode === 'none' }" @click="tax.mode = 'none'">None</button>
        <button :class="{ on: tax.mode === 'total' }" @click="tax.mode = 'total'">Enter a total</button>
        <button :class="{ on: tax.mode === 'pools' }" @click="tax.mode = 'pools'">Calculate from pools</button>
      </div>
      <div v-if="tax.mode === 'total'" class="grid"><div><label>Total capital allowances £</label><input class="num" v-model="tax.total"></div></div>
      <template v-if="tax.mode === 'pools'">
        <div class="row" style="margin-bottom:10px"><button @click="fillOpening">Fill opening values from previous year</button></div>
        <div v-if="openingMsg" class="msg" :class="openingMsg.kind">{{ openingMsg.text }}</div>
        <div class="grid">
          <div><label>Main pool opening value £</label><input class="num" v-model="tax.opening_main" placeholder="0.00"></div>
          <div><label>Special rate pool opening value £</label><input class="num" v-model="tax.opening_special" placeholder="0.00"></div>
          <div><label>AIA limit for this company £ (needed with associated companies)</label><input class="num" v-model="tax.aia_limit_override" placeholder="default"></div>
        </div>
        <h2 style="margin-top:14px">Additions</h2>
        <table v-if="tax.additions.length">
          <thead><tr><th>Date</th><th>Description</th><th>Pool</th><th>Claim</th><th class="r">Amount £</th><th></th></tr></thead>
          <tbody><tr v-for="(a, i) in tax.additions" :key="i">
            <td><input type="date" v-model="a.date"></td>
            <td><input v-model="a.description"></td>
            <td><select v-model="a.pool"><option value="main">Main</option><option value="special">Special</option></select></td>
            <td><select v-model="a.type"><option value="wda_only">WDA only</option><option value="aia">AIA</option><option value="full_expensing">Full expensing (main)</option><option value="fya_40">40% FYA (main)</option><option value="special_fya">50% FYA (special)</option></select></td>
            <td><input class="num" v-model="a.amount"></td>
            <td><button class="link" @click="tax.additions.splice(i, 1)">✕</button></td></tr></tbody>
        </table>
        <button style="margin-top:8px" @click="addAddition">+ Add addition</button>
        <h2 style="margin-top:14px">Disposals</h2>
        <table v-if="tax.disposals.length">
          <thead><tr><th>Date</th><th>Pool</th><th class="r">Proceeds £</th><th class="r">Original cost £</th><th></th></tr></thead>
          <tbody><tr v-for="(d, i) in tax.disposals" :key="i">
            <td><input type="date" v-model="d.date"></td>
            <td><select v-model="d.pool"><option value="main">Main</option><option value="special">Special</option></select></td>
            <td><input class="num" v-model="d.proceeds"></td><td><input class="num" v-model="d.original_cost"></td>
            <td><button class="link" @click="tax.disposals.splice(i, 1)">✕</button></td></tr></tbody>
        </table>
        <button style="margin-top:8px" @click="addDisposal">+ Add disposal</button>
      </template>

      <div class="row" style="margin-top:18px">
        <button class="primary" :disabled="taxLoading || dirty || !detail.version" @click="calculate">{{ taxLoading ? 'Calculating…' : 'Calculate tax' }}</button>
        <span v-if="dirty" class="small muted">Save the trial balance first.</span>
      </div>
      <div v-if="taxError" class="msg bad">{{ taxError.text }}
        <ul v-if="taxError.issues.length"><li v-for="(i, k) in taxError.issues" :key="k">{{ i.message }}</li></ul></div>

      <div v-if="taxResult" style="margin-top:18px">
        <p class="muted small" style="margin:0">Total corporation tax</p>
        <div class="big">{{ gbp(taxResult.total_tax) }}</div>

        <h2 style="margin-top:20px">Tax bridge</h2>
        <table>
          <tbody>
            <tr><td>Accounting profit (from trial balance v{{ taxResult.trial_balance_version }})</td><td class="r">{{ gbp(taxResult.bridge.accounting_profit) }}</td></tr>
            <tr v-for="l in taxResult.bridge.add_backs" :key="l.code"><td class="muted">+ {{ l.name }} <span class="small">({{ l.flag }}<template v-if="l.overridden">, overridden: {{ l.reason }}</template>)</span></td><td class="r">{{ gbp(l.amount) }}</td></tr>
            <tr v-for="l in taxResult.bridge.deductions" :key="'d' + l.code"><td class="muted">− {{ l.name }}</td><td class="r">{{ gbp(l.amount) }}</td></tr>
            <tr v-if="Number(taxResult.bridge.balancing_charges)"><td class="muted">+ Balancing charges</td><td class="r">{{ gbp(taxResult.bridge.balancing_charges) }}</td></tr>
            <tr><td class="muted">− Capital allowances</td><td class="r">{{ gbp(taxResult.bridge.capital_allowances) }}</td></tr>
            <tr><td><b>Profit after adjustments</b></td><td class="r"><b>{{ gbp(taxResult.bridge.adjusted_profit) }}</b></td></tr>
            <tr v-if="Number(taxResult.bridge.losses_used)"><td class="muted">− Losses used</td><td class="r">{{ gbp(taxResult.bridge.losses_used) }}</td></tr>
            <tr><td><b>Taxable profit</b></td><td class="r"><b>{{ gbp(taxResult.bridge.taxable_profit) }}</b></td></tr>
            <tr v-if="Number(taxResult.bridge.losses_carried_forward)"><td class="muted">Losses carried forward</td><td class="r">{{ gbp(taxResult.bridge.losses_carried_forward) }}</td></tr>
          </tbody>
        </table>

        <div v-if="taxResult.ct600" style="margin-top:20px">
          <h2>CT600 preview</h2>
          <div v-if="taxResult.ct600.blocked" class="msg bad">{{ taxResult.ct600.blocked }}</div>
          <template v-else>
            <p class="small muted" style="margin:0">{{ taxResult.ct600.form }} · {{ taxResult.ct600.period.start }} to {{ taxResult.ct600.period.end }}</p>
            <table><thead><tr><th style="width:70px">Box</th><th>Label</th><th class="r">£</th></tr></thead>
              <tbody><tr v-for="(b, k) in taxResult.ct600.boxes" :key="k"><td>{{ b.box ?? '–' }}</td><td>{{ b.label }}</td><td class="r">{{ b.kind === 'money' ? gbp(b.value) : b.value }}</td></tr></tbody></table>
            <div v-for="n in taxResult.ct600.flags" :key="n" class="msg warn small">{{ n }}</div>
          </template>
        </div>
        <div v-if="taxResult.capital_allowances_schedule">
          <h2 style="margin-top:20px">Capital allowances schedule</h2>
          <table>
            <thead><tr><th>Pool</th><th class="r">Opening</th><th class="r">Additions</th><th class="r">Disposals</th><th class="r">Rate</th><th class="r">Allowance</th><th class="r">Closing</th></tr></thead>
            <tbody><tr v-for="p in taxResult.capital_allowances_schedule.pools" :key="p.pool">
              <td>{{ p.pool }}<span v-if="p.method !== 'wda'" class="small muted"> ({{ p.method.replace('_', ' ') }})</span></td>
              <td class="r">{{ gbp(p.opening_tax_value) }}</td><td class="r">{{ gbp(p.additions_to_pool) }}</td><td class="r">{{ gbp(p.disposal_proceeds) }}</td>
              <td class="r">{{ p.wda_rate }}</td><td class="r">{{ gbp(p.allowance) }}</td><td class="r">{{ gbp(p.closing_tax_value) }}</td></tr></tbody>
          </table>
          <p class="small muted">AIA claimed {{ gbp(taxResult.capital_allowances_schedule.aia_claimed) }} of {{ gbp(taxResult.capital_allowances_schedule.aia_limit) }} · FYA / full expensing {{ gbp(taxResult.capital_allowances_schedule.fya_or_full_expensing_claimed) }}. Closing values become next year's opening values.</p>
        </div>

        <div v-for="c in taxResult.computations" :key="c.start">
          <h2 style="margin-top:20px">Tax charge · {{ c.start }} to {{ c.end }}</h2>
          <table>
            <thead><tr><th>Part</th><th class="r">Profits</th><th class="r">Limits (lower / upper)</th><th>Method</th><th class="r">Gross</th><th class="r">Relief</th><th class="r">Tax</th></tr></thead>
            <tbody><tr v-for="p in c.parts" :key="p.start">
              <td>{{ p.start }} → {{ p.end }}<br><span class="small muted">{{ p.days }} days</span></td>
              <td class="r">{{ gbp(p.profits) }}</td>
              <td class="r small">{{ p.lower_limit ? gbp(p.lower_limit) + ' / ' + gbp(p.upper_limit) : '–' }}</td>
              <td>{{ p.rate }}</td><td class="r">{{ gbp(p.gross_tax) }}</td><td class="r">{{ gbp(p.marginal_relief) }}</td><td class="r">{{ gbp(p.tax) }}</td></tr></tbody>
          </table>
        </div>

        <div v-for="f in [...taxResult.bridge.flags, ...(taxResult.capital_allowances_schedule?.flags || []), ...taxResult.computations.flatMap(c => c.flags)]" :key="f" class="msg warn small">{{ f }}</div>
      </div>
    </div>

    <!-- 4. ACCOUNTS -->
    <div class="card">
      <h2>4. Accounts (FRS 105)</h2>
      <div class="row">
        <button class="primary" :disabled="accLoading || dirty || !detail.version" @click="produceAccounts">{{ accLoading ? 'Preparing…' : 'Produce accounts' }}</button>
        <span v-if="dirty" class="small muted">Save the trial balance first.</span>
      </div>
      <div v-if="accError" class="msg bad">{{ accError }}</div>
      <template v-if="acc">
        <p class="small muted">{{ acc.period.start }} to {{ acc.period.end }} · trial balance v{{ acc.trial_balance_version }}</p>
        <h3>Profit and loss account</h3>
        <table><thead><tr><th></th><th class="r">This year</th><th v-if="acc.pl[0].prior !== null" class="r">Last year</th></tr></thead>
          <tbody>
            <tr v-for="x in acc.pl" :key="x.key"><td>{{ x.label }}</td><td class="r">{{ gbp(x.amount) }}</td><td v-if="x.prior !== null" class="r">{{ gbp(x.prior) }}</td></tr>
            <tr><td><b>Profit or loss for the year</b></td><td class="r"><b>{{ gbp(acc.totals.profit) }}</b></td><td v-if="acc.prior_totals" class="r"></td></tr>
          </tbody></table>
        <h3>Balance sheet</h3>
        <table><thead><tr><th></th><th class="r">This year</th><th v-if="acc.bs[0].prior !== null" class="r">Last year</th></tr></thead>
          <tbody>
            <tr v-for="x in acc.bs" :key="x.key"><td>{{ x.label }}</td><td class="r">{{ gbp(x.amount) }}</td><td v-if="x.prior !== null" class="r">{{ gbp(x.prior) }}</td></tr>
            <tr><td class="muted">Net current assets</td><td class="r">{{ gbp(acc.totals.net_current_assets) }}</td><td v-if="acc.prior_totals" class="r">{{ gbp(acc.prior_totals.net_current_assets) }}</td></tr>
            <tr><td class="muted">Total assets less current liabilities</td><td class="r">{{ gbp(acc.totals.total_assets_less_current_liabilities) }}</td><td v-if="acc.prior_totals" class="r">{{ gbp(acc.prior_totals.total_assets_less_current_liabilities) }}</td></tr>
            <tr><td><b>Net assets</b></td><td class="r"><b>{{ gbp(acc.totals.net_assets) }}</b></td><td v-if="acc.prior_totals" class="r"><b>{{ gbp(acc.prior_totals.net_assets) }}</b></td></tr>
            <tr><td><b>Capital and reserves (incl. this year's result)</b></td><td class="r"><b>{{ gbp(acc.totals.capital_and_reserves) }}</b></td><td v-if="acc.prior_totals" class="r"></td></tr>
          </tbody></table>
        <div v-for="f in acc.flags" :key="f" class="msg warn small">{{ f }}</div>

        <h3>Notes and directors' confirmations</h3>
        <div class="grid">
          <div><label>Average number of employees</label><input type="number" min="0" v-model="notes.average_employees"></div>
          <div><label>Date approved</label><input type="date" v-model="notes.approved_on"></div>
          <div><label>Signing director</label>
            <select v-model="notes.signing_director"><option value="">Choose…</option><option v-for="d in detail.company.directors" :key="d" :value="d">{{ d }}</option></select></div>
          <div v-for="q in [['no_advances_to_directors', 'No advances, credits or guarantees to directors'], ['no_off_balance_sheet', 'No off-balance-sheet arrangements'], ['audit_exemption_claimed', 'Audit exemption claimed'], ['directors_acknowledge', 'Directors acknowledge their responsibilities'], ['micro_regime_applied', 'Accounts follow the micro-entity regime']]" :key="q[0]">
            <label>{{ q[1] }}</label>
            <select v-model="notes[q[0]]"><option value="">Not answered</option><option value="yes">Yes</option><option value="no">No</option></select></div>
        </div>
        <div class="row" style="margin-top:10px"><button class="primary" @click="saveNotes">Save notes</button></div>
        <div v-if="notesMsg" class="msg" :class="notesMsg.kind">{{ notesMsg.text }}</div>
        <h3>Still stopping filing</h3>
        <div v-for="b in acc.blockers" :key="b" class="msg bad small">{{ b }}</div>
      </template>
    </div>
  </template>
</template>