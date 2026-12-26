import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Search, ArrowLeftRight, BellRing, Wallet, User, Loader2 } from 'lucide-react'
import { api } from '../api/client'
import { useDebounced } from '../api/hooks'
import { NiveauBadge } from './ui'
import { TYPES, STATUTS, fmtMoney } from '../utils/format'

/** Recherche globale : chaque profil ne trouve que ce qu'il a le droit de voir (l'API filtre aussi). */
async function rechercher(role, q) {
  if (role === 'analyste') {
    const [alertes, ops] = await Promise.all([
      api('/api/alertes', { params: { q, taille: 5 } }),
      api('/api/transactions', { params: { q, taille: 5 } }),
    ])
    const numero = /^(MA)?\d{1,8}$/i.test(q) ? `MA${q.toUpperCase().replace('MA', '').padStart(8, '0')}` : null
    const comptes = numero ? [{ icon: Wallet, key: numero, label: numero, sub: 'Graphe et analyse temporelle du compte', to: `/analyste/graphe?compte=${numero}` }] : []
    return [
      ['Comptes', comptes],
      ['Alertes', alertes.items.map((a) => ({ icon: BellRing, key: a.id, label: a.id, sub: `${a.compte} · ${STATUTS[a.statut]} · ${fmtMoney(a.montantTotal)}`, niveau: a.niveau, to: `/analyste/alertes/${a.id}` }))],
      ['Opérations', ops.items.map((t) => ({ icon: ArrowLeftRight, key: t.id, label: t.id, sub: `${TYPES[t.type] || t.type} · ${t.compte} · ${fmtMoney(t.montant)}`, niveau: t.niveau, to: `/analyste/transactions/${t.id}` }))],
    ].filter(([, items]) => items.length)
  }
  if (role === 'responsable') {
    const alertes = await api('/api/alertes', { params: { q, taille: 8 } })
    return [["Alertes de l'agence", alertes.items.map((a) => ({ icon: BellRing, key: a.id, label: a.id, sub: `${a.compte} · ${STATUTS[a.statut]}`, niveau: a.niveau, to: `/responsable/alertes/${a.id}` }))]].filter(([, i]) => i.length)
  }
  const users = await api('/api/admin/utilisateurs')
  const ql = q.toLowerCase()
  return [['Utilisateurs', users.filter((u) => `${u.nomComplet} ${u.email}`.toLowerCase().includes(ql)).slice(0, 6)
    .map((u) => ({ icon: User, key: u.id, label: u.nomComplet, sub: `${u.roleLibelle} · ${u.email}`, to: '/admin/utilisateurs' }))]].filter(([, i]) => i.length)
}

const PLACEHOLDER = {
  analyste: 'Rechercher une alerte (AL-…), une opération (B…, F…) ou un compte (MA…)',
  responsable: "Rechercher une alerte ou un compte de l'agence…",
  admin: 'Rechercher un utilisateur…',
}

export default function GlobalSearch({ role }) {
  const navigate = useNavigate()
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const [cursor, setCursor] = useState(0)
  const [groups, setGroups] = useState([])
  const [loading, setLoading] = useState(false)
  const ref = useRef(null)
  const inputRef = useRef(null)
  const dq = useDebounced(q.trim(), 300)

  useEffect(() => {
    if (dq.length < 2) { setGroups([]); return }
    let actif = true
    setLoading(true)
    rechercher(role, dq).then((g) => actif && setGroups(g)).catch(() => actif && setGroups([])).finally(() => actif && setLoading(false))
    return () => { actif = false }
  }, [dq, role])

  useEffect(() => {
    const close = (e) => { if (!ref.current?.contains(e.target)) setOpen(false) }
    const shortcut = (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); inputRef.current?.focus() } }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', shortcut)
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', shortcut) }
  }, [])

  const flat = groups.flatMap(([, items]) => items)
  const go = (item) => { navigate(item.to); setOpen(false); setQ('') }
  const onKey = (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setCursor((c) => Math.min(c + 1, flat.length - 1)) }
    if (e.key === 'ArrowUp') { e.preventDefault(); setCursor((c) => Math.max(c - 1, 0)) }
    if (e.key === 'Enter' && flat[cursor]) go(flat[cursor])
    if (e.key === 'Escape') setOpen(false)
  }

  let idx = -1
  return (
    <div className="search" ref={ref}>
      {loading ? <Loader2 size={16} className="spin" /> : <Search size={16} />}
      <input ref={inputRef} placeholder={PLACEHOLDER[role]} value={q}
        onChange={(e) => { setQ(e.target.value); setOpen(true); setCursor(0) }} onFocus={() => setOpen(true)} onKeyDown={onKey} />
      <span className="kbd">Ctrl K</span>
      {open && dq.length >= 2 && !loading && (
        <div className="dropdown">
          {groups.length === 0 && <div className="empty" style={{ padding: 18 }}>Aucun résultat pour « {dq} »</div>}
          {groups.map(([title, items]) => (
            <div className="dd-group" key={title}>
              <div className="dd-title">{title}</div>
              {items.map((it) => {
                idx += 1
                const i = idx
                return (
                  <button key={it.key} className={`dd-item ${i === cursor ? 'on' : ''}`} onMouseEnter={() => setCursor(i)} onClick={() => go(it)}>
                    <it.icon size={15} color="var(--text-3)" />
                    <div style={{ minWidth: 0 }}>
                      <div className="mono" style={{ fontWeight: 600 }}>{it.label}</div>
                      <div className="small muted" style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{it.sub}</div>
                    </div>
                    {it.niveau && it.niveau !== 'Non évaluée' && <span className="meta"><NiveauBadge niveau={it.niveau} /></span>}
                  </button>
                )
              })}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
