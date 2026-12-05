<script setup>
const route = useRoute()
const auth = useAuth()
const c = ref(null)
const error = ref('')
const tab = ref('dashboard')
const TABS = [['dashboard', 'Dashboard'], ['information', 'Information'], ['relationships', 'Relationships'], ['contacts', 'Contacts'], ['documents', 'Documents']]
const form = reactive({ start: '', end: '', is_first_period: true })
const formError = ref('')
const showAdd = ref(false)
const contact = reactive({ email: '', phone: '', client_status: 'client' })
const contactMsg = ref(null)

async function load() {
  const r = await api(`/companies/${route.params.id}`)
  if (r.ok) {
    c.value = r.data
    contact.email = r.data.email; contact.phone = r.data.phone; contact.client_status = r.data.status
  } else error.value = errText(r.data)
}
async function addPeriod() {
  formError.value = ''
  const r = await api(`/companies/${route.params.id}/periods`, { method: 'POST', body: { ...form } })
  if (r.ok) navigateTo('/periods/' + r.data.id); else formError.value = errText(r.data)
}
async function saveContact() {
  contactMsg.value = null
  const r = await api(`/companies/${route.params.id}`, { method: 'PATCH', body: { ...contact } })
  if (r.ok) { c.value = r.data; contactMsg.value = { kind: 'ok', text: 'Saved.' } }
  else contactMsg.value = { kind: 'bad', text: errText(r.data) }
}
const privacyMsg = ref(null)
async function setPrivacy(v) {
  privacyMsg.value = null
  const r = await api(`/companies/${route.params.id}`, { method: 'PATCH', body: { privacy: v } })
  if (r.ok) { c.value = r.data; privacyMsg.value = { kind: 'ok', text: v === 'private' ? 'This client is now private.' : 'This client is now public.' } }
  else privacyMsg.value = { kind: 'bad', text: errText(r.data) }
}
const fmtDate = iso => iso ? iso.split('-').reverse().join('/') : ''
const statusLabel = s => ({ client: 'Client', prospect: 'Prospect', former: 'Former' }[s] || s)
const taxChip = s => ({ Computed: 'ok', 'Out of date': 'warn' }[s] || '')
const accChip = s => ({ 'Ready for review': 'ok' }[s] || '')
onMounted(load)
</script>

