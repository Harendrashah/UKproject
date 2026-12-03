<script setup>
const saving = ref(false)
const fieldErrors = ref('')
const form = reactive({ name: '', number: '', utr: '', registered_address: '', incorporation_date: '', directors: '', standard: 'FRS105', associated_companies: 0, email: '', phone: '' })

async function create() {
  saving.value = true; fieldErrors.value = ''
  const r = await api('/companies', { method: 'POST', body: {
    ...form, associated_companies: Number(form.associated_companies) || 0,
    directors: form.directors.split(',').map(s => s.trim()).filter(Boolean),
  } })
  saving.value = false
  if (r.ok) navigateTo('/companies/' + r.data.id)
  else fieldErrors.value = errText(r.data)
}
</script>

<template>
  <p class="small"><NuxtLink to="/">Home</NuxtLink> › <NuxtLink to="/clients">Clients</NuxtLink> › Add company</p>
  <h1>Add company</h1>
  <p class="sub">A client ID such as ACM001 is made for you from the company name.</p>
  <div class="card">
    <form @submit.prevent="create">
      <div class="grid">
        <div><label>Company name</label><input v-model="form.name" required></div>
        <div><label>Companies House number (8 characters)</label><input v-model="form.number" maxlength="8" required></div>
        <div><label>UTR (10 digits)</label><input v-model="form.utr" maxlength="10" required></div>
        <div><label>Incorporation date</label><input type="date" v-model="form.incorporation_date" required></div>
        <div><label>Accounting standard</label>
          <select v-model="form.standard"><option value="FRS105">FRS 105</option><option value="FRS102_1A">FRS 102 Section 1A</option></select></div>
        <div><label>Associated companies</label><input type="number" min="0" v-model="form.associated_companies"></div>
        <div><label>Primary email address</label><input type="email" v-model="form.email" placeholder="optional"></div>
        <div><label>Primary phone number</label><input v-model="form.phone" maxlength="30" placeholder="optional"></div>
        <div style="grid-column: 1 / -1"><label>Registered address</label><input v-model="form.registered_address" required></div>
        <div style="grid-column: 1 / -1"><label>Directors (comma separated)</label><input v-model="form.directors"></div>
      </div>
      <div v-if="fieldErrors" class="msg bad">{{ fieldErrors }}</div>
      <div class="row" style="margin-top:12px">
        <button class="primary" :disabled="saving">{{ saving ? 'Saving…' : 'Add company' }}</button>
        <NuxtLink to="/clients"><button type="button">Cancel</button></NuxtLink>
      </div>
    </form>
  </div>
</template>