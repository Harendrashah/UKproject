<script setup>
const route = useRoute()
const auth = useAuth()
const pid = route.params.id

const TABS = [['status', 'Status'], ['details', 'Details'], ['tb', 'Trial balance'], ['contents', 'Contents'], ['notes', 'Notes'], ['view', 'View'], ['check', 'Check & File']]
const tab = ref('tb')

const detail = ref(null)
const accounts = ref([])
const grid = ref([])            // one entry per trial balance line: { code, name, section, bs, heading, extra, cur, prior }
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

// ---- amounts: one signed column, debit positive, credit negative, whole pence ----
function signedPence(t) {
  let s = String(t ?? '').trim().replace(/[£,\s]/g, '')
  if (s === '') return 0
  let neg = false
  if (/^\(.*\)$/.test(s)) { neg = true; s = s.slice(1, -1) }
  if (s.startsWith('-')) { neg = !neg; s = s.slice(1) }
  if (!/^\d+(\.\d{1,2})?$/.test(s)) return null
  const parts = s.split('.')
  const p = Number(parts[0]) * 100 + Number(((parts[1] || '') + '00').slice(0, 2))
  return p === 0 ? 0 : (neg ? -p : p)
}
function plain(p) {                       // "-1234.50", for sending to the server
  const a = Math.abs(p)
  return (p < 0 ? '-' : '') + Math.floor(a / 100) + '.' + String(a % 100).padStart(2, '0')
}
function show(p) {                        // "(1,234.50)" for credits, "" for nothing
  if (!p) return ''
  const a = Math.abs(p)
  const s = Math.floor(a / 100).toLocaleString('en-GB') + '.' + String(a % 100).padStart(2, '0')
  return p < 0 ? `(${s})` : s
}
function money(p) {                       // summary panel: always shows a number
  if (!p) return '0'
  return show(p)
}
function tidy(e, k) {
  const p = signedPence(e[k])
  if (p !== null) e[k] = show(p)
}

async function load() {
  const [d, a] = await Promise.all([api(`/periods/${pid}`), api('/accounts')])
  if (!d.ok) { loadError.value = errText(d.data); return }
  detail.value = d.data
  if (a.ok) accounts.value = a.data
  const saved = {}
  d.data.lines.forEach(l => { saved[l.code] = l })
  const inChart = new Set(accounts.value.map(x => x.code))
  const entry = (code, name, section, bs, heading, extra) => {
    const l = saved[code]
    const cur = l ? Math.round(Number(l.debit) * 100) - Math.round(Number(l.credit) * 100) : 0
    const prior = l && l.prior_year !== null && l.prior_year !== undefined ? Math.round(Number(l.prior_year) * 100) : 0
    return { code, name, section, bs, heading, extra, cur: show(cur), prior: show(prior) }
  }
  const list = accounts.value.filter(x => x.section).map(x => entry(x.code, x.name, x.section, x.is_balance_sheet, x.heading, false))
  // lines saved on an older chart stay visible and keep counting in the totals
  d.data.lines.filter(l => !accounts.value.find(x => x.code === l.code && x.section)).forEach(l => {
    const acc = accounts.value.find(x => x.code === l.code)
    list.push(entry(l.code, l.name || (acc && acc.name) || l.code, 'Other lines (not in the standard layout)', acc ? acc.is_balance_sheet : true, acc ? acc.heading : '', true))
  })
  grid.value = list
  issues.value = d.data.issues
  tax.associated = d.data.company.associated_companies
  dirty.value = false
  loadNotes()
  loadDetails()
}
// ---- paste a trial balance from the clipboard (copied from Excel) ----
const paste = reactive({ open: false, text: '', errors: [], done: '' })
function applyPaste() {
  paste.errors = []; paste.done = ''
  const byCode = new Map(grid.value.map(e => [e.code.toUpperCase(), e]))
  const rows = paste.text.split(/\r?\n/).map(l => l.split('\t').map(c => c.trim())).filter(r => r.some(c => c))
  if (rows.length && /^(code|name|account|line)$/i.test(rows[0][0])) rows.shift()
  const todo = []
  rows.forEach((r, i) => {
    const n = i + 1
    if (r.length < 2) { paste.errors.push(`Row ${n}: needs a code or name, then the current year amount (separate columns with a tab, as Excel does).`); return }
    let e = byCode.get(r[0].toUpperCase())
    if (!e) {
      const found = grid.value.filter(x => x.name.toLowerCase() === r[0].toLowerCase())
      if (found.length === 1) e = found[0]
      else { paste.errors.push(found.length ? `Row ${n}: "${r[0]}" appears in more than one section. Use the code (such as B026) instead.` : `Row ${n}: "${r[0]}" is not a line in the trial balance.`); return }
    }
    const cur = signedPence(r[1]), pri = r.length > 2 ? signedPence(r[2]) : 0
    if (cur === null || pri === null) { paste.errors.push(`Row ${n}: "${r[1]}${r.length > 2 ? ' / ' + r[2] : ''}" is not a valid amount.`); return }
    todo.push([e, cur, r.length > 2 && r[2] !== '' ? pri : null, n])
  })
  const seen = new Set()
  todo.forEach(t => { if (seen.has(t[0].code)) paste.errors.push(`Row ${t[3]}: ${t[0].code} ${t[0].name} is pasted twice.`); seen.add(t[0].code) })
  if (!rows.length) paste.errors.push('Nothing to paste.')
  if (paste.errors.length) return                  // nothing is applied unless every row is good
  todo.forEach(([e, cur, pri]) => { e.cur = show(cur); if (pri !== null) e.prior = show(pri) })
  dirty.value = true
  paste.done = `${todo.length} line(s) filled in. Check them, then Save changes.`
  paste.text = ''
}
// ---- layout: Profit & Loss / Balance Sheet, then sections ----
const layout = computed(() => {
  const tops = [{ name: 'Profit & Loss', bs: false, sections: [] }, { name: 'Balance Sheet', bs: true, sections: [] }]
  for (const e of grid.value) {
    if (e.extra) continue
    const top = tops[e.bs ? 1 : 0]
    let sec = top.sections.find(s => s.name === e.section)
    if (!sec) { sec = { name: e.section, lines: [] }; top.sections.push(sec) }
    sec.lines.push(e)
  }
  return tops
})
const extras = computed(() => grid.value.filter(e => e.extra))