<template>
  <div v-if="error" class="msg bad">{{ error }}</div>
  <template v-if="c">
    <p class="small crumbs"><NuxtLink to="/">Home</NuxtLink> › <NuxtLink to="/clients">Clients</NuxtLink> › {{ c.name }}</p>
    <div class="row" style="margin-bottom:4px">
      <h1 style="margin:0">{{ c.name }}</h1>
      <span class="chip" :class="c.status === 'client' ? 'ok' : c.status === 'former' ? 'bad' : 'warn'">{{ statusLabel(c.status) }}</span>
    </div>
    <p class="sub">{{ c.code }} · No. {{ c.number }} · UTR {{ c.utr }} · {{ c.standard === 'FRS105' ? 'FRS 105' : 'FRS 102 Section 1A' }}</p>

    <nav class="tabbar">
      <button v-for="t in TABS" :key="t[0]" :class="{ on: tab === t[0] }" @click="tab = t[0]">{{ t[1] }}</button>
    </nav>

    <!-- DASHBOARD -->
    <div v-if="tab === 'dashboard'" class="cols">
            <div class="card">
        <h2>Client privacy</h2>
        <div class="row"><span class="chip" :class="c.privacy === 'private' ? 'warn' : 'ok'">{{ c.privacy === 'private' ? 'Private' : 'Public' }}</span>
          <span>{{ c.privacy === 'private' ? 'Only Admins can see this client.' : 'Every signed-in user can see this client.' }}</span>
          <span class="spacer"></span>
          <button v-if="auth.user && auth.user.role === 'admin'" @click="setPrivacy(c.privacy === 'private' ? 'public' : 'private')">{{ c.privacy === 'private' ? 'Make public' : 'Make private' }}</button></div>
        <div v-if="privacyMsg" class="msg" :class="privacyMsg.kind" style="margin-top:8px">{{ privacyMsg.text }}</div>
        <p class="small muted" style="margin-bottom:0">A private client is hidden from Staff everywhere: lists, search, the home page and every screen for that client. Only an Admin can change this. Choosing named users instead of all Admins is not built.</p>
      </div>

      <div class="card">
        <h2>Corporation tax returns</h2>
        <p v-if="!c.periods.length" class="muted">No periods yet.</p>
        <table v-else>
          <thead><tr><th>Year end</th><th>Status</th><th class="r">Tax £</th></tr></thead>
          <tbody>
            <tr v-for="p in c.periods" :key="p.id">
              <td><NuxtLink :to="'/periods/' + p.id">{{ fmtDate(p.end) }}</NuxtLink></td>
              <td><span class="chip" :class="taxChip(p.tax_stage)">{{ p.tax_stage }}</span></td>
              <td class="r">{{ p.tax_total || '–' }}</td>
            </tr>
          </tbody>
        </table>
        <p class="small muted" style="margin-bottom:0">"Accepted by HMRC" will show here when HMRC submission is built.</p>
      </div>

      <div class="card">
        <div class="row"><h2 style="margin:0">Accounts</h2><span class="spacer"></span>
          <button class="link" @click="showAdd = !showAdd">{{ showAdd ? 'Close' : 'Add new period' }}</button></div>
        <form v-if="showAdd" style="margin:12px 0" @submit.prevent="addPeriod">
          <div class="grid">
            <div><label>Start</label><input type="date" v-model="form.start" required></div>
            <div><label>End</label><input type="date" v-model="form.end" required></div>
            <div><label>First period for this company?</label>
              <select v-model="form.is_first_period"><option :value="true">Yes</option><option :value="false">No</option></select></div>
          </div>
          <div v-if="formError" class="msg bad">{{ formError }}</div>
          <div class="row" style="margin-top:10px"><button class="primary">Add period</button></div>
        </form>
        <p v-if="!c.periods.length" class="muted">No periods yet.</p>
        <table v-else>
          <thead><tr><th>Period</th><th>Status</th></tr></thead>
          <tbody>
            <tr v-for="p in c.periods" :key="p.id">
              <td><NuxtLink :to="'/periods/' + p.id">{{ fmtDate(p.start) }} to {{ fmtDate(p.end) }}</NuxtLink></td>
              <td><span class="chip" :class="accChip(p.accounts_stage)">{{ p.accounts_stage }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- INFORMATION -->
    <div v-else-if="tab === 'information'" class="card">
      <h2>Company information</h2>
      <dl class="facts">
        <dt>Name</dt><dd>{{ c.name }}</dd>
        <dt>Client ID</dt><dd>{{ c.code }}</dd>
        <dt>Companies House number</dt><dd>{{ c.number }}</dd>
        <dt>UTR</dt><dd>{{ c.utr }}</dd>
        <dt>Incorporated</dt><dd>{{ fmtDate(c.incorporation_date) }}</dd>
        <dt>Registered address</dt><dd>{{ c.address }}</dd>
        <dt>Accounting standard</dt><dd>{{ c.standard === 'FRS105' ? 'FRS 105' : 'FRS 102 Section 1A' }}</dd>
        <dt>Associated companies</dt><dd>{{ c.associated_companies }}</dd>
      </dl>
    </div>

    <!-- RELATIONSHIPS -->
    <div v-else-if="tab === 'relationships'" class="card">
      <h2>Directors</h2>
      <p v-if="!c.directors.length" class="muted">No directors recorded.</p>
      <ul v-else><li v-for="d in c.directors" :key="d">{{ d }}</li></ul>
      <p class="small muted" style="margin-bottom:0">Links between clients, such as shareholders or connected companies, are not built yet.</p>
    </div>

    <!-- CONTACTS -->
    <div v-else-if="tab === 'contacts'" class="card">
      <h2>Contact details</h2>
      <form @submit.prevent="saveContact">
        <div class="grid">
          <div><label>Primary email address</label><input type="email" v-model="contact.email"></div>
          <div><label>Primary phone number</label><input v-model="contact.phone" maxlength="30"></div>
          <div><label>Client status</label>
            <select v-model="contact.client_status"><option value="client">Client</option><option value="prospect">Prospect</option><option value="former">Former</option></select></div>
        </div>
        <div v-if="contactMsg" class="msg" :class="contactMsg.kind">{{ contactMsg.text }}</div>
        <div class="row" style="margin-top:12px"><button class="primary">Save</button></div>
      </form>
    </div>

    <!-- DOCUMENTS -->
    <div v-else class="card">
      <h2>Documents</h2>
      <p class="muted" style="margin:0">Document storage is not built yet.</p>
    </div>
  </template>
</template>

<style scoped>
.crumbs { margin: 0 0 8px; }
.cols { display: grid; gap: 18px; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); align-items: start; }
.tabbar { display: flex; gap: 2px; border-bottom: 1px solid var(--line); margin-bottom: 18px; flex-wrap: wrap; }
.tabbar button { border: 0; border-bottom: 3px solid transparent; border-radius: 0; background: none; color: var(--muted); padding: 10px 14px; }
.tabbar button.on { color: var(--accent); border-bottom-color: var(--accent); font-weight: 600; }
.facts { display: grid; grid-template-columns: 220px 1fr; gap: 8px 16px; margin: 0; }
.facts dt { color: var(--muted); }
.facts dd { margin: 0; }
@media (max-width: 640px) { .facts { grid-template-columns: 1fr; } }
</style>