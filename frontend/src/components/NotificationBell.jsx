import { useEffect, useRef, useState } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { Bell, BellRing, ShieldAlert } from 'lucide-react'
import { api } from '../api/client'
import { fmtDate, fmtMoney } from '../utils/format'
import { NiveauBadge } from './ui'

/** Centre de notifications internes (différent des notifications envoyées aux clients). */
async function charger(role) {
  if (role === 'admin') {
    const j = await api('/api/admin/journaux', { params: { action: 'ACCES_REFUSE', taille: 6 } })
    return j.items.map((x) => ({ id: x.id, icon: ShieldAlert, titre: `Accès refusé : ${x.ressource}`, sub: `${x.utilisateur || '—'} · ${fmtDate(x.date)}`, to: '/admin/journaux' }))
  }
  const base = role === 'responsable' ? '/responsable' : '/analyste'
  const r = await api('/api/alertes', { params: { statut: 'NOUVELLE', taille: 6 } })
  return r.items.map((a) => ({ id: a.id, icon: BellRing, titre: `Nouvelle alerte ${a.id}`, sub: `${a.compte} · ${fmtMoney(a.montantTotal)} · ${fmtDate(a.debut)}`, niveau: a.niveau, to: `${base}/alertes/${a.id}` }))
}

export default function NotificationBell({ role }) {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)
  const [seen, setSeen] = useState(false)
  const [list, setList] = useState([])
  const ref = useRef(null)

  useEffect(() => { charger(role).then(setList).catch(() => setList([])) }, [role, pathname])
  useEffect(() => setOpen(false), [pathname])
  useEffect(() => {
    const close = (e) => { if (!ref.current?.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  return (
    <div style={{ position: 'relative' }} ref={ref}>
      <button className="icon-btn" aria-label="Notifications" onClick={() => { setOpen(!open); setSeen(true) }}>
        <Bell size={17} />{list.length > 0 && !seen && <span className="dot" />}
      </button>
      {open && (
        <div className="dropdown right">
          <div style={{ padding: '12px 14px', borderBottom: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between' }}>
            <b>{role === 'admin' ? 'Accès refusés récents' : 'Nouvelles alertes'}</b><span className="small muted">{list.length} élément(s)</span>
          </div>
          {list.length === 0 && <div className="empty">Rien de nouveau.</div>}
          {list.map((n) => (
            <button key={n.id} className="dd-item" onClick={() => navigate(n.to)}>
              <div className="kpi-icon t-primary" style={{ width: 30, height: 30 }}><n.icon size={15} /></div>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontWeight: 600, fontSize: 13 }}>{n.titre}</div>
                <div className="small muted">{n.sub}</div>
              </div>
              {n.niveau && <span className="meta"><NiveauBadge niveau={n.niveau} /></span>}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
