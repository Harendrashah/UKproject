<script setup>
const dashboard = ref(null)
const loading = ref(true)
const error = ref('')
const stats = computed(() => dashboard.value?.statistics || {})
const recentPeriods = computed(() => dashboard.value?.recent_periods || [])

function statusLabel(status) {
  return ({ draft: 'Draft', processing: 'Processing', needs_attention: 'Needs attention' })[status] || (status || 'Unknown').replaceAll('_', ' ')
}
function statusClass(status) {
  return status === 'needs_attention' ? 'bad' : status === 'processing' ? 'warn' : ''
}
function dateLabel(value) {
  return value ? new Date(value + 'T00:00:00').toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : '—'
}
function standardLabel(value) {
  return value === 'FRS105' ? 'FRS 105' : 'FRS 102 Section 1A'
}
async function loadDashboard() {
  loading.value = true
  error.value = ''
  const response = await api('/dashboard')
  if (response.ok) dashboard.value = response.data
  else error.value = errText(response.data) + ' Check that Django is running on port 8000.'
  loading.value = false
}
onMounted(loadDashboard)
</script>

<template>
  <div class="row dashboard-heading">
    <div><h1>Dashboard</h1><p class="sub">Overview of your company tax filing work.</p></div>
    <span class="spacer"></span>
    <button @click="loadDashboard" :disabled="loading">{{ loading ? 'Refreshing…' : 'Refresh' }}</button>
  </div>
  <div v-if="error" class="msg bad">{{ error }}</div>
  <div v-if="loading && !dashboard" class="card muted">Loading dashboard…</div>
  <template v-else-if="dashboard">
    <section class="dashboard-stats">
      <NuxtLink to="/companies" class="stat-card"><span class="stat-label">Total companies</span><strong>{{ stats.total_companies ?? 0 }}</strong><span class="stat-hint">View company records →</span></NuxtLink>
      <div class="stat-card"><span class="stat-label">Reporting periods</span><strong>{{ stats.total_periods ?? 0 }}</strong><span class="stat-hint">All company accounting periods</span></div>
      <div class="stat-card"><span class="stat-label">Trial balances saved</span><strong>{{ stats.periods_with_trial_balance ?? 0 }}</strong><span class="stat-hint">Periods with at least one saved version</span></div>
      <div class="stat-card"><span class="stat-label">Needs attention</span><strong>{{ stats.needs_attention ?? 0 }}</strong><span class="stat-hint">Periods requiring review</span></div>
    </section>
    <section class="dashboard-lower">
      <div class="card">
        <div class="row"><h2>Filing status</h2><span class="spacer"></span><NuxtLink to="/companies">Companies →</NuxtLink></div>
        <div class="status-row"><span><i class="status-dot draft"></i>Draft</span><b>{{ stats.draft_periods ?? 0 }}</b></div>
        <div class="status-row"><span><i class="status-dot processing"></i>Processing</span><b>{{ stats.processing_periods ?? 0 }}</b></div>
        <div class="status-row"><span><i class="status-dot attention"></i>Needs attention</span><b>{{ stats.needs_attention ?? 0 }}</b></div>
      </div>
      <div class="card">
        <h2>Quick access</h2>
        <NuxtLink class="shortcut-link" to="/companies"><span><b>Companies</b><small>Manage company details and accounting periods</small></span><span>→</span></NuxtLink>
        <NuxtLink class="shortcut-link" to="/individuals"><span><b>Individuals</b><small>Manage Self Assessment taxpayers and tax years</small></span><span>→</span></NuxtLink>
      </div>
    </section>
    <section class="card recent-card">
      <div class="row"><div><h2>Recent reporting periods</h2><p class="small muted" style="margin:-6px 0 10px">Latest 10 accounting periods across all companies.</p></div><span class="spacer"></span><NuxtLink to="/companies">View companies →</NuxtLink></div>
      <p v-if="!recentPeriods.length" class="muted">No reporting periods have been created yet. Open a company to add its first accounting period.</p>
      <div v-else class="table-scroll">
        <table><thead><tr><th>Company</th><th>Accounting period</th><th class="hide-sm">Standard</th><th>Status</th><th class="hide-sm">Trial balance</th><th></th></tr></thead>
          <tbody><tr v-for="period in recentPeriods" :key="period.period_id">
            <td><NuxtLink :to="'/companies/' + period.company_id">{{ period.company_name }}</NuxtLink><div class="small muted">{{ period.company_number }}</div></td>
            <td>{{ dateLabel(period.start_date) }} – {{ dateLabel(period.end_date) }}</td>
            <td class="hide-sm">{{ standardLabel(period.accounting_standard) }}</td>
            <td><span class="chip" :class="statusClass(period.status)">{{ statusLabel(period.status) }}</span></td>
            <td class="hide-sm"><span v-if="period.trial_balance_saved" class="chip ok">Version {{ period.trial_balance_version }}</span><span v-else class="muted small">Not saved</span></td>
            <td><NuxtLink :to="'/periods/' + period.period_id">Open →</NuxtLink></td>
          </tr></tbody>
        </table>
      </div>
    </section>
  </template>
</template>
