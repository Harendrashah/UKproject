<template>
  <div>
    <header class="topbar"><div class="wrap">
      <NuxtLink to="/" class="brand">TB Filing</NuxtLink>
      <nav class="nav">
        <NuxtLink to="/" :class="{ on: $route.path === '/' }">Dashboard</NuxtLink>
        <NuxtLink to="/companies" :class="{ on: $route.path.startsWith('/companies') }">Companies</NuxtLink>
        <NuxtLink to="/individuals" :class="{ on: $route.path.startsWith('/individuals') || $route.path.startsWith('/tax-years') }">Individuals</NuxtLink>
      </nav>
    </div></header>
    <div class="wrap"><NuxtPage /></div>
  </div>
</template>
