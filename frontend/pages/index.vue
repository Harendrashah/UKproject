<script setup>
const auth = useAuth()
const home = ref(null)
const error = ref('')

async function load() {
  const r = await api('/home')
  if (r.ok) home.value = r.data
  else error.value = errText(r.data) + ' Is the backend running on port 8000?'
}

const SA_LABELS = { draft: 'Open', needs_attention: 'Needs attention' }
const SA_COLOURS = { draft: '#e8731a', needs_attention: '#c9183b' }
const saItems = computed(() => {
  const sa = home.value && home.value.self_assessment
  if (!sa) return []
  return Object.entries(sa.counts).map(([k, n]) => ({ key: k, label: SA_LABELS[k] || k, n, colour: SA_COLOURS[k] || '#6b7280' }))
})
const donut = computed(() => {
  const total = saItems.value.reduce((a, i) => a + i.n, 0)
  if (!total) return 'var(--line)'
  let at = 0
  const parts = saItems.value.map(i => { const from = at; at += (i.n / total) * 100; return `${i.colour} ${from}% ${at}%` })
  return `conic-gradient(${parts.join(', ')})`
})

const fmtDate = iso => iso ? iso.split('-').reverse().join('/') : ''
const fmtWhen = iso => iso ? new Date(iso).toLocaleString('en-GB', { dateStyle: 'short', timeStyle: 'short' }) : 'Never'
const stageChip = s => ({ 'Ready for review': 'ok', Draft: '' }[s] || '')
onMounted(load)
</script>

<template>
  <div class="hero">
    <h1>Good day, {{ auth.user ? auth.user.username : '' }}</h1>
    <p class="sub" style="margin:0">Welcome back to TB Filing.</p>
  </div>
  <div v-if="error" class="msg bad">{{ error }}</div>
  <p v-else-if="!home" class="muted">Loading…</p>
  <template v-else>
    <div class="cols">
      <div class="card">
        <h2>Clients</h2>
        <div class="row" style="gap:28px">
          <div><div class="big">{{ home.clients.companies }}</div><span class="muted small">Companies</span></div>
          <div><div class="big">{{ home.clients.people }}</div><span class="muted small">People</span></div>
        </div>
        <div class="row" style="margin-top:14px">
          <NuxtLink to="/clients"><button>View all clients</button></NuxtLink>
          <NuxtLink to="/clients/new"><button class="primary">Add company</button></NuxtLink>
        </div>
      </div>

      <div class="card">
        <h2>Self assessment returns <span v-if="home.self_assessment" class="muted small">{{ home.self_assessment.label }}</span></h2>
        <p v-if="!home.self_assessment" class="muted">No tax years opened yet.</p>
        <div v-else class="row" style="gap:24px">
          <div class="donut" :style="{ background: donut }"><div class="hole">{{ home.self_assessment.total }}</div></div>
          <ul class="legend">
            <li v-for="i in saItems" :key="i.key"><span class="dot" :style="{ background: i.colour }"></span>{{ i.n }} · {{ i.label }}</li>
          </ul>
        </div>
        <p class="small muted" style="margin-bottom:0">Statuses such as "Submitted to HMRC" will appear when submission is built.</p>
      </div>
    </div>

    <div class="card">
      <h2>Accounts, recently worked on</h2>
      <p v-if="!home.recent_accounts.length" class="muted">No periods yet. Add a company, then add a period.</p>
      <table v-else>
        <thead><tr><th>Client ID</th><th>Client name</th><th>Status</th><th>Year end</th><th>Last accessed</th></tr></thead>
        <tbody>
          <tr v-for="a in home.recent_accounts" :key="a.period_id">
            <td>{{ a.client_code }}</td>
            <td><NuxtLink :to="'/periods/' + a.period_id">{{ a.client }}</NuxtLink></td>
            <td><span class="chip" :class="stageChip(a.stage)">{{ a.stage }}</span></td>
            <td>{{ fmtDate(a.year_end) }}</td>
            <td>{{ fmtWhen(a.last_accessed) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </template>
</template>

<style scoped>
.hero { background: #1d2636; color: #fff; border-radius: 10px; padding: 22px 24px; margin-bottom: 18px; }
.hero h1 { color: #fff; }
.hero .sub { color: #c4cde0; }
.cols { display: grid; gap: 18px; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); }
.donut { width: 130px; height: 130px; border-radius: 50%; display: grid; place-items: center; flex: none; }
.hole { width: 80px; height: 80px; border-radius: 50%; background: var(--card); display: grid; place-items: center; font-weight: 700; font-size: 20px; }
.legend { list-style: none; margin: 0; padding: 0; }
.legend li { margin: 4px 0; font-size: 14px; }
.dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 8px; }
</style>