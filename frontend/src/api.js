// VITE_API_URL is set for the hosted build; in development Vite proxies /api.
const BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')

async function post(path, body) {
  let res
  try {
    res = await fetch(`${BASE}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  } catch {
    throw new Error('Cannot reach the server. Check your connection and try again.')
  }
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    if (data.detail) throw new Error(data.detail)
    // DRF validation errors: { field: ["message"] } or { non_field_errors: [...] }
    const msgs = Object.entries(data).map(([k, v]) =>
      `${k === 'non_field_errors' ? '' : k.replace('_', ' ') + ': '}${[].concat(v).join(' ')}`)
    throw new Error(msgs.join(' ') || `Request failed (${res.status}).`)
  }
  return data
}

export const planTrip = (body) => post('/api/plan/', body)
export const fetchHeatmap = (body) => post('/api/heatmap/', body)
