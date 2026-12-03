<script setup>
const rows = ref([])
const count = ref(0)
const pages = ref(1)
const page = ref(1)
const size = ref(15)
const q = ref('')
const status = ref('active')
const loading = ref(true)
const error = ref('')
let timer = null

async function load() {
  loading.value = true; error.value = ''
  const qs = new URLSearchParams({ page: String(page.value), page_size: String(size.value), status: status.value })
  if (q.value.trim()) qs.set('q', q.value.trim())
  const r = await api('/clients?' + qs.toString())
  if (r.ok) { rows.value = r.data.results; count.value = r.data.count; pages.value = r.data.pages }
  else error.value = errText(r.data) + ' Is the backend running on port 8000?'
  loading.value = false
}
function search() { clearTimeout(timer); timer = setTimeout(() => { page.value = 1; load() }, 250) }
function change() { page.value = 1; load() }
function go(p) { page.value = Math.min(Math.max(1, p), pages.value); load() }

const first = computed(() => (count.value === 0 ? 0 : (page.value - 1) * size.value + 1))
const last = computed(() => Math.min(page.value * size.value, count.value))
const title = computed(() => ({ active: 'Active clients', all: 'All clients', client: 'Clients', prospect: 'Prospects', former: 'Former clients' }[status.value]))
const link = r => (r.kind === 'company' ? '/companies/' : '/individuals/') + r.id
const fmtDate = iso => iso ? iso.split('-').reverse().join('/') : ''
const statusLabel = s => ({ client: 'Client', prospect: 'Prospect', former: 'Former' }[s] || s)
onMounted(load)
</script>

<template>
  <p class="small crumbs"><NuxtLink to="/">Home</NuxtLink> › Clients</p>
  <div class="row" style="margin-bottom:14px">
    <h1 style="margin:0">{{ title }}</h1>
    <span class="chip">{{ count }}</span>
    <span class="spacer"></span>
    <NuxtLink to="/individuals"><button>Add person</button></NuxtLink>
    <NuxtLink to="/clients/new"><button class="primary">Add company</button></NuxtLink>
  </div>
  <div v-if="error" class="msg bad">{{ error }}</div>

  <div class="card" style="padding:0">
    <div class="row bar">
      <input v-model="q" class="find" placeholder="Search by name, client ID or email" @input="search">
      <select v-model="status" style="width:auto" @change="change">
        <option value="active">Active</option>
        <option value="all">All</option>
        <option value="client">Client</option>
        <option value="prospect">Prospect</option>
        <option value="former">Former</option>
      </select>
    </div>
    <div class="scroll">
      <table>
        <thead>
          <tr>
            <th>Client ID</th><th>Privacy</th><th>Name ↑</th><th>Client status</th><th>Client type</th>
            <th>Business type</th><th>Primary email address</th><th>Primary phone number</th><th>Created</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="loading"><td colspan="9" class="muted">Loading…</td></tr>
          <tr v-else-if="!rows.length"><td colspan="9" class="muted">No clients match. Add a company or a person.</td></tr>
          <template v-else>
            <tr v-for="r in rows" :key="r.kind + r.id">
              <td>{{ r.code }}</td>
              <td><span class="chip ok">{{ r.privacy === 'private' ? 'Private' : 'Public' }}</span></td>
              <td><NuxtLink :to="link(r)">{{ r.name }}</NuxtLink></td>
              <td><span class="chip" :class="r.status === 'client' ? 'ok' : r.status === 'former' ? 'bad' : 'warn'">{{ statusLabel(r.status) }}</span></td>
              <td>{{ r.client_type }}</td>
              <td>{{ r.business_type || '–' }}</td>
              <td>{{ r.email || '–' }}</td>
              <td>{{ r.phone || '–' }}</td>
              <td>{{ fmtDate(r.created) }}</td>
            </tr>
          </template>
        </tbody>
      </table>
    </div>
    <div class="row foot">
      <span class="spacer"></span>
      <span class="small muted">Show</span>
      <select v-model.number="size" style="width:auto" @change="change">
        <option :value="15">15</option><option :value="25">25</option><option :value="50">50</option><option :value="100">100</option>
      </select>
      <span class="small muted">{{ first }} – {{ last }} of {{ count }}</span>
      <button :disabled="page <= 1" @click="go(1)">«</button>
      <button :disabled="page <= 1" @click="go(page - 1)">‹</button>
      <button :disabled="page >= pages" @click="go(page + 1)">›</button>
      <button :disabled="page >= pages" @click="go(pages)">»</button>
    </div>
  </div>
</template>

<style scoped>
.crumbs { margin: 0 0 8px; }
.bar { padding: 12px 14px; border-bottom: 1px solid var(--line); }
.find { max-width: 360px; }
.scroll { overflow-x: auto; }
.scroll th, .scroll td { white-space: nowrap; padding: 10px 12px; }
.foot { padding: 10px 14px; }
</style>