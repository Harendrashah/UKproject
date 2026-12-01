<script setup>
const auth = useAuth()
onMounted(loadAuth)
function logout() { signOut(); navigateTo('/login') }
</script>

<template>
  <div>
    <header class="topbar">
      <div class="wrap">
        <NuxtLink to="/" class="brand">TB Filing</NuxtLink>
        <nav v-if="auth.user" class="nav">
          <NuxtLink to="/" :class="{ on: !$route.path.startsWith('/individuals') && !$route.path.startsWith('/tax-years') && !$route.path.startsWith('/users') && !$route.path.startsWith('/audit') && !$route.path.startsWith('/account') }">Companies</NuxtLink>
          <NuxtLink to="/individuals" :class="{ on: $route.path.startsWith('/individuals') || $route.path.startsWith('/tax-years') }">Individuals</NuxtLink>
          <NuxtLink v-if="auth.user.role === 'admin'" to="/users" :class="{ on: $route.path.startsWith('/users') }">Users</NuxtLink>
          <NuxtLink v-if="auth.user.role === 'admin'" to="/audit" :class="{ on: $route.path.startsWith('/audit') }">Audit log</NuxtLink>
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