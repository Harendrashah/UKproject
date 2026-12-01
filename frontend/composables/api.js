// Sign-in state. Tokens live in this browser's localStorage (see the REVIEW note in the project README:
// before going live, move them to httpOnly cookies set by the server).
const KEY = 'tbf_auth'
function readAuth() {
  try { return JSON.parse(localStorage.getItem(KEY)) || null } catch { return null }
}
function writeAuth(v) {
  try { v ? localStorage.setItem(KEY, JSON.stringify(v)) : localStorage.removeItem(KEY) } catch { /* private mode */ }
}
export function useAuth() { return useState('auth', () => ({ user: null })) }
export function loadAuth() {
  if (import.meta.client) useAuth().value.user = readAuth()?.user || null
}
export function isSignedIn() { return import.meta.client && !!readAuth()?.access }
export function storedRole() { return readAuth()?.user?.role || null }
export function saveLogin(data) {
  writeAuth({ access: data.access, refresh: data.refresh, user: data.user })
  useAuth().value.user = data.user
}
export function signOut() {
  writeAuth(null)
  useAuth().value.user = null
}

let refreshing = null
async function refreshAccess() {
  if (!refreshing) {
    refreshing = (async () => {
      const a = readAuth()
      if (!a?.refresh) return false
      try {
        const r = await $fetch('/api/v1/auth/refresh', { method: 'POST', body: { refresh: a.refresh } })
        writeAuth({ ...a, access: r.access, user: r.user })
        return true
      } catch { return false }
    })().finally(() => { refreshing = null })
  }
  return refreshing
}

// One place for every call to the backend. Never throws: returns { ok, status, data }.
// Adds the sign-in token; if the token has expired it refreshes once, and if that fails it signs out.
export async function api(path, opts = {}) {
  const call = () => {
    const headers = { ...(opts.headers || {}) }
    const a = import.meta.client ? readAuth() : null
    if (a?.access) headers.Authorization = 'Bearer ' + a.access
    return $fetch('/api/v1' + path, { ...opts, headers })
  }
  const fail = e => ({ ok: false, status: e.statusCode || 0, data: e.data || { detail: e.message || 'Network error' } })
  try {
    return { ok: true, status: 200, data: await call() }
  } catch (e) {
    if (e.statusCode === 401 && import.meta.client && !path.startsWith('/auth/login')) {
      if (readAuth()?.refresh && await refreshAccess()) {
        try { return { ok: true, status: 200, data: await call() } } catch (e2) { return fail(e2) }
      }
      signOut()
      navigateTo('/login')
    }
    return fail(e)
  }
}

// Money helpers. Totals are computed in whole pence (integers) so the screen never shows
// float noise such as 0.1 + 0.2 = 0.30000000000000004. The server stays the source of truth.
export function toPence(text) {
  const t = String(text ?? '').trim().replace(/,/g, '')
  if (t === '') return 0
  if (!/^\d*(\.\d{0,2})?$/.test(t) || t === '.') return null   // invalid
  const [whole, frac = ''] = t.split('.')
  return parseInt(whole || '0', 10) * 100 + parseInt((frac + '00').slice(0, 2), 10)
}
export function penceToStr(p) {
  const sign = p < 0 ? '-' : ''
  const a = Math.abs(p)
  return `${sign}${Math.floor(a / 100)}.${String(a % 100).padStart(2, '0')}`
}
export function gbp(v) {
  if (v === null || v === undefined || v === '') return '–'
  const n = Number(v)
  return (n < 0 ? '-£' : '£') + Math.abs(n).toLocaleString('en-GB', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}
export function errText(data) {
  if (!data) return 'Something went wrong.'
  if (data.detail) return data.detail
  return Object.entries(data).map(([k, v]) => `${k}: ${[].concat(v).join(' ')}`).join('  ')
}