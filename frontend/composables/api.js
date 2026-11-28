// One place for every call to the backend. Never throws: returns { ok, status, data }.
export async function api(path, opts = {}) {
  try {
    const data = await $fetch('/api/v1' + path, opts)
    return { ok: true, status: 200, data }
  } catch (e) {
    return { ok: false, status: e.statusCode || 0, data: e.data || { detail: e.message || 'Network error' } }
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
