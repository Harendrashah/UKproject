<script setup>
const index = ref(null)
const error = ref('')
const kind = ref('income_tax')
const sel = reactive({ year: null, isNew: false, newYear: '', values: {}, source: '', notes: '', confirmed: false, version: 0, history: [] })
const msg = ref(null)
const canEdit = computed(() => !!(index.value && index.value.can_edit))
const kindInfo = computed(() => index.value ? index.value.kinds.find(k => k.kind === kind.value) : null)
const years = computed(() => index.value ? index.value.years[kind.value] || [] : [])
const label = y => `${y}-${String(y + 1).slice(2)}`

async function loadIndex() {
  const r = await api('/rules')
  if (r.ok) index.value = r.data; else error.value = errText(r.data)
}
function resetSel() { sel.year = null; sel.isNew = false; sel.newYear = ''; sel.values = {}; sel.source = ''; sel.notes = ''; sel.confirmed = false; sel.version = 0; sel.history = []; msg.value = null }
function pickKind(k) { kind.value = k; resetSel() }
async function openYear(y) {
  msg.value = null
  const r = await api(`/rules/${kind.value}/${y}`)
  if (!r.ok) { msg.value = { kind: 'bad', text: errText(r.data) }; return }
  sel.year = y; sel.isNew = false; sel.values = JSON.parse(JSON.stringify(r.data.values)); sel.source = r.data.source
  sel.notes = r.data.notes; sel.confirmed = r.data.confirmed; sel.version = r.data.version; sel.history = r.data.history || []
}
async function startNew() {
  // a new year starts as a copy of the latest year, so only what changed needs typing
  msg.value = null
  const latest = years.value[0]
  resetSel(); sel.isNew = true
  sel.newYear = String(latest ? latest.year + 1 : new Date().getFullYear())
  if (latest) {
    const r = await api(`/rules/${kind.value}/${latest.year}`)
    if (r.ok) { sel.values = JSON.parse(JSON.stringify(r.data.values)); sel.source = r.data.source; sel.notes = '' }
  }
  sel.confirmed = false
}
function addBand() { sel.values.scottish_bands.push({ name: '', upper: '', rate: '' }) }
function removeBand(i) { sel.values.scottish_bands.splice(i, 1) }
async function save() {
  msg.value = null
  const y = sel.isNew ? Number(sel.newYear) : sel.year
  if (!Number.isInteger(y)) { msg.value = { kind: 'bad', text: 'Enter the tax year start as a whole number, such as 2026 for 2026-27.' }; return }
  const values = JSON.parse(JSON.stringify(sel.values))
  if (values.scottish_bands) values.scottish_bands = values.scottish_bands.map((b, i, a) => ({ ...b, upper: i === a.length - 1 || String(b.upper).trim() === '' ? null : b.upper }))
  const r = await api(`/rules/${kind.value}/${y}`, { method: 'PUT', body: { values, source: sel.source, notes: sel.notes, confirmed: sel.confirmed } })
  if (!r.ok) { msg.value = { kind: 'bad', text: r.data.detail || errText(r.data) }; return }
  await loadIndex(); await openYear(y)
  msg.value = { kind: 'ok', text: sel.confirmed ? 'Saved and confirmed. Calculations for this year now use these rates.' : 'Saved, but not confirmed. Calculations for this year stay blocked until it is confirmed.' }
}
onMounted(loadIndex)
</script>

