/**
 * Client HTTP de l'API FraudDetection.
 * En développement, Vite redirige /api vers http://localhost:8000 (voir vite.config.js).
 * Pour une autre adresse : créer un fichier .env avec VITE_API_URL=http://mon-serveur:8000
 */
const BASE = import.meta.env.VITE_API_URL || ''
const KEY = 'fs-jeton'

// « Rester connecté » : le jeton est gardé dans localStorage (survit à la fermeture du navigateur),
// sinon dans sessionStorage (effacé à la fermeture de l'onglet). Le jeton expire de toute façon après 8 h.
export const getToken = () => { try { return localStorage.getItem(KEY) || sessionStorage.getItem(KEY) } catch { return null } }
export const setToken = (t, persistant = false) => {
  try {
    localStorage.removeItem(KEY); sessionStorage.removeItem(KEY)
    if (t) (persistant ? localStorage : sessionStorage).setItem(KEY, t)
  } catch { /* stockage indisponible */ }
}

let onUnauthorized = () => {}
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn }

export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status }
}

function qs(params) {
  if (!params) return ''
  const p = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') p.append(k, v) })
  const s = p.toString()
  return s ? `?${s}` : ''
}

export async function api(path, { method = 'GET', params, body, form } = {}) {
  const headers = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  if (body) headers['Content-Type'] = 'application/json'
  let res
  try {
    res = await fetch(`${BASE}${path}${qs(params)}`, { method, headers, body: form || (body ? JSON.stringify(body) : undefined) })
  } catch {
    throw new ApiError(0, "L'API est injoignable. Vérifiez qu'elle est lancée (uvicorn fraudsense.api.main:app --port 8000).")
  }
  if (res.status === 401 && path !== '/api/auth/connexion') onUnauthorized()
  const data = res.headers.get('content-type')?.includes('json') ? await res.json() : null
  if (!res.ok) {
    const detail = data?.detail
    throw new ApiError(res.status, typeof detail === 'string' ? detail : Array.isArray(detail) ? detail.map((d) => d.msg).join(' ; ') : `Erreur ${res.status}`)
  }
  return data
}
