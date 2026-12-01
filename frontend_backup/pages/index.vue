<script setup>
const companies = ref([])
const loading = ref(true)
const error = ref('')
const saving = ref(false)
const form = reactive({ name: '', number: '', utr: '', registered_address: '', incorporation_date: '', directors: '', standard: 'FRS105', associated_companies: 0 })
const fieldErrors = ref('')

async function load() {
  loading.value = true
  const r = await api('/companies')
  if (r.ok) companies.value = r.data
  else error.value = errText(r.data) + ' Is the backend running on port 8000?'
  loading.value = false
}
async function create() {
  saving.value = true; fieldErrors.value = ''
  const r = await api('/companies', { method: 'POST', body: {
    ...form, associated_companies: Number(form.associated_companies) || 0,
    directors: form.directors.split(',').map(s => s.trim()).filter(Boolean),
  } })
  saving.value = false
  if (r.ok) { navigateTo('/companies/' + r.data.id) } else fieldErrors.value = errText(r.data)
}
onMounted(load)
</script>

<template>
  <h1>Companies</h1>
  <p class="sub">Pick a company, or add a new one.</p>

  <div v-if="error" class="msg bad">{{ error }}</div>
  <div class="card">
    <p v-if="loading" class="muted">Loading…</p>
    <p v-else-if="!companies.length" class="muted">No companies yet. Add the first one below.</p>
    <table v-else>
      <thead><tr><th>Name</th><th>Number</th><th>Standard</th><th class="hide-sm">UTR</th></tr></thead>
      <tbody>
        <tr v-for="c in companies" :key="c.id">
          <td><NuxtLink :to="'/companies/' + c.id">{{ c.name }}</NuxtLink></td>
          <td>{{ c.number }}</td>
          <td>{{ c.standard === 'FRS105' ? 'FRS 105' : 'FRS 102 1A' }}</td>
          <td class="hide-sm">{{ c.utr }}</td>
        </tr>
      </tbody>
    </table>
  </div>

  <div class="card">
    <h2>Add company</h2>
    <form @submit.prevent="create">
      <div class="grid">
        <div><label>Company name</label><input v-model="form.name" required></div>
        <div><label>Companies House number (8 characters)</label><input v-model="form.number" maxlength="8" required></div>
        <div><label>UTR (10 digits)</label><input v-model="form.utr" maxlength="10" required></div>
        <div><label>Incorporation date</label><input type="date" v-model="form.incorporation_date" required></div>
        <div><label>Accounting standard</label>
          <select v-model="form.standard"><option value="FRS105">FRS 105</option><option value="FRS102_1A">FRS 102 Section 1A</option></select></div>
        <div><label>Associated companies</label><input type="number" min="0" v-model="form.associated_companies"></div>
        <div style="grid-column: 1 / -1"><label>Registered address</label><input v-model="form.registered_address" required></div>
        <div style="grid-column: 1 / -1"><label>Directors (comma separated)</label><input v-model="form.directors"></div>
      </div>
      <div v-if="fieldErrors" class="msg bad">{{ fieldErrors }}</div>
      <div class="row" style="margin-top:12px"><button class="primary" :disabled="saving">{{ saving ? 'Saving…' : 'Add company' }}</button></div>
    </form>
  </div>
</template>
