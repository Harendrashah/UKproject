// Browser-side guard: no sign-in -> /login. The server still checks every request; this only saves a wasted click.
export default defineNuxtRouteMiddleware((to) => {
  if (import.meta.server) return
  if (to.path === '/login') return
  if (!isSignedIn()) return navigateTo('/login')
  if ((to.path.startsWith('/users') || to.path.startsWith('/audit')) && storedRole() !== 'admin') return navigateTo('/')
})