<template>
  <h1>Tax rates</h1>
  <div v-if="error" class="msg bad">{{ error }}</div>
  <template v-if="index">
    <p class="small muted">Each tax year uses its own rates. A year with no confirmed rates is blocked, never calculated with another year's rates. {{ canEdit ? 'You can add a year or change one; every change keeps the earlier version.' : 'Only an Admin can change tax rates.' }}</p>
    <nav class="tabbar">
      <button v-for="k in index.kinds" :key="k.kind" :class="{ on: kind === k.kind }" @click="pickKind(k.kind)">{{ k.label }}</button>
    </nav>
    <div class="row" style="align-items:flex-start;gap:20px">
      <div class="card" style="min-width:260px">
        <h2>{{ kindInfo.label }}</h2>
        <p v-if="!years.length" class="muted">No years saved yet.</p>
        <table v-else>
          <thead><tr><th>Tax year</th><th>Status</th><th></th></tr></thead>
          <tbody><tr v-for="y in years" :key="y.year">
            <td>{{ y.label }}</td>
            <td><span class="chip" :class="y.confirmed ? 'ok' : 'warn'">{{ y.confirmed ? 'Confirmed' : 'Not confirmed' }}</span></td>
            <td><button class="link" @click="openYear(y.year)">{{ canEdit ? 'Open' : 'View' }}</button></td>
          </tr></tbody>
        </table>
        <button v-if="canEdit" style="margin-top:10px" @click="startNew">+ Add a year</button>
      </div>

      <div v-if="sel.year || sel.isNew" class="card" style="flex:1">
        <h2 v-if="sel.isNew">New year for {{ kindInfo.label }}</h2>
        <h2 v-else>{{ kindInfo.label }}, {{ label(sel.year) }} <span class="small muted">version {{ sel.version }}</span></h2>
        <div v-if="sel.isNew" style="margin-bottom:12px">
          <label>Tax year starts in (2026 means 2026-27)</label>
          <input v-model="sel.newYear" inputmode="numeric" style="max-width:120px" aria-label="Tax year start">
          <p class="small muted" style="margin:4px 0 0">The values below are copied from the latest year. Change what is different.</p>
        </div>
        <div class="grid" style="max-width:760px">
          <template v-for="f in kindInfo.fields" :key="f.key">
            <div v-if="f.type === 'money' || f.type === 'rate' || f.type === 'int'">
              <label>{{ f.label }}</label>
              <input v-model="sel.values[f.key]" inputmode="decimal" :disabled="!canEdit" :aria-label="f.label">
            </div>
            <div v-else-if="f.type === 'bool'">
              <label>{{ f.label }}</label>
              <select v-model="sel.values[f.key]" :disabled="!canEdit" :aria-label="f.label"><option :value="true">Yes</option><option :value="false">No</option></select>
            </div>
            <div v-else style="grid-column: 1 / -1">
              <label>{{ f.label }}</label>
              <table>
                <thead><tr><th>Band</th><th>Upper limit £</th><th>Rate</th><th></th></tr></thead>
                <tbody><tr v-for="(b, i) in sel.values.scottish_bands" :key="i">
                  <td><input v-model="b.name" :disabled="!canEdit" :aria-label="'Band ' + (i + 1) + ' name'"></td>
                  <td><input v-model="b.upper" :disabled="!canEdit || i === sel.values.scottish_bands.length - 1" placeholder="none" :aria-label="'Band ' + (i + 1) + ' upper limit'"></td>
                  <td><input v-model="b.rate" :disabled="!canEdit" :aria-label="'Band ' + (i + 1) + ' rate'"></td>
                  <td><button v-if="canEdit" class="link" @click="removeBand(i)" :aria-label="'Remove band ' + (i + 1)">✕</button></td>
                </tr></tbody>
              </table>
              <button v-if="canEdit" style="margin-top:6px" @click="addBand">+ Add band</button>
            </div>
          </template>
          <div style="grid-column: 1 / -1"><label>Source (web address where you checked these rates)</label>
            <input v-model="sel.source" :disabled="!canEdit" placeholder="https://www.gov.uk/..." aria-label="Source"></div>
          <div style="grid-column: 1 / -1"><label>Notes (one line each; anything to be reviewed)</label>
            <textarea v-model="sel.notes" rows="2" :disabled="!canEdit" aria-label="Notes"></textarea></div>
        </div>
        <p v-if="canEdit" style="margin:12px 0 0"><label style="display:inline"><input type="checkbox" v-model="sel.confirmed"> I checked these rates against the source and they are enacted (law already made, not proposed).</label></p>
        <div v-if="msg" class="msg" :class="msg.kind" style="margin-top:10px">{{ msg.text }}</div>
        <div class="row" style="margin-top:12px"><button v-if="canEdit" class="primary" @click="save">Save</button></div>
        <p v-if="sel.history.length" class="small muted" style="margin-bottom:0">Earlier versions kept: {{ sel.history.map(h => 'v' + h.version + ' by ' + (h.updated_by || '?')).join(', ') }}.</p>
      </div>
    </div>
  </template>
</template>