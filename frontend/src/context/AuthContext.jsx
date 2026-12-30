import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, getToken, setToken, setUnauthorizedHandler } from '../api/client'

/** Les trois profils de l'application. Le client bancaire n'a pas d'accès : il reçoit seulement des notifications. */
export const ROLES = {
  admin: { key: 'admin', label: 'Administrateur', home: '/admin', demo: 'y.alaoui@fraudsense.demo' },
  analyste: { key: 'analyste', label: 'Analyste', home: '/analyste', demo: 's.elidrissi@fraudsense.demo' },
  responsable: { key: 'responsable', label: "Responsable d'agence", home: '/responsable', demo: 's.bennani@fraudsense.demo' },
}

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [ready, setReady] = useState(!getToken())
  const [refs, setRefs] = useState({ users: {}, agences: {}, regles: {}, dateReference: null, seuilModele: null })

  const loadRefs = useCallback(async () => {
    const [annuaire, agences, regles, sante] = await Promise.all([
      api('/api/utilisateurs/annuaire'), api('/api/agences'), api('/api/regles'), api('/api/sante')])
    setRefs({
      users: Object.fromEntries(annuaire.map((u) => [u.id, u])),
      agences: Object.fromEntries(agences.map((a) => [a.id, a])),
      regles: Object.fromEntries(regles.map((r) => [r.code, r])),
      dateReference: sante.dateReference,
      seuilModele: sante.seuilModele,
    })
  }, [])

  const [sessionExpiree, setSessionExpiree] = useState(false)
  const logoutLocal = useCallback(() => { setToken(null); setUser(null) }, [])
  const expirer = useCallback(() => { setSessionExpiree(true); logoutLocal() }, [logoutLocal])

  useEffect(() => {
    setUnauthorizedHandler(expirer)
    if (!getToken()) return
    api('/api/auth/moi')
      .then((u) => { setUser(u); return loadRefs() })
      .catch(logoutLocal)
      .finally(() => setReady(true))
  }, [logoutLocal, expirer, loadRefs])

  const login = async (email, motDePasse, persistant = false) => {
    const r = await api('/api/auth/connexion', { method: 'POST', body: { email, motDePasse } })
    setToken(r.jeton, persistant)
    setSessionExpiree(false)
    setUser(r.utilisateur)
    await loadRefs()
    return ROLES[r.utilisateur.role].home
  }
  // Déconnexion réelle : l'API enregistre la déconnexion et refuse ensuite ce jeton, même s'il a été copié.
  const logout = async () => {
    try { await api('/api/auth/deconnexion', { method: 'POST' }) } catch { /* déjà déconnecté */ }
    logoutLocal()
    setSessionExpiree(false)
    marquerHorsApp()
  }

  const role = user ? ROLES[user.role] : null
  const userName = (id) => refs.users[id]?.nomComplet || (id ? `#${id}` : '—')
  const agenceName = (id) => refs.agences[id]?.nom || id || '—'
  return (
    <AuthContext.Provider value={{ user, role, ready, login, logout, sessionExpiree, refs, userName, agenceName, reloadRefs: loadRefs }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)

// Vrai quand l'utilisateur a déjà ouvert son espace dans cet onglet : revenir ensuite sur la page de connexion
// (bouton « retour » du navigateur) vaut déconnexion. Au premier chargement, une session « Rester connecté »
// renvoie au contraire directement vers l'espace.
let dansApp = false
export const marquerDansApp = () => { dansApp = true }
export const marquerHorsApp = () => { dansApp = false }
export const etaitDansApp = () => dansApp
