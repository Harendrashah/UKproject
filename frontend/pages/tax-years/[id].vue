<script setup>
const route = useRoute()
const id = route.params.id
const detail = ref(null)
const rows = ref([])
const types = ref([])
const dirty = ref(false)
const loadError = ref('')
const saving = ref(false)
const saveMsg = ref(null)
const issues = ref([])
const calcLoading = ref(false)
const calcError = ref(null)
const result = ref(null)
const regionName = { england_ni: 'England / Northern Ireland', wales: 'Wales', scotland: 'Scotland' }
const bandName = b => b.replace(/_/g, ' ')
const settings = reactive({ student_loan_plan: 'none', postgraduate_loan: false, use_trading_allowance: false, payments_on_account_made: '', blind_person: false, marriage_allowance: 'none', use_property_allowance: false, cgt_all_after_30_oct: false })
const setMsg = ref(null)
async function saveSettings() {
  setMsg.value = null
  const r = await api(`/tax-years/${id}`, { method: 'PATCH', body: { ...settings, payments_on_account_made: settings.payments_on_account_made || '0' } })
  setMsg.value = r.ok ? { kind: 'ok', text: 'Settings saved.' } : { kind: 'bad', text: errText(r.data) }
  result.value = null
}
function exportCsv() {
  const q = v => '"' + String(v ?? '').replace(/"/g, '""') + '"'
  const lines = [['type', 'description', 'amount', 'tax_deducted'].join(',')]
  rows.value.filter(r => r.amount || r.tax_deducted || r.description).forEach(r => lines.push([r.type, r.description, r.amount, r.tax_deducted].map(q).join(',')))
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([lines.join('\n')], { type: 'text/csv' }))
  a.download = `income-entries-${detail.value.tax_year.label}.csv`
  a.click()
}
const classNames = { non_savings: 'Non-savings income', savings: 'Savings interest', dividends: 'Dividends' }

const payments = ref([])
const payTotal = ref('0.00')
const payForm = reactive({ paid_on: '', amount: '', note: '' })
const payMsg = ref(null)
function setPayments(d) { payments.value = d.payments; payTotal.value = d.total }
async function loadPayments() {
  const r = await api(`/tax-years/${id}/payments`)
  if (r.ok) setPayments(r.data)
}
async function addPayment() {
  payMsg.value = null
  const r = await api(`/tax-years/${id}/payments`, { method: 'POST', body: { ...payForm } })
  if (!r.ok) { payMsg.value = { kind: 'bad', text: r.data.detail || errText(r.data) }; return }
  setPayments(r.data); payForm.paid_on = ''; payForm.amount = ''; payForm.note = ''; result.value = null
  payMsg.value = { kind: 'ok', text: 'Payment added.' }
}
async function removePayment(p) {
  if (!confirm(`Remove the payment of ${p.amount} made on ${p.paid_on}?`)) return
  const r = await api(`/tax-years/${id}/payments/${p.id}`, { method: 'DELETE' })
  if (r.ok) { setPayments(r.data); result.value = null }
}
async function load() {
  loadPayments()
  const r = await api(`/tax-years/${id}`)
  if (!r.ok) { loadError.value = errText(r.data); return }
  detail.value = r.data; types.value = r.data.types
  Object.assign(settings, { student_loan_plan: r.data.tax_year.student_loan_plan, postgraduate_loan: r.data.tax_year.postgraduate_loan, use_trading_allowance: r.data.tax_year.use_trading_allowance, blind_person: r.data.tax_year.blind_person, marriage_allowance: r.data.tax_year.marriage_allowance, use_property_allowance: r.data.tax_year.use_property_allowance, cgt_all_after_30_oct: r.data.tax_year.cgt_all_after_30_oct, payments_on_account_made: r.data.tax_year.payments_on_account_made === '0.00' ? '' : r.data.tax_year.payments_on_account_made })
  rows.value = r.data.entries.map(e => ({ ...e, amount: e.amount === '0.00' ? '' : e.amount, tax_deducted: e.tax_deducted === '0.00' ? '' : e.tax_deducted }))
  if (!rows.value.length) addRow()
  issues.value = r.data.issues
  dirty.value = false
}
function addRow() { rows.value.push({ type: 'employment_pay', description: '', amount: '', tax_deducted: '' }); dirty.value = true }
function removeRow(i) { rows.value.splice(i, 1); dirty.value = true }
const taxable = t => types.value.find(x => x.value === t)?.tax_deductible

