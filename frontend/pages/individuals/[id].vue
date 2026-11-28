<script setup>
const route = useRoute()
const person = ref(null)
const years = ref([])
const error = ref('')
const formError = ref('')
const form = reactive({ start_year: 2025, region: 'england_ni', mtd_in_scope: false })
const label = y => `${y}-${String(y + 1).slice(2)}`
const regionName = { england_ni: 'England / Northern Ireland', wales: 'Wales', scotland: 'Scotland' }

async function load() {
  const r = await api(`/taxpayers/${route.params.id}/tax-years`)
  if (r.ok) { person.value = r.data.taxpayer; years.value = r.data.tax_years } else error.value = errText(r.data)
}
async function create() {
  formError.value = ''
  const r = await api(`/taxpayers/${route.params.id}/tax-years`, { method: 'POST', body: { ...form } })
  if (r.ok) navigateTo('/tax-years/' + r.data.id); else formError.value = errText(r.data)
}
const chip = s => ({ needs_attention: 'bad' }[s] || '')
onMounted(load)
</script>

<template>
  <p class="small"><NuxtLink to="/individuals">← Individuals</NuxtLink></p>
  <div v-if="error" class="msg bad">{{ error }}</div>
  <template v-if="person">
    <h1>{{ person.name }}</h1>
    <p class="sub">NINO {{ person.nino }} · UTR {{ person.utr }} · born {{ person.date_of_birth }} · {{ person.marital_status.replace('_', ' ') }}</p>

    <div class="card">
      <h2>Tax years</h2>
      <p v-if="!years.length" class="muted">No tax years yet.</p>
      <table v-else>
        <thead><tr><th>Tax year</th><th>Region</th><th>Status</th></tr></thead>
        <tbody><tr v-for="y in years" :key="y.id">
          <td><NuxtLink :to="'/tax-years/' + y.id">{{ y.label }}</NuxtLink></td>
          <td>{{ regionName[y.region] }}</td>
          <td><span class="chip" :class="chip(y.status)">{{ y.status.replace('_', ' ') }}</span>
            <span v-if="y.mtd_in_scope" class="chip warn" style="margin-left:6px">Making Tax Digital</span></td></tr></tbody>
      </table>
    </div>

    <div class="card">
      <h2>Open a tax year</h2>
      <form @submit.prevent="create">
        <div class="grid">
          <div><label>Tax year (6 April to 5 April)</label>
            <select v-model.number="form.start_year"><option v-for="y in [2025, 2024, 2023, 2022, 2021]" :key="y" :value="y">{{ label(y) }}</option></select></div>
          <div><label>Lives in (for tax rates)</label>
            <select v-model="form.region"><option value="england_ni">England / Northern Ireland</option><option value="wales">Wales</option><option value="scotland">Scotland</option></select></div>
          <div><label>In Making Tax Digital this year?</label>
            <select v-model="form.mtd_in_scope"><option :value="false">No</option><option :value="true">Yes</option></select></div>
        </div>
        <div v-if="formError" class="msg bad">{{ formError }}</div>
        <div class="row" style="margin-top:12px"><button class="primary">Open tax year</button></div>
      </form>
    </div>
  </template>
</template>
