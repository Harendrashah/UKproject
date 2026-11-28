<script setup>
const people = ref([])
const loading = ref(true)
const error = ref('')
const saving = ref(false)
const formError = ref('')
const form = reactive({ name: '', date_of_birth: '', address: '', utr: '', nino: '', marital_status: 'single' })

async function load() {
  const r = await api('/taxpayers')
  if (r.ok) people.value = r.data; else error.value = errText(r.data) + ' Is the backend running on port 8000?'
  loading.value = false
}
async function create() {
  saving.value = true; formError.value = ''
  const r = await api('/taxpayers', { method: 'POST', body: { ...form } })
  saving.value = false
  if (r.ok) navigateTo('/individuals/' + r.data.id); else formError.value = errText(r.data)
}
onMounted(load)
</script>

<template>
  <h1>Individuals</h1>
  <p class="sub">Personal tax (Self Assessment SA100). Pick a taxpayer or add a new one.</p>
  <div v-if="error" class="msg bad">{{ error }}</div>

  <div class="card">
    <p v-if="loading" class="muted">Loading…</p>
    <p v-else-if="!people.length" class="muted">No taxpayers yet. Add the first one below.</p>
    <table v-else>
      <thead><tr><th>Name</th><th>NINO</th><th class="hide-sm">UTR</th></tr></thead>
      <tbody><tr v-for="p in people" :key="p.id">
        <td><NuxtLink :to="'/individuals/' + p.id">{{ p.name }}</NuxtLink></td><td>{{ p.nino }}</td><td class="hide-sm">{{ p.utr }}</td></tr></tbody>
    </table>
  </div>

  <div class="card">
    <h2>Add taxpayer</h2>
    <form @submit.prevent="create">
      <div class="grid">
        <div><label>Full name</label><input v-model="form.name" required></div>
        <div><label>Date of birth</label><input type="date" v-model="form.date_of_birth" required></div>
        <div><label>UTR (10 digits)</label><input v-model="form.utr" maxlength="10" required></div>
        <div><label>National Insurance number</label><input v-model="form.nino" placeholder="AB 12 34 56 C" required></div>
        <div><label>Marital status</label>
          <select v-model="form.marital_status"><option value="single">Single</option><option value="married">Married</option><option value="civil_partner">Civil partner</option><option value="other">Other</option></select></div>
        <div style="grid-column: 1 / -1"><label>Address</label><input v-model="form.address" required></div>
      </div>
      <div v-if="formError" class="msg bad">{{ formError }}</div>
      <div class="row" style="margin-top:12px"><button class="primary" :disabled="saving">{{ saving ? 'Saving…' : 'Add taxpayer' }}</button></div>
    </form>
  </div>
</template>
