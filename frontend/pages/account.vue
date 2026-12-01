<script setup>
const form = reactive({ old_password: '', new_password: '' })
const msg = ref(null)
const busy = ref(false)

async function change() {
  busy.value = true; msg.value = null
  const r = await api('/auth/change-password', { method: 'POST', body: { ...form } })
  busy.value = false
  if (!r.ok) { msg.value = { kind: 'bad', text: errText(r.data) }; return }
  form.old_password = ''; form.new_password = ''
  msg.value = { kind: 'ok', text: 'Password changed.' }
}
</script>

<template>
  <h1>My account</h1>
  <div class="card" style="max-width:420px">
    <h2>Change password</h2>
    <form @submit.prevent="change">
      <label>Current password</label>
      <input v-model="form.old_password" type="password" autocomplete="current-password">
      <label style="margin-top:10px">New password</label>
      <input v-model="form.new_password" type="password" autocomplete="new-password">
      <div class="row" style="margin-top:14px"><button class="primary" type="submit" :disabled="busy || !form.old_password || !form.new_password">Change password</button></div>
    </form>
    <div v-if="msg" class="msg" :class="msg.kind">{{ msg.text }}</div>
  </div>
</template>