// live totals in whole pence
const totals = computed(() => {
  let income = 0, paid = 0; const bad = new Set()
  rows.value.forEach((r, i) => {
    const a = toPence(r.amount), t = toPence(r.tax_deducted)
    if (a === null || t === null) { bad.add(i); return }
    if (['gift_aid', 'pension_relief_at_source', 'student_loan_paye', 'child_benefit', 'capital_gains', 'capital_gains_res', 'capital_gains_early', 'capital_gains_badr', 'capital_gains_badr_earlier', 'capital_losses', 'capital_losses_bf'].includes(r.type)) { paid += t; return }   // not income
    income += (r.type === 'employment_expenses' || r.type === 'self_employment_expenses' || r.type === 'property_expenses') ? -a : a
    paid += t
  })
  return { income, paid, bad }
})
const badLines = computed(() => {
  const s = new Set(totals.value.bad)
  if (!dirty.value) issues.value.forEach(i => { if (i.line) s.add(i.line - 1) })
  return s
})
async function save() {
  saving.value = true; saveMsg.value = null; result.value = null; calcError.value = null
  const r = await api(`/tax-years/${id}/data`, { method: 'PUT', body: { entries: rows.value.filter(r => r.amount || r.tax_deducted || r.description) } })
  saving.value = false
  if (!r.ok) { saveMsg.value = { kind: 'bad', text: errText(r.data) }; return }
  await load(); issues.value = r.data.issues
  saveMsg.value = r.data.issues.length ? { kind: 'warn', text: `Saved, but ${r.data.issues.length} problem(s) need fixing before you can calculate.` } : { kind: 'ok', text: 'Saved.' }
}
async function calculate() {
  calcLoading.value = true; calcError.value = null; result.value = null
  const r = await api(`/tax-years/${id}/calculate`, { method: 'POST' })
  calcLoading.value = false
  if (r.ok) result.value = r.data
  else calcError.value = { text: r.data.detail || errText(r.data), issues: r.data.issues || [] }
}
onMounted(load)
</script>

