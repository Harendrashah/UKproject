<script setup>
const route = useRoute()
const company = ref(null)
const periods = ref([])
const error = ref('')
const form = reactive({ start: '', end: '', is_first_period: true })
const formError = ref('')

async function load() {
  const r = await api(`/companies/${route.params.id}/periods`)
  if (r.ok) { company.value = r.data.company; periods.value = r.data.periods } else error.value = errText(r.data)
}
async function create() {
  formError.value = ''
  const r = await api(`/companies/${route.params.id}/periods`, { method: 'POST', body: { ...form } })
  if (r.ok) navigateTo('/periods/' + r.data.id); else formError.value = errText(r.data)
}
const chip = s => ({ draft: '', processing: 'ok', needs_attention: 'bad' }[s] || '')
onMounted(load)
</script>

<template>
  <p class="small"><NuxtLink to="/">← Companies</NuxtLink></p>
  <div v-if="error" class="msg bad">{{ error }}</div>
  <template v-if="company">
    <h1>{{ company.name }}</h1>
    <p class="sub">No. {{ company.number }} · UTR {{ company.utr }} · {{ company.standard === 'FRS105' ? 'FRS 105' : 'FRS 102 Section 1A' }} · {{ company.associated_companies }} associated {{ company.associated_companies === 1 ? 'company' : 'companies' }}</p>

    <div class="card">
      <h2>Periods</h2>
      <p v-if="!periods.length" class="muted">No periods yet.</p>
      <table v-else>
        <thead><tr><th>Period</th><th>Status</th></tr></thead>
        <tbody>
          <tr v-for="p in periods" :key="p.id">
            <td><NuxtLink :to="'/periods/' + p.id">{{ p.start }} to {{ p.end }}</NuxtLink></td>
            <td><span class="chip" :class="chip(p.status)">{{ p.status.replace('_', ' ') }}</span></td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="card">
      <h2>Add period</h2>
      <form @submit.prevent="create">
        <div class="grid">
          <div><label>Start</label><input type="date" v-model="form.start" required></div>
          <div><label>End</label><input type="date" v-model="form.end" required></div>
          <div><label>First period for this company?</label>
            <select v-model="form.is_first_period"><option :value="true">Yes</option><option :value="false">No</option></select></div>
        </div>
        <div v-if="formError" class="msg bad">{{ formError }}</div>
        <div class="row" style="margin-top:12px"><button class="primary">Add period</button></div>
      </form>
    </div>
  </template>
</template>