// ---- live totals in whole pence ----
const calc = computed(() => {
  const t = { profit: [0, 0], assets: [0, 0], funds: [0, 0], diff: [0, 0], bad: new Set() }
  for (const e of grid.value) {
    ['cur', 'prior'].forEach((k, i) => {
      const p = signedPence(e[k])
      if (p === null) { t.bad.add(e.code); return }
      t.diff[i] += p
      if (!e.bs) t.profit[i] -= p
      else if (e.heading === 'capital_reserves') t.funds[i] -= p
      else t.assets[i] += p
    })
  }
  t.funds = t.funds.map((f, i) => f + t.profit[i])
  return t
})
const hasPrior = computed(() => grid.value.some(e => String(e.prior).trim() !== ''))
const badCodes = computed(() => {
  const s = new Set(calc.value.bad)
  if (!dirty.value && detail.value) issues.value.forEach(i => { const l = detail.value.lines[(i.line || 0) - 1]; if (l) s.add(l.code) })
  return s
})

function linesPayload() {
  const out = []
  for (const e of grid.value) {
    const c = signedPence(e.cur) || 0, p = signedPence(e.prior) || 0
    if (!c && !p) continue
    out.push({
      code: e.code, name: e.name,
      debit: c > 0 ? plain(c) : '', credit: c < 0 ? plain(-c) : '',
      prior_year: hasPrior.value ? plain(p) : null,
    })
  }
  return out
}
async function save() {
  if (calc.value.bad.size) { saveMsg.value = { kind: 'bad', text: 'Some amounts are not valid numbers. Fix the highlighted lines.' }; return }
  saving.value = true; saveMsg.value = null; taxResult.value = null; acc.value = null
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
function download(name, csv) {
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }))
  const a = document.createElement('a'); a.href = url; a.download = name; a.click(); URL.revokeObjectURL(url)
}
function exportCsv() {
  const q = v => /[",\n]/.test(String(v ?? '')) ? '"' + String(v).replace(/"/g, '""') + '"' : String(v ?? '')
  download('trial-balance-export.csv', 'code,name,debit,credit,prior_year\n' + linesPayload().map(r => [r.code, r.name, r.debit, r.credit, r.prior_year ?? ''].map(q).join(',')).join('\n') + '\n')
}
function downloadTemplate() {
  download('trial-balance-template.csv', 'code,name,debit,credit,prior_year\n' + accounts.value.filter(a => a.section).map(a => `${a.code},"${a.section} - ${a.name}",,,`).join('\n') + '\n')
}
async function proceed() {
  proceeding.value = true; proceedMsg.value = null
  const r = await api(`/periods/${pid}/proceed`, { method: 'POST', body: { ...decl } })
  proceeding.value = false
  if (r.ok) { proceedMsg.value = { kind: 'ok', text: 'Declaration recorded. Any later change to the trial balance cancels it.' }; await load() }
  else { issues.value = r.data.issues || issues.value; proceedMsg.value = { kind: 'bad', text: r.data.detail || 'Cannot proceed yet. Fix the problems listed on the Status tab.' }; await load() }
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
const blank = v => (v === '0.00' || v === null || v === undefined ? '' : v)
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

// ---- accounts and notes ----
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
const confirmations = [['no_advances_to_directors', 'No advances, credits or guarantees to directors'], ['no_off_balance_sheet', 'No off-balance-sheet arrangements'], ['audit_exemption_claimed', 'Audit exemption claimed'], ['directors_acknowledge', 'Directors acknowledge their responsibilities'], ['micro_regime_applied', 'Accounts follow the micro-entity regime']]
function fillNotes(n) {
  notes.average_employees = n.average_employees ?? ''
  notes.approved_on = n.approved_on ?? ''
  notes.signing_director = n.signing_director ?? ''
  yesNoKeys.forEach(k => { notes[k] = n[k] === true ? 'yes' : n[k] === false ? 'no' : '' })
}
async function loadNotes() {
  const r = await api(`/periods/${pid}/accounts-notes`)
  if (r.ok) fillNotes(r.data)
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
  notesMsg.value = { kind: 'ok', text: 'Saved.' }
  if (acc.value) await produceAccounts()
}
// ---- details tab ----
const det = reactive({ comparative: null, accountant_name: '', accountant_address: '', company_secretary: '', incorporated_in: '', trading_status: '', wound_up: false, standard: '', directors: [], from_company: true, contents: {}, manual_status: '', wording: {}, prior_period_id: null, prior_options: [] })
const COUNTRIES = [['', 'Not answered'], ['england_and_wales', 'England and Wales'], ['wales', 'Wales'], ['scotland', 'Scotland'], ['northern_ireland', 'Northern Ireland']]
const CONTENT_ITEMS = [['cover_sheet', 'Cover sheet'], ['table_of_contents', 'Table of contents'], ['company_information', 'Company information'], ['directors_report', "Directors' report"], ['accountants_report', "Accountants' report"], ['detailed_income_statement', 'Detailed income statement'], ['draft_watermark', 'Mark draft accounts with watermark']]
const detMsg = ref(null)
function fillDetails(j) {
  det.comparative = j.comparative; det.accountant_name = j.accountant_name; det.accountant_address = j.accountant_address
  det.company_secretary = j.company_secretary; det.incorporated_in = j.incorporated_in; det.wound_up = j.wound_up; det.standard = j.standard
  det.trading_status = j.trading_status; det.directors = j.directors.map(d => ({ ...d })); det.from_company = j.directors_from_company_record; det.contents = { ...j.contents }
  det.manual_status = j.manual_status; det.wording = { ...j.wording }; det.prior_period_id = j.prior_period_id; det.prior_options = j.prior_options
}
function addDirector() { det.directors.push({ name: '', appointed: '', resigned: '', gender: '' }) }
function removeDirector(i) { det.directors.splice(i, 1) }
const directorNames = computed(() => det.directors.map(d => d.name.trim()).filter(Boolean))
async function loadDetails() {
  const r = await api(`/periods/${pid}/details`)
  if (r.ok) fillDetails(r.data)
}
async function saveDetails() {
  detMsg.value = null
  const r = await api(`/periods/${pid}/details`, { method: 'PUT', body: {
    accountant_name: det.accountant_name, accountant_address: det.accountant_address, company_secretary: det.company_secretary,
    incorporated_in: det.incorporated_in, trading_status: det.trading_status, wound_up: det.wound_up,
    directors: det.directors.filter(d => d.name.trim()), prior_period_id: det.prior_period_id,
  } })
  if (!r.ok) { detMsg.value = { kind: 'bad', text: r.data.detail || errText(r.data) }; return }
  fillDetails(r.data)
  detMsg.value = { kind: 'ok', text: 'Saved.' }
}
async function saveContents() {
  notesMsg.value = null
  const r = await api(`/periods/${pid}/details`, { method: 'PUT', body: { contents: det.contents, standard: det.standard } })
  if (!r.ok) { notesMsg.value = { kind: 'bad', text: r.data.detail || errText(r.data) }; return }
  fillDetails(r.data)
  await saveNotes()
}
// ---- manual status (your own progress note; it does not change any filing check) ----
const MANUAL_STATUSES = [['', 'Not set'], ['in_progress', 'In progress'], ['awaiting_approval', 'Awaiting approval'], ['approved', 'Approved']]
const statusMsg = ref(null)
async function saveStatus() {
  statusMsg.value = null
  const r = await api(`/periods/${pid}/details`, { method: 'PUT', body: { manual_status: det.manual_status } })
  if (!r.ok) { statusMsg.value = { kind: 'bad', text: r.data.detail || errText(r.data) }; return }
  fillDetails(r.data)
  statusMsg.value = { kind: 'ok', text: 'Saved.' }
}

// ---- wording editor behind the Edit buttons on the Contents tab ----
const edit = reactive({ key: '', text: '', msg: null })
function openEdit(k) { edit.key = k; edit.text = det.wording[k] || ''; edit.msg = null }
async function saveWording() {
  edit.msg = null
  const r = await api(`/periods/${pid}/details`, { method: 'PUT', body: { wording: { [edit.key]: edit.text } } })
  if (!r.ok) { edit.msg = { kind: 'bad', text: r.data.detail || errText(r.data) }; return }
  fillDetails(r.data)
  edit.msg = { kind: 'ok', text: 'Saved.' }
}

// ---- delete accounts (Admin only; the server checks the role and the typed date) ----
const del = reactive({ open: false, text: '', msg: null })
async function deleteAccounts() {
  del.msg = null
  const r = await api(`/periods/${pid}/delete`, { method: 'POST', body: { confirm: del.text.trim() } })
  if (!r.ok) { del.msg = { kind: 'bad', text: r.data.detail || errText(r.data) }; return }
  await navigateTo('/companies/' + r.data.company_id)
}

// ---- Format to preview: lines grouped by heading (working layout, not the statutory format) ----
const preview = ref(false)
const HEADING_LABELS = { turnover: 'Turnover', raw_materials: 'Raw materials and consumables', staff_costs: 'Staff costs', depreciation: 'Depreciation',
  other_charges: 'Other charges', other_income: 'Other income', tax: 'Tax', fixed_assets: 'Fixed assets', current_assets: 'Current assets',
  prepayments: 'Prepayments', called_up_unpaid: 'Called up share capital not paid', creditors_within_1yr: 'Creditors due within one year',
  creditors_after_1yr: 'Creditors due after more than one year', provisions: 'Provisions for liabilities', accruals_deferred_income: 'Accruals and deferred income',
  capital_reserves: 'Capital and reserves' }
const previewRows = computed(() => {
  const tops = [{ name: 'Profit & Loss', groups: new Map() }, { name: 'Balance Sheet', groups: new Map() }]
  for (const e of grid.value) {
    const c = signedPence(e.cur), p = signedPence(e.prior)
    if (!c && !p) continue
    const g = tops[e.bs ? 1 : 0].groups
    const key = e.heading || 'unmapped'
    if (!g.has(key)) g.set(key, { label: HEADING_LABELS[key] || 'Not mapped to a heading', cur: 0, prior: 0, n: 0 })
    const r = g.get(key); r.cur += c || 0; r.prior += p || 0; r.n += 1
  }
  return tops.map(t => ({ name: t.name, groups: [...t.groups.values()] }))
})
// the View and Check & File tabs read the saved trial balance, so they prepare the accounts when opened
watch(tab, t => { if ((t === 'view' || t === 'check') && !acc.value && !accLoading.value && detail.value && detail.value.version && !dirty.value) produceAccounts() })

const statusChip = s => ({ processing: 'ok', needs_attention: 'bad' }[s] || '')
const fmtDate = iso => iso ? iso.split('-').reverse().join('/') : ''
const stage = computed(() => {
  if (!detail.value || !detail.value.version) return 'Not started'
  return detail.value.declaration ? 'Declared' : 'Draft'
})
onMounted(load)
</script>

<template>
  <div v-if="loadError" class="msg bad">{{ loadError }}</div>
  <template v-if="detail">
    <p class="small"><NuxtLink :to="'/companies/' + detail.company.id">← Go to Client dashboard</NuxtLink></p>
    <h1>{{ detail.company.name }} - accounts for year ended {{ fmtDate(detail.period.end) }}</h1>
    <nav class="tabbar">
      <button v-for="t in TABS" :key="t[0]" :class="{ on: tab === t[0] }" @click="tab = t[0]">{{ t[1] }}</button>
    </nav>

    <!-- STATUS -->
    <div v-if="tab === 'status'" class="card">
      <h2>Status of accounts</h2>
      <dl class="facts">
        <dt>Status</dt><dd><span class="chip" :class="stage === 'Declared' ? 'ok' : ''">{{ stage }}</span>
          <span v-if="detail.declaration" class="small muted"> · declared by {{ detail.declaration.name }} ({{ detail.declaration.role.replace('_', ' ') }})</span></dd>
        <dt>Period status</dt><dd><span class="chip" :class="statusChip(detail.period.status)">{{ detail.period.status.replace('_', ' ') }}</span></dd>
        <dt>Manual status</dt>
        <dd><select v-model="det.manual_status" style="max-width:220px" aria-label="Manual status"><option v-for="m in MANUAL_STATUSES" :key="m[0]" :value="m[0]">{{ m[1] }}</option></select>
          <button style="margin-left:10px" @click="saveStatus">Save</button>
          <span v-if="statusMsg" class="small" :class="statusMsg.kind === 'ok' ? 'chip ok' : 'chip bad'" style="margin-left:10px">{{ statusMsg.text }}</span>
          <span class="small muted" style="display:block;margin-top:4px">Your own progress note. It does not change any check or let anything be filed.</span></dd>
        <dt>Trial balance</dt><dd>{{ detail.version ? 'Version ' + detail.version : 'None saved yet' }}</dd>
        <dt>Errors &amp; warnings</dt>
        <dd>
          <span v-if="!issues.length" class="chip ok">None</span>
          <ul v-else class="plainlist"><li v-for="(i, k) in issues" :key="k" class="msg bad small">{{ i.message }}</li></ul>
          <span class="small muted" style="display:block;margin-top:6px">The checks listed here must pass before you can proceed. Filing blockers are on the Check &amp; File tab.</span>
        </dd>
      </dl>
    </div>

    <!-- DETAILS -->
    <div v-else-if="tab === 'details'">
      <div class="msg warn">To edit read only fields go to the <NuxtLink :to="'/companies/' + detail.company.id">client record</NuxtLink>.</div>
      <div class="card">
        <div class="row" style="margin-bottom:10px">
          <button class="primary" @click="saveDetails">Save changes</button>
          <NuxtLink :to="'/companies/' + detail.company.id"><button>Client Dashboard</button></NuxtLink>
          <span class="spacer"></span>
          <button v-if="auth.user && auth.user.role === 'admin'" @click="del.open = !del.open">Delete accounts</button>
        </div>
        <div v-if="del.open" class="msg bad">
          <strong>Delete these accounts?</strong> This removes the trial balance, notes and details for the period ending {{ fmtDate(detail.period.end) }}. It cannot be undone. Only an Admin can do this, and a period with a declaration cannot be deleted.
          <div class="row" style="margin-top:8px">
            <input v-model="del.text" :placeholder="'Type ' + detail.period.end + ' to confirm'" style="max-width:260px" aria-label="Type the period end date to confirm">
            <button :disabled="del.text.trim() !== detail.period.end" @click="deleteAccounts">Delete for good</button>
            <button @click="del.open = false; del.text = ''">Cancel</button>
          </div>
          <div v-if="del.msg" class="msg" :class="del.msg.kind" style="margin-top:8px">{{ del.msg.text }}</div>
        </div>
        <h2>Period</h2>
        <dl class="facts">
          <dt>Current period start date</dt><dd>{{ fmtDate(detail.period.start) }}</dd>
          <dt>Current period end date</dt><dd>{{ fmtDate(detail.period.end) }}</dd>
          <dt>Comparative period</dt>
          <dd><select v-model="det.prior_period_id" style="max-width:300px" aria-label="Comparative period">
              <option :value="null">{{ detail.period.is_first_period ? 'None, this is the first period' : 'No prior period linked' }}</option>
              <option v-for="o in det.prior_options" :key="o.id" :value="o.id">{{ fmtDate(o.start) }} to {{ fmtDate(o.end) }}</option></select>
            <span class="small muted" style="display:block;margin-top:4px">Only earlier periods of this company are listed. Save changes to apply.</span></dd>
          <dt>First period for this company</dt><dd>{{ detail.period.is_first_period ? 'Yes' : 'No' }}</dd>
        </dl>
        <h2 style="margin-top:20px">Business information</h2>
        <dl class="facts">
          <dt>Company number</dt><dd>{{ detail.company.number }}</dd>
          <dt>UTR</dt><dd>{{ detail.company.utr }}</dd>
          <dt>Incorporated</dt>
          <dd><select v-model="det.incorporated_in" style="max-width:260px"><option v-for="c in COUNTRIES" :key="c[0]" :value="c[0]">{{ c[1] }}</option></select>
            <span class="small muted"> on {{ fmtDate(detail.company.incorporation_date) }}</span></dd>
          <dt>Registered office</dt><dd>{{ detail.company.registered_address }}</dd>
          <dt>Accounting standard</dt><dd>{{ det.standard === 'FRS105' ? 'Micro-entity company (FRS 105)' : 'Small company (FRS 102 Section 1A)' }} <span class="small muted">(change it on the Contents tab)</span></dd>
          <dt>Associated companies</dt><dd>{{ detail.company.associated_companies }}</dd>
        </dl>
        <h2 style="margin-top:20px">Accountant and secretary</h2>
        <div class="grid" style="max-width:720px">
          <div><label>Name of accountant</label><input v-model="det.accountant_name" maxlength="200"></div>
          <div><label>Name of company secretary</label><input v-model="det.company_secretary" maxlength="200"></div>
          <div style="grid-column: 1 / -1"><label>Address of accountant</label><textarea v-model="det.accountant_address" rows="2" maxlength="500"></textarea></div>
        </div>
        <h2 style="margin-top:20px">Status</h2>
        <dl class="facts">
          <dt>Trading status in this period</dt>
          <dd><select v-model="det.trading_status" style="max-width:260px"><option value="">Not answered</option><option value="trading">Company is trading</option><option value="never_traded">Company has never traded</option><option value="dormant">Company is dormant</option></select></dd>
          <dt>Company is being wound up</dt><dd><input type="checkbox" v-model="det.wound_up" aria-label="Company is being wound up"></dd>
          <dt>Audit exempt under s479A</dt><dd class="small muted">Answered on the Notes tab ("Audit exemption claimed").</dd>
        </dl>
        <h2 style="margin-top:20px">Directors during the period</h2>
        <p v-if="det.from_company" class="small muted">Names are from the client record. Add appointed or resigned dates only if they changed during or before this period.</p>
        <table>
          <thead><tr><th>Name</th><th>Date appointed</th><th>Date resigned</th><th>Gender</th><th></th></tr></thead>
          <tbody><tr v-for="(d, i) in det.directors" :key="i">
            <td><input v-model="d.name" maxlength="200" :aria-label="'Director ' + (i + 1) + ' name'"></td>
            <td><input type="date" v-model="d.appointed" :aria-label="d.name + ' appointed'"></td>
            <td><input type="date" v-model="d.resigned" :aria-label="d.name + ' resigned'"></td>
            <td><select v-model="d.gender" :aria-label="d.name + ' gender'"><option value="">Not answered</option><option value="male">Male</option><option value="female">Female</option></select></td>
            <td><button class="link" @click="removeDirector(i)" :aria-label="'Remove ' + d.name">✕</button></td>
          </tr></tbody>
        </table>
        <button style="margin-top:8px" @click="addDirector">+ Add director</button>
      </div>
    </div>
    <!-- TRIAL BALANCE -->
    <div v-else-if="tab === 'tb'">
      <div class="row" style="margin-bottom:12px">
        <span class="small muted">Version: {{ detail.version ? detail.version : 'none saved' }}</span>
        <span class="spacer"></span>
        <span v-if="dirty" class="chip warn">unsaved changes</span>
        <button class="primary" :disabled="saving" @click="save">{{ saving ? 'Saving…' : 'Save changes' }}</button>
        <button @click="exportCsv">Export Trial Balance</button>
                <button @click="paste.open = !paste.open">Paste TB from clipboard</button>
                        <button @click="preview = !preview">{{ preview ? 'Hide preview' : 'Format to preview' }}</button>
        <label class="btn" style="margin:0">{{ uploading ? 'Uploading…' : 'Upload CSV' }}
          <input type="file" accept=".csv" style="display:none" @change="upload" :disabled="uploading"></label>
        <button class="link" @click="downloadTemplate">CSV template</button>
      </div>
            <div v-if="paste.open" class="card">
        <h2>Paste trial balance</h2>
        <p class="small muted" style="margin-top:0">Copy cells from Excel with three columns: line code (such as P001 or B026) or a line name that is unique, current year, comparative. Credits are negative or in brackets. If any row is wrong, nothing is filled in.</p>
        <textarea v-model="paste.text" rows="6" placeholder="P001&#9;(80000)&#9;(40000)" aria-label="Pasted trial balance"></textarea>
        <div v-if="paste.errors.length" class="msg bad"><ul><li v-for="(m, k) in paste.errors" :key="k">{{ m }}</li></ul></div>
        <div v-if="paste.done" class="msg ok">{{ paste.done }}</div>
        <div class="row" style="margin-top:10px"><button class="primary" :disabled="!paste.text.trim()" @click="applyPaste">Fill in</button><button @click="paste.open = false">Close</button></div>
      </div>
      <div v-if="saveMsg" class="msg" :class="saveMsg.kind">{{ saveMsg.text }}</div>
      <div v-if="issues.length && !dirty" class="msg bad">Problems found:
        <ul><li v-for="(i, k) in issues" :key="k">{{ i.message }}</li></ul></div>
      <div v-if="preview" class="card">
        <h2>Preview by heading</h2>
        <p class="small muted" style="margin-top:0">Lines with an amount, added up by heading, using the numbers on screen (not yet saved). Debits are positive, credits negative. This is a working layout; the statutory accounts layout is on the View tab.</p>
        <p v-if="!previewRows[0].groups.length && !previewRows[1].groups.length" class="muted">No amounts entered yet.</p>
        <template v-for="t in previewRows" :key="t.name">
          <table v-if="t.groups.length" style="margin-bottom:14px">
            <thead><tr><th>{{ t.name }}</th><th class="num">Lines</th><th class="num">Current year £</th><th class="num">Comparative £</th></tr></thead>
            <tbody><tr v-for="g in t.groups" :key="g.label"><td>{{ g.label }}</td><td class="num">{{ g.n }}</td><td class="num">{{ money(g.cur) }}</td><td class="num">{{ money(g.prior) }}</td></tr></tbody>
          </table>
        </template>
      </div>
      <div class="tbwrap">
        <div class="card tbcard">
          <div class="head">
            <span class="small muted">Enter credits as negative amounts<br>Enter debits as positive amounts</span>
            <span class="colh">Current year<br>£</span>
            <span class="colh">Comparative<br>£</span>
          </div>
          <div class="scroll">
            <template v-for="top in layout" :key="top.name">
              <div class="top">{{ top.name }}</div>
              <template v-for="sec in top.sections" :key="sec.name">
                <div class="sec">{{ sec.name }}</div>
                <div v-for="e in sec.lines" :key="e.code" class="line" :class="{ bad: badCodes.has(e.code) }">
                  <span>{{ e.name }}</span>
                  <input class="num" inputmode="decimal" v-model="e.cur" @input="dirty = true" @blur="tidy(e, 'cur')" :aria-label="sec.name + ' ' + e.name + ' current year'">
                  <input class="num" inputmode="decimal" v-model="e.prior" @input="dirty = true" @blur="tidy(e, 'prior')" :aria-label="sec.name + ' ' + e.name + ' comparative'">
                </div>
              </template>
            </template>
            <template v-if="extras.length">
              <div class="top">Other lines</div>
              <div class="sec">Saved on an older chart, not in the standard layout</div>
              <div v-for="e in extras" :key="e.code" class="line" :class="{ bad: badCodes.has(e.code) }">
                <span>{{ e.code }} · {{ e.name }}</span>
                <input class="num" v-model="e.cur" @input="dirty = true" @blur="tidy(e, 'cur')">
                <input class="num" v-model="e.prior" @input="dirty = true" @blur="tidy(e, 'prior')">
              </div>
            </template>
          </div>
        </div>

        <aside class="card summary">
          <h2>Trial Balance Summary</h2>
          <table>
            <thead><tr><th></th><th class="r">Current £</th><th class="r">Comparative £</th></tr></thead>
            <tbody>
              <tr><td>Profit/(loss)</td><td class="r">{{ money(calc.profit[0]) }}</td><td class="r">{{ hasPrior ? money(calc.profit[1]) : '–' }}</td></tr>
              <tr><td>Net assets/(liabilities)</td><td class="r">{{ money(calc.assets[0]) }}</td><td class="r">{{ hasPrior ? money(calc.assets[1]) : '–' }}</td></tr>
              <tr><td>Shareholders funds</td><td class="r">{{ money(calc.funds[0]) }}</td><td class="r">{{ hasPrior ? money(calc.funds[1]) : '–' }}</td></tr>
            </tbody>
          </table>
          <p class="small" :style="{ color: !calc.bad.size && calc.diff[0] === 0 && (!hasPrior || calc.diff[1] === 0) ? 'var(--ok)' : 'var(--bad)' }" style="margin-bottom:0">
            <template v-if="calc.bad.size">Check the highlighted amounts.</template>
            <template v-else-if="calc.diff[0] !== 0">Current year does not balance: difference {{ money(calc.diff[0]) }}.</template>
            <template v-else-if="hasPrior && calc.diff[1] !== 0">Comparative does not balance: difference {{ money(calc.diff[1]) }}.</template>
            <template v-else>Balanced.</template>
          </p>
          <p class="small muted">Profit is the P&amp;L lines with the sign reversed. Shareholders funds are the equity lines with the sign reversed, plus this profit.</p>
        </aside>
      </div>
    </div>

    <!-- CONTENTS -->
    <div v-else-if="tab === 'contents'" class="card">
      <div class="row" style="margin-bottom:10px"><button class="primary" @click="saveContents">Save changes</button></div>
      <div v-if="notesMsg" class="msg" :class="notesMsg.kind">{{ notesMsg.text }}</div>
      <h2>Status of accounts</h2>
      <dl class="facts">
        <dt>Type</dt>
        <dd><select v-model="det.standard" style="max-width:300px"><option value="FRS105">Micro-entity company (FRS 105)</option><option value="FRS102_1A">Small company (FRS 102 Section 1A)</option></select>
          <span v-if="det.standard !== 'FRS105'" class="small muted" style="display:block;margin-top:4px">Only FRS 105 accounts are built. With this type the View tab will say it cannot produce accounts.</span></dd>
        <dt>Status</dt><dd>{{ stage }}</dd>
      </dl>
      <h2 style="margin-top:20px">Contents to include</h2>
      <dl class="facts">
        <dt>Profit and loss account</dt><dd><input type="checkbox" checked disabled></dd>
        <dt>Balance sheet</dt><dd><input type="checkbox" checked disabled></dd>
        <dt>Notes and directors' confirmations</dt><dd><input type="checkbox" checked disabled></dd>
                   <template v-for="c in CONTENT_ITEMS.slice(0, 6)" :key="c[0]">
          <dt>{{ c[1] }}</dt><dd><input type="checkbox" v-model="det.contents[c[0]]" :aria-label="c[1]">
<button v-if="['cover_sheet', 'directors_report', 'accountants_report'].includes(c[0])" style="margin-left:14px" @click="openEdit(c[0])">Edit{{ det.wording[c[0]] ? ' (own wording)' : '' }}</button></dd>
        </template>
      </dl>
            <div v-if="edit.key" class="card">
        <h2>Wording: {{ (CONTENT_ITEMS.find(c => c[0] === edit.key) || [0, ''])[1] }}</h2>
        <p class="small muted" style="margin-top:0">Type your own text. Leave it empty to use the standard wording once report output is built. The wording is only stored for now and is not checked by the system, so a qualified person must review it before accounts are filed.</p>
        <textarea v-model="edit.text" rows="8" maxlength="5000" aria-label="Custom wording"></textarea>
        <div v-if="edit.msg" class="msg" :class="edit.msg.kind">{{ edit.msg.text }}</div>
        <div class="row" style="margin-top:8px"><button class="primary" @click="saveWording">Save wording</button><button @click="edit.key = ''">Close</button></div>
      </div>
      <p class="small muted">Your choices are saved now. They take effect when PDF output is built; the directors' and accountants' report wording also needs sign-off by a qualified person first.</p>
      <h2 style="margin-top:20px">Signature</h2>
      <div class="grid" style="max-width:560px">
        <div><label>Name of director signing balance sheet</label>
          <select v-model="notes.signing_director"><option value="">Choose…</option><option v-for="d in directorNames" :key="d" :value="d">{{ d }}</option></select></div>
        <div><label>Date approved by the board</label><input type="date" v-model="notes.approved_on"></div>
      </div>
      <h2 style="margin-top:20px">Options</h2>
      <dl class="facts">
        <dt>Show comparatives column</dt><dd><input type="checkbox" :checked="hasPrior" disabled> <span class="small muted">shown automatically when the comparative column is filled in</span></dd>
        <dt>Mark draft accounts with watermark</dt><dd><input type="checkbox" v-model="det.contents.draft_watermark" aria-label="Mark draft accounts with watermark"></dd>
      </dl>
    </div>

    <!-- NOTES -->
    <div v-else-if="tab === 'notes'" class="card">
      <h2>Notes and directors' confirmations</h2>
      <div class="grid">
        <div><label>Average number of employees</label><input type="number" min="0" v-model="notes.average_employees"></div>
        <div v-for="q in confirmations" :key="q[0]">
          <label>{{ q[1] }}</label>
          <select v-model="notes[q[0]]"><option value="">Not answered</option><option value="yes">Yes</option><option value="no">No</option></select></div>
      </div>
      <p class="small muted">The signing director and approval date are on the Contents tab.</p>
      <div class="row" style="margin-top:10px"><button class="primary" @click="saveNotes">Save notes</button></div>
      <div v-if="notesMsg" class="msg" :class="notesMsg.kind">{{ notesMsg.text }}</div>
    </div>

    <!-- VIEW -->
    <div v-else-if="tab === 'view'" class="card">
      <div class="row">
        <h2 style="margin:0">Accounts (FRS 105)</h2><span class="spacer"></span>
        <button class="primary" :disabled="accLoading || dirty || !detail.version" @click="produceAccounts">{{ accLoading ? 'Preparing…' : 'Refresh' }}</button>
      </div>
      <p v-if="dirty" class="small muted">Save the trial balance first.</p>
      <p v-else-if="!detail.version" class="muted">No trial balance saved yet.</p>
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
      </template>
    </div>

    <!-- CHECK & FILE -->
    <div v-else>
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

      <div class="card">
        <h2>Declaration</h2>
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

      <div class="card">
        <h2>Corporation tax computation</h2>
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

      <div class="card">
        <h2>Still stopping filing</h2>
        <p v-if="accLoading" class="muted">Checking…</p>
        <p v-else-if="!acc" class="muted">Save a balanced trial balance to see what still blocks filing.</p>
        <template v-else>
          <div v-for="b in acc.blockers" :key="b" class="msg bad small">{{ b }}</div>
          <button style="margin-top:8px" @click="produceAccounts">Check again</button>
        </template>
        <div v-if="accError" class="msg bad">{{ accError }}</div>
      </div>
    </div>
  </template>
</template>

<style scoped>
.tabbar { display: flex; gap: 2px; border-bottom: 1px solid var(--line); margin-bottom: 16px; flex-wrap: wrap; }
.tabbar button { border: 0; border-bottom: 3px solid transparent; border-radius: 0; background: none; color: var(--muted); padding: 10px 14px; }
.tabbar button.on { color: var(--accent); border-bottom-color: var(--accent); font-weight: 600; }
.facts { display: grid; grid-template-columns: 260px 1fr; gap: 10px 16px; margin: 0; align-items: start; }
.facts dt { color: var(--muted); }
.facts dd { margin: 0; }
.facts input[type=checkbox] { width: auto; }
.plainlist { list-style: none; margin: 0; padding: 0; }
.tbwrap { display: grid; gap: 18px; grid-template-columns: minmax(0, 1fr) 400px; align-items: start; }
.tbcard { padding: 0; margin: 0; }
.head { display: grid; grid-template-columns: 1fr 140px 140px; gap: 12px; padding: 10px 14px; border-bottom: 1px solid var(--line); align-items: end; }
.colh { text-align: center; font-size: 12px; font-weight: 600; }
.scroll { max-height: 70vh; overflow-y: auto; padding: 0 0 12px; }
.top { font-weight: 700; font-size: 16px; padding: 14px 14px 6px; border-bottom: 2px solid var(--accent); margin-bottom: 6px; position: sticky; top: 0; background: var(--card); z-index: 1; }
.sec { font-weight: 600; padding: 10px 14px 4px; }
.line { display: grid; grid-template-columns: 1fr 140px 140px; gap: 12px; align-items: center; padding: 2px 14px; }
.line:nth-child(even) { background: color-mix(in srgb, var(--line) 25%, transparent); }
.line.bad { background: var(--bad-bg); }
.line input { padding: 5px 8px; }
.summary { position: sticky; top: 12px; margin: 0; }
.summary th { font-size: 11px; white-space: nowrap; }
.summary td { white-space: nowrap; }
.summary td:first-child { white-space: normal; }
@media (max-width: 900px) {
  .tbwrap { grid-template-columns: 1fr; }
  .facts { grid-template-columns: 1fr; }
  .head, .line { grid-template-columns: 1fr 100px 100px; }
}
</style>