<template>
  <div v-if="loadError" class="msg bad">{{ loadError }}</div>
  <template v-if="detail">
    <p class="small"><NuxtLink :to="'/individuals/' + detail.taxpayer.id">← {{ detail.taxpayer.name }}</NuxtLink></p>
    <div class="row">
      <div>
        <h1>Tax year {{ detail.tax_year.label }}</h1>
        <p class="sub">{{ detail.taxpayer.name }} · {{ regionName[detail.tax_year.region] }}</p>
      </div>
      <span class="spacer"></span>
      <span v-if="detail.tax_year.mtd_in_scope" class="chip warn">Making Tax Digital</span>
    </div>
    <div v-if="detail.tax_year.mtd_in_scope" class="msg bad">This taxpayer is in Making Tax Digital for Income Tax for this year. An SA100 cannot be filed; the final declaration route applies.</div>

    <div class="card">
      <h2>1. Income and tax already paid</h2>
      <p class="small muted" style="margin-top:0">Key in the figures from the P60, P45, P11D and bank or dividend vouchers. Amounts are in pounds and pence.</p>
      <div style="overflow-x:auto">
        <table>
          <thead><tr><th style="min-width:230px">Type</th><th>Description</th><th class="r" style="width:130px">Amount £</th><th class="r" style="width:130px">Tax deducted £</th><th style="width:36px"></th></tr></thead>
          <tbody>
            <tr v-for="(r, i) in rows" :key="i" :class="{ bad: badLines.has(i) }">
              <td><select v-model="r.type" @change="dirty = true"><option v-for="t in types" :key="t.value" :value="t.value">{{ t.label }}</option></select></td>
              <td><input v-model="r.description" @input="dirty = true" placeholder="e.g. employer name"></td>
              <td><input class="num" inputmode="decimal" v-model="r.amount" @input="dirty = true" placeholder="0.00"></td>
              <td><input class="num" inputmode="decimal" v-model="r.tax_deducted" @input="dirty = true" :disabled="!taxable(r.type)" :placeholder="taxable(r.type) ? '0.00' : '–'"></td>
              <td><button class="link" @click="removeRow(i)" title="Remove line">✕</button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="row" style="margin-top:10px"><button @click="addRow">+ Add line</button><button @click="exportCsv">Export CSV</button></div>
      <div class="totals">
        <div><span>Total income entered</span><b>{{ gbp(penceToStr(totals.income)) }}</b></div>
        <div><span>Tax already deducted</span><b>{{ gbp(penceToStr(totals.paid)) }}</b></div>
      </div>
      <div class="row" style="margin-top:14px">
        <button class="primary" :disabled="saving" @click="save">{{ saving ? 'Saving…' : 'Save' }}</button>
        <span v-if="dirty" class="chip warn">unsaved changes</span>
      </div>
      <div v-if="saveMsg" class="msg" :class="saveMsg.kind">{{ saveMsg.text }}</div>
      <div v-if="issues.length && !dirty" class="msg bad">Problems found:<ul><li v-for="(i, k) in issues" :key="k">{{ i.message }}</li></ul></div>
    </div>

    <div class="card">
      <h2>2. Self-employment, student loan and payments</h2>
      <p class="small muted" style="margin-top:0">For self-employment, add lines "turnover" and "expenses" above. Trading allowance replaces expenses (up to £1,000).</p>
      <div class="grid">
        <div><label>Student loan plan</label>
          <select v-model="settings.student_loan_plan"><option value="none">None</option><option value="plan1">Plan 1</option><option value="plan2">Plan 2</option><option value="plan4">Plan 4</option><option value="plan5">Plan 5</option></select></div>
        <div><label>Postgraduate loan?</label>
          <select v-model="settings.postgraduate_loan"><option :value="false">No</option><option :value="true">Yes</option></select></div>
        <div><label>Claim trading allowance?</label>
          <select v-model="settings.use_trading_allowance"><option :value="false">No</option><option :value="true">Yes</option></select></div>
        <div><label>Other payments already made, no date £</label>
          <input class="num" inputmode="decimal" v-model="settings.payments_on_account_made" placeholder="0.00"></div>
        <div><label>Blind Person's Allowance?</label>
          <select v-model="settings.blind_person"><option :value="false">No</option><option :value="true">Yes</option></select></div>
        <div><label>Claim property allowance?</label>
          <select v-model="settings.use_property_allowance"><option :value="false">No</option><option :value="true">Yes</option></select></div>
        <div v-if="detail.tax_year.start_year === 2024"><label>Capital gains on other assets: all sold on or after 30 Oct 2024? (if not, enter the earlier ones as "at the earlier rates")</label>
          <select v-model="settings.cgt_all_after_30_oct"><option :value="false">No / not sure</option><option :value="true">Yes</option></select></div>        
          <div><label>Marriage Allowance</label>
          <select v-model="settings.marriage_allowance"><option value="none">Not claimed</option><option value="giver">I give (transfer £1,260)</option><option value="receiver">I receive (tax reduction)</option></select></div>
        </div>
      <div class="row" style="margin-top:12px"><button @click="saveSettings">Save settings</button></div>
      <div v-if="setMsg" class="msg" :class="setMsg.kind">{{ setMsg.text }}</div>
    </div>

    <div class="card">
      <h2>Payments already made</h2>
      <p class="small muted" style="margin-top:0">Each payment of tax you already made for this year, with the date and the amount (for example a payment on account on 31 January or 31 July). Typed in by hand. Nothing is sent to HMRC. The total is taken off the tax due in the calculation.</p>
      <table v-if="payments.length">
        <thead><tr><th>Date paid</th><th class="r">Amount</th><th>Note</th><th></th></tr></thead>
        <tbody>
          <tr v-for="p in payments" :key="p.id"><td>{{ p.paid_on }}</td><td class="r">{{ gbp(p.amount) }}</td><td>{{ p.note }}</td><td><button @click="removePayment(p)">Remove</button></td></tr>
          <tr><td><b>Total</b></td><td class="r"><b>{{ gbp(payTotal) }}</b></td><td colspan="2"></td></tr>
        </tbody>
      </table>
      <p v-else class="small muted">No payments added yet.</p>
      <div class="grid">
        <div><label>Date paid</label><input type="date" v-model="payForm.paid_on"></div>
        <div><label>Amount £</label><input class="num" inputmode="decimal" v-model="payForm.amount" placeholder="0.00"></div>
        <div><label>Note (optional)</label><input v-model="payForm.note" maxlength="200" placeholder="First payment on account"></div>
      </div>
      <div class="row" style="margin-top:12px"><button class="primary" @click="addPayment">Add payment</button></div>
      <div v-if="payMsg" class="msg" :class="payMsg.kind">{{ payMsg.text }}</div>
    </div>

    <div class="card">
      <h2>3. Tax calculation</h2>
      <p class="small muted" style="margin-top:0">Income tax (with Gift Aid and pension relief), Class 4 / Class 2 National Insurance, student loan, Child Benefit charge, Capital Gains Tax (2025-26), UK property income and next year's payments on account.</p>
      <div class="row"><button class="primary" :disabled="calcLoading || dirty || detail.tax_year.mtd_in_scope" @click="calculate">{{ calcLoading ? 'Calculating…' : 'Calculate tax' }}</button>
        <span v-if="dirty" class="small muted">Save first.</span></div>
      <div v-if="calcError" class="msg bad">{{ calcError.text }}<ul v-if="calcError.issues.length"><li v-for="(i, k) in calcError.issues" :key="k">{{ i.message }}</li></ul></div>

      <div v-if="result" style="margin-top:18px">
        <p class="muted small" style="margin:0">Total income tax for {{ result.tax_year }}</p>
        <div class="big">{{ gbp(result.total_tax) }}</div>
        <div class="msg" :class="result.balance_type === 'due' ? 'warn' : 'ok'" style="margin-top:10px">
          <template v-if="result.balance_type === 'due'">Still to pay: <b>{{ gbp(result.balance) }}</b> (after {{ gbp(result.tax_paid) }} already paid)</template>
          <template v-else-if="result.balance_type === 'overpaid'">Overpaid: <b>{{ gbp(Math.abs(Number(result.balance))) }}</b> to be repaid (after {{ gbp(result.tax_paid) }} already paid)</template>
          <template v-else>Nothing more to pay. Tax already paid matches the tax due.</template>
        </div>

        <h2 style="margin-top:20px">How it was worked out</h2>
        <table><tbody>
          <tr><td>Total income</td><td class="r">{{ gbp(result.income.total) }}</td></tr>
          <tr v-if="Number(result.gross_relief)"><td class="muted">Gift Aid and pension payments (gross), used to extend the tax bands</td><td class="r">{{ gbp(result.gross_relief) }}</td></tr>
          <tr><td class="muted">Personal allowance <span class="small">(standard {{ gbp(result.personal_allowance.standard) }}<template v-if="Number(result.personal_allowance.reduction)">, reduced by {{ gbp(result.personal_allowance.reduction) }} because adjusted net income is over £100,000</template>)</span></td><td class="r">− {{ gbp(result.personal_allowance.allowed) }}</td></tr>
          <tr v-if="Number(result.allowances.blind_persons_allowance)"><td class="muted">Blind Person's Allowance (added to the allowance)</td><td class="r">{{ gbp(result.allowances.blind_persons_allowance) }}</td></tr>
          <tr v-if="Number(result.allowances.marriage_allowance_transferred_out)"><td class="muted">Marriage Allowance given to partner</td><td class="r">− {{ gbp(result.allowances.marriage_allowance_transferred_out) }}</td></tr>
          <tr v-if="Number(result.allowances.marriage_allowance_tax_reduction)"><td class="muted">Marriage Allowance tax reduction (already taken off the total tax)</td><td class="r">− {{ gbp(result.allowances.marriage_allowance_tax_reduction) }}</td></tr>
          <tr><td><b>Taxable income</b></td><td class="r"><b>{{ gbp(result.taxable.total) }}</b></td></tr>
        </tbody></table>

        <table style="margin-top:14px">
          <thead><tr><th>Income</th><th>Band</th><th class="r">Amount</th><th class="r">Rate</th><th class="r">Tax</th></tr></thead>
          <tbody>
            <tr v-for="(c, k) in result.charges" :key="k">
              <td>{{ classNames[c.class] }}</td><td>{{ bandName(c.band) }}</td><td class="r">{{ gbp(c.amount) }}</td><td class="r">{{ c.rate }}</td><td class="r">{{ gbp(c.tax) }}</td></tr>
            <tr><td colspan="4"><b>Total income tax</b></td><td class="r"><b>{{ gbp(result.total_tax) }}</b></td></tr>
            <tr><td colspan="4" class="muted">Tax already paid or deducted</td><td class="r">− {{ gbp(result.tax_paid) }}</td></tr>
            <tr><td colspan="4"><b>{{ result.balance_type === 'overpaid' ? 'Overpaid' : 'To pay' }}</b></td><td class="r"><b>{{ gbp(Math.abs(Number(result.balance))) }}</b></td></tr>
          </tbody>
        </table>
        <template v-if="result.self_employment">
          <h2 style="margin-top:20px">Self-employment</h2>
          <table><tbody>
            <tr><td>Turnover</td><td class="r">{{ gbp(result.self_employment.turnover) }}</td></tr>
            <tr><td>Expenses</td><td class="r">− {{ gbp(result.self_employment.expenses) }}</td></tr>
            <tr><td>Trading allowance ({{ result.self_employment.method }})</td><td class="r">− {{ gbp(result.self_employment.trading_allowance) }}</td></tr>
            <tr><td><b>Taxable profit</b></td><td class="r"><b>{{ gbp(result.self_employment.profit) }}</b></td></tr>
          </tbody></table>
        </template>
        <template v-if="result.property">
          <h2 style="margin-top:20px">UK property</h2>
          <table><tbody>
            <tr><td>Rental income</td><td class="r">{{ gbp(result.property.income) }}</td></tr>
            <tr><td>Expenses</td><td class="r">− {{ gbp(result.property.expenses) }}</td></tr>
            <tr><td>Property allowance ({{ result.property.method }})</td><td class="r">− {{ gbp(result.property.allowance) }}</td></tr>
            <tr><td><b>Taxable property profit</b></td><td class="r"><b>{{ gbp(result.property.profit) }}</b></td></tr>
          </tbody></table>
          <p class="small muted">Mortgage interest relief (finance cost tax reduction), rent-a-room and jointly owned property are not calculated here.</p>
        </template>
        <h2 style="margin-top:20px">Everything you owe for {{ result.tax_year }}</h2>
        <table><tbody>
          <tr><td>Income tax (after tax already paid)</td><td class="r">{{ gbp(result.balance) }}</td></tr>
          <tr><td>Class 4 National Insurance</td><td class="r">{{ gbp(result.nic.class4) }}</td></tr>
          <tr><td>Class 2 National Insurance</td><td class="r">{{ gbp(result.nic.class2) }}</td></tr>
          <tr v-for="l in result.student_loan.lines" :key="l.plan"><td>Student loan {{ l.plan }} ({{ Math.round(l.rate * 100) }}% over {{ gbp(l.threshold) }})</td><td class="r">{{ gbp(l.repayment) }}</td></tr>
          <tr v-if="Number(result.student_loan.already_deducted)"><td class="muted">Student loan already deducted by employer</td><td class="r">− {{ gbp(result.student_loan.already_deducted) }}</td></tr>
          <tr v-if="Number(result.hicbc.charge)"><td>High Income Child Benefit Charge ({{ result.hicbc.percentage }}% of {{ gbp(result.hicbc.child_benefit) }}, adjusted net income {{ gbp(result.hicbc.adjusted_net_income) }})</td><td class="r">{{ gbp(result.hicbc.charge) }}</td></tr>    
          <tr v-if="Number(result.cgt.tax)"><td>Capital Gains Tax (taxable gain {{ gbp(result.cgt.taxable_gain) }}: {{ gbp(result.cgt.at_lower) }} at {{ Math.round(result.cgt.lower_rate * 100) }}%, {{ gbp(result.cgt.at_higher) }} at {{ Math.round(result.cgt.higher_rate * 100) }}%, after exempt amount {{ gbp(result.cgt.exempt_used) }})</td><td class="r">{{ gbp(result.cgt.tax) }}</td></tr>
          <tr><td><b>Total liability</b></td><td class="r"><b>{{ gbp(result.total_liability) }}</b></td></tr>
          <tr><td class="muted">Payments on account already made</td><td class="r">− {{ gbp(result.payments_on_account_made) }}</td></tr>
          <tr><td><b>Balancing payment</b></td><td class="r"><b>{{ gbp(result.balancing_payment) }}</b></td></tr>
        </tbody></table>
        <div class="msg" :class="result.next_year_poa.due ? 'warn' : 'ok'" style="margin-top:12px">
          <template v-if="result.next_year_poa.due">Next year's payments on account: <b>{{ gbp(result.next_year_poa.each) }}</b> on {{ result.next_year_poa.dates[0] }} and {{ gbp(result.next_year_poa.each) }} on {{ result.next_year_poa.dates[1] }}.</template>
          <template v-else>No payments on account needed. {{ result.next_year_poa.reason }}</template>
        </div>
        <div v-for="n in [...result.notes, ...result.nic.notes, ...result.student_loan.notes, ...result.hicbc.notes, ...result.cgt.notes]" :key="n" class="msg warn small">{{ n }}</div>
        </div>
    </div>
  </template>
</template>