<script setup>
const form = reactive({ username: '', password: '' })
const busy = ref(false)
const error = ref('')

async function submit() {
  busy.value = true; error.value = ''
  const r = await api('/auth/login', { method: 'POST', body: { ...form } })
  busy.value = false
  if (!r.ok) { error.value = r.data.detail || 'Could not sign in.'; form.password = ''; return }
  saveLogin(r.data)
  navigateTo('/')
}
</script>

<template>
  <div class="card" style="max-width:380px; margin:48px auto">
    <h1>Sign in</h1>
    <p class="sub">Use the account your Admin created for you.</p>
    <form @submit.prevent="submit">
      <label>Username</label>
      <input v-model="form.username" autocomplete="username" autofocus>
      <label style="margin-top:10px">Password</label>
      <input v-model="form.password" type="password" autocomplete="current-password">
      <div class="row" style="margin-top:14px">
        <button class="primary" type="submit" :disabled="busy || !form.username || !form.password">{{ busy ? 'Signing in…' : 'Sign in' }}</button>
      </div>
    </form>
    <div v-if="error" class="msg bad">{{ error }}</div>
  </div>
</template>