<script setup>
const auth = useAuth()
const list = ref([])
const error = ref('')
const msg = ref(null)
const isAdmin = computed(() => auth.user && auth.user.role === 'admin')
const form = reactive({ id: null, name: '', address: '' })

async function load() {
  const r = await api('/accountants')
  if (r.ok) list.value = r.data; else error.value = errText(r.data)
}
function edit(a) { form.id = a.id; form.name = a.name; form.address = a.address; msg.value = null }
function clear() { form.id = null; form.name = ''; form.address = '' }
async function save() {
  msg.value = null
  const path = form.id ? `/accountants/${form.id}` : '/accountants'
  const r = await api(path, { method: form.id ? 'PUT' : 'POST', body: { name: form.name, address: form.address } })
  if (!r.ok) { msg.value = { kind: 'bad', text: r.data.detail || errText(r.data) }; return }
  msg.value = { kind: 'ok', text: 'Saved.' }
  clear(); await load()
}
async function remove(a) {
  if (!confirm(`Remove ${a.name} from the list? Accounts that already use this accountant keep their name and address.`)) return
  const r = await api(`/accountants/${a.id}`, { method: 'DELETE' })
  if (!r.ok) { msg.value = { kind: 'bad', text: r.data.detail || errText(r.data) }; return }
  if (form.id === a.id) clear()
  await load()
}
onMounted(load)
</script>

<template>
  <h1>Accountants</h1>
  <p class="muted">The accountants of your practice. Pick one on the Details tab of a set of accounts and the name and address are filled in.</p>
  <div v-if="error" class="msg bad">{{ error }}</div>
  <table v-if="list.length">
    <thead><tr><th>Name</th><th>Address</th><th v-if="isAdmin"></th></tr></thead>
    <tbody>
      <tr v-for="a in list" :key="a.id">
        <td>{{ a.name }}</td><td style="white-space:pre-line">{{ a.address }}</td>
        <td v-if="isAdmin"><button @click="edit(a)">Edit</button> <button @click="remove(a)">Remove</button></td>
      </tr>
    </tbody>
  </table>
  <p v-else class="muted">No accountants in the list yet.</p>
  <div v-if="isAdmin" style="max-width:520px;margin-top:20px">
    <h2>{{ form.id ? 'Change accountant' : 'Add accountant' }}</h2>
    <label>Name</label><input v-model="form.name" maxlength="200">
    <label>Address</label><textarea v-model="form.address" rows="3" maxlength="500"></textarea>
    <p><button class="primary" @click="save">{{ form.id ? 'Save changes' : 'Add' }}</button> <button v-if="form.id" @click="clear">Cancel</button></p>
    <div v-if="msg" class="msg" :class="msg.kind">{{ msg.text }}</div>
  </div>
  <p v-else class="small muted">Only an Admin can change this list.</p>
</template>
