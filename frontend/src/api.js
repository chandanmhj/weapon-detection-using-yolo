const BASE = import.meta.env.VITE_API_URL || ''

async function get(path) {
  const r = await fetch(`${BASE}${path}`)
  if (!r.ok) throw new Error(`${path} -> ${r.status}`)
  return r.json()
}

export const getHealth = () => get('/api/health')
export const getIncidents = (limit = 20) => get(`/api/incidents?limit=${limit}`)
export const getSummary = () => get('/api/incidents/summary')
export const snapshotUrl = (p) => (p ? `${BASE}${p}` : null)
// Dev: connect straight to Flask. This skips the Vite proxy, which removes a hop for every frame (lower latency)
// and the proxy's "ws proxy socket error" noise. Production: same host as the page.
export const wsUrl = () =>
  import.meta.env.VITE_WS_URL ||
  (import.meta.env.DEV
    ? `ws://${location.hostname === 'localhost' ? '127.0.0.1' : location.hostname}:8000/ws/detect`
    : `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/detect`)