<script setup>
const list = ref([])
const loadError = ref('')
const limit = ref(100)

async function load() {
  const r = await api(`/audit?limit=${limit.value}`)
  if (!r.ok) { loadError.value = errText(r.data); return }
  loadError.value = ''
  list.value = r.data
}
const when = iso => new Date(iso).toLocaleString('en-GB')
const label = a => a.event === 'login_ok' ? 'Signed in' : a.event === 'login_failed' ? 'Failed sign-in' : `${a.method} ${a.path}`
onMounted(load)
</script>

<template>
  <h1>Audit log</h1>
  <p class="sub">Every sign-in and every request that changes data, with who and when. What was typed is never stored here.</p>
  <div v-if="loadError" class="msg bad">{{ loadError }}</div>
  <div class="card">
    <div class="row" style="margin-bottom:10px">
      <label style="margin:0">Show last</label>
      <select v-model.number="limit" style="width:100px" @change="load"><option :value="50">50</option><option :value="100">100</option><option :value="500">500</option></select>
      <button @click="load">Refresh</button>
    </div>
    <div style="overflow-x:auto">
      <table>
        <thead><tr><th>When</th><th>User</th><th>What</th><th class="r">Result</th><th>IP</th></tr></thead>
        <tbody>
          <tr v-for="(a, i) in list" :key="i" :class="{ bad: a.status >= 400 }">
            <td>{{ when(a.at) }}</td><td>{{ a.username || '–' }}</td><td>{{ label(a) }}</td><td class="r">{{ a.status }}</td><td class="small muted">{{ a.ip || '–' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>