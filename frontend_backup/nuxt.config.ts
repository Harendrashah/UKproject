// The browser talks to Nuxt only; Nuxt forwards /api/* to the Django backend (no CORS setup needed).
export default defineNuxtConfig({
  compatibilityDate: '2025-07-01',
  devtools: { enabled: false },
  css: ['~/assets/main.css'],
  routeRules: {
    '/api/**': { proxy: 'http://127.0.0.1:8000/api/**' },
  },
  app: { head: { title: 'TB Filing', meta: [{ name: 'viewport', content: 'width=device-width, initial-scale=1' }] } },
})
