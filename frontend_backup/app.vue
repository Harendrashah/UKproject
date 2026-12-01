<template>
  <div>
    <header class="topbar">
      <div class="wrap">
        <NuxtLink to="/" class="brand">TB Filing</NuxtLink>
        <nav class="nav">
          <NuxtLink to="/" :class="{ on: !$route.path.startsWith('/individuals') && !$route.path.startsWith('/tax-years') }">Companies</NuxtLink>
          <NuxtLink to="/individuals" :class="{ on: $route.path.startsWith('/individuals') || $route.path.startsWith('/tax-years') }">Individuals</NuxtLink>
        </nav>
      </div>
    </header>
    <div class="wrap"><NuxtPage /></div>
  </div>
</template>
