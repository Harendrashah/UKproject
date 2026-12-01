<script setup>
const list = ref([])
const loadError = ref('')
const form = reactive({ username: '', password: '', role: 'staff' })
const msg = ref(null)
const me = useAuth()

async function load() {
  const r = await api('/users')
  if (!r.ok) { loadError.value = errText(r.data); return }
  list.value = r.data
}
async function create() {
  msg.value = null
  const r = await api('/users', { method: 'POST', body: { ...form } })
  if (!r.ok) { msg.value = { kind: 'bad', text: errText(r.data) }; return }
  msg.value = { kind: 'ok', text: `Created ${r.data.username}.` }
  form.username = ''; form.password = ''; form.role = 'staff'
  await load()
}
async function patch(u, body) {
  msg.value = null
  const r = await api(`/users/${u.id}`, { method: 'PATCH', body })
  if (!r.ok) { msg.value = { kind: 'bad', text: errText(r.data) }; await load(); return }
  await load()
}
function resetPassword(u) {
  const pw = window.prompt(`New password for ${u.username}:`)
  if (pw) patch(u, { password: pw }).then(() => { if (!msg.value) msg.value = { kind: 'ok', text: `Password reset for ${u.username}.` } })
}
onMounted(load)
</script>

<template>
  <h1>Users</h1>
  <p class="sub">Admin can do everything and manage users. Staff can work on filings but cannot manage users or see the audit log.</p>
  <div v-if="loadError" class="msg bad">{{ loadError }}</div>

  <div class="card">
    <h2>Add a user</h2>
    <form @submit.prevent="create">
      <div class="grid">
        <div><label>Username</label><input v-model="form.username" autocomplete="off"></div>
        <div><label>Temporary password</label><input v-model="form.password" type="password" autocomplete="new-password"></div>
        <div><label>Role</label><select v-model="form.role"><option value="staff">Staff</option><option value="admin">Admin</option></select></div>
      </div>
      <div class="row" style="margin-top:12px"><button class="primary" type="submit" :disabled="!form.username || !form.password">Create user</button></div>
    </form>
    <div v-if="msg" class="msg" :class="msg.kind">{{ msg.text }}</div>
  </div>

  <div class="card">
    <table>
      <thead><tr><th>Username</th><th>Role</th><th>Status</th><th></th></tr></thead>
      <tbody>
        <tr v-for="u in list" :key="u.id">
          <td>{{ u.username }} <span v-if="me.user && u.id === me.user.id" class="small muted">(you)</span></td>
          <td><select :value="u.role" :disabled="me.user && u.id === me.user.id" @change="patch(u, { role: $event.target.value })"><option value="staff">Staff</option><option value="admin">Admin</option></select></td>
          <td><span class="chip" :class="u.is_active ? 'ok' : 'bad'">{{ u.is_active ? 'active' : 'disabled' }}</span></td>
          <td class="r">
            <button class="link" @click="resetPassword(u)">Reset password</button>
            <button v-if="!me.user || u.id !== me.user.id" class="link" @click="patch(u, { is_active: !u.is_active })">{{ u.is_active ? 'Disable' : 'Enable' }}</button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>