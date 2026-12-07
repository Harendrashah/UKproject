<script setup>
const auth = useAuth()
const route = useRoute()
onMounted(loadAuth)
function logout() { signOut(); navigateTo('/login') }
const inClients = computed(() => ['/clients', '/companies', '/individuals', '/tax-years', '/periods'].some(p => route.path.startsWith(p)))
</script>

<template>
  <div>
    <header class="topbar">
      <div class="wrap">
        <NuxtLink to="/" class="brand">TB Filing</NuxtLink>
        <nav v-if="auth.user" class="nav">
          <NuxtLink to="/" :class="{ on: route.path === '/' }">Home</NuxtLink>
          <NuxtLink to="/clients" :class="{ on: inClients }">Clients</NuxtLink>
          <NuxtLink to="/rates" :class="{ on: route.path.startsWith('/rates') }">Tax rates</NuxtLink>
          <NuxtLink to="/accountants" :class="{ on: route.path.startsWith('/accountants') }">Accountants</NuxtLink>
          <NuxtLink v-if="auth.user.role === 'admin'" to="/users" :class="{ on: route.path.startsWith('/users') }">Users</NuxtLink>
          <NuxtLink v-if="auth.user.role === 'admin'" to="/audit" :class="{ on: route.path.startsWith('/audit') }">Audit log</NuxtLink>
        </nav>
        <span class="spacer"></span>
        <template v-if="auth.user">
          <NuxtLink to="/account" class="small">{{ auth.user.username }} · {{ auth.user.role }}</NuxtLink>
          <button class="link" @click="logout">Sign out</button>
        </template>
      </div>
    </header>
    <div class="wrap"><NuxtPage /></div>
  </div>
</template>

<style>
.wrap { max-width: 1240px; }
</style>