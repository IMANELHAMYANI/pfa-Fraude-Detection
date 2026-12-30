import { useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useNavigate, useLocation } from 'react-router-dom'
import {
  LayoutDashboard, ArrowLeftRight, BellRing, Network, Activity, Bot, Send, Users, ShieldCheck, Building2,
  Upload, Cpu, ScrollText, LogOut, ShieldCheck as Shield, UserCog, Building, ScanSearch, ChevronDown, Clock, CalendarDays,
  MessageSquare,
} from 'lucide-react'
import GlobalSearch from './GlobalSearch'
import NotificationBell from './NotificationBell'
import { marquerDansApp, useAuth } from '../context/AuthContext'
import { useApi } from '../api/hooks'
import { initials, fmtDay, fmtDate } from '../utils/format'

const ROLE_ICON = { analyste: ScanSearch, admin: UserCog, responsable: Building }


export const NAV = {
  analyste: [
    { section: 'Pilotage' },
    { to: '/analyste', label: 'Tableau de bord', icon: LayoutDashboard, end: true },
    { section: 'Investigation' },
    { to: '/analyste/alertes', label: 'Alertes', icon: BellRing, count: 'nouvelles' },
    { to: '/analyste/transactions', label: 'Transactions', icon: ArrowLeftRight },
    { to: '/analyste/graphe', label: 'Graphe transactionnel', icon: Network },
    { to: '/analyste/temporel', label: 'Analyse temporelle', icon: Activity },
    { to: '/analyste/assistant', label: 'Assistant IA', icon: Bot },
    { section: 'Suivi' },
    { to: '/analyste/notifications', label: 'Notifications clients', icon: Send },
  ],
  admin: [
    { section: 'Pilotage' },
    { to: '/admin', label: 'Tableau de bord', icon: LayoutDashboard, end: true },
    { section: 'Gestion' },
    { to: '/admin/utilisateurs', label: 'Utilisateurs', icon: Users },
    { to: '/admin/roles', label: 'Rôles et permissions', icon: ShieldCheck },
    { to: '/admin/agences', label: 'Agences', icon: Building2 },
    { section: 'Données et IA' },
    { to: '/admin/importations', label: 'Importations', icon: Upload },
    { to: '/admin/detection', label: 'Modèle, règles et seuils', icon: Cpu },
    { to: '/admin/sms', label: 'SMS aux clients', icon: MessageSquare },
    { section: 'Système' },
    { to: '/admin/journaux', label: "Journal d'activité", icon: ScrollText },
    { to: '/admin/assistant', label: 'Assistant IA', icon: Bot },
  ],
  responsable: [
    { section: 'Mon agence' },
    { to: '/responsable', label: 'Tableau de bord', icon: LayoutDashboard, end: true },
    { to: '/responsable/alertes', label: "Alertes de l'agence", icon: BellRing, count: 'nouvelles' },
    { to: '/responsable/notifications', label: 'Notifications envoyées', icon: Send },
    { to: '/responsable/assistant', label: 'Assistant IA', icon: Bot },
  ],
}

export default function Layout() {
  useEffect(() => { marquerDansApp() }, [])
  const { user, role, logout } = useAuth()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const items = NAV[role.key]
  const { agenceName, refs } = useAuth()
  const agence = user.agence ? { nom: agenceName(user.agence) } : null
  // compteur des alertes au statut « Nouvelle », rafraîchi à chaque changement de page
  const { data: nouv } = useApi(role.key === 'admin' ? null : '/api/alertes', { statut: 'NOUVELLE', taille: 1, _: pathname })
  const nouvelles = nouv?.total || 0

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-logo"><Shield size={19} /></div>
          <div><strong>FraudDetection</strong><span>Espace {role.label.toLowerCase()}</span></div>
        </div>
        {agence && <div className="agence-chip"><Building size={14} />{agence.nom}</div>}
        <nav className="nav">
          {items.map((it, i) =>
            it.section ? <div key={i} className="nav-section">{it.section}</div> : (
              <NavLink key={it.to} to={it.to} end={it.end}>
                <it.icon size={17} />{it.label}
                {it.count && nouvelles > 0 && <span className="count" title={`${nouvelles} alerte(s) nouvelle(s)`}>{nouvelles}</span>}
              </NavLink>
            ))}
        </nav>
        {refs.dateReference && (
          <div className="sidebar-foot" title="Date de la dernière opération des données (Berka 1993-1998, décalée de 24 ans)">
            <CalendarDays size={14} />Données au {fmtDay(refs.dateReference)}
          </div>
        )}
      </aside>
      <div className="main">
        <header className="topbar">
          <GlobalSearch role={role.key} user={user} />
          <div className="topbar-right">
            <NotificationBell role={role.key} user={user} />
            <MenuUtilisateur user={user} role={role} agence={agence} onLogout={async () => { await logout(); navigate('/login', { replace: true, state: { deconnecte: true } }) }} />
          </div>
        </header>
        <main className="content"><Outlet /></main>
      </div>
    </div>
  )
}

/** Menu du compte connecté (en haut à droite), comme sur les plateformes bancaires. */
function MenuUtilisateur({ user, role, agence, onLogout }) {
  const [ouvert, setOuvert] = useState(false)
  const ref = useRef(null)
  const RoleIcon = ROLE_ICON[role.key]
  useEffect(() => {
    if (!ouvert) return
    const fermer = (e) => { if (!ref.current?.contains(e.target)) setOuvert(false) }
    const echap = (e) => { if (e.key === 'Escape') setOuvert(false) }
    document.addEventListener('mousedown', fermer); document.addEventListener('keydown', echap)
    return () => { document.removeEventListener('mousedown', fermer); document.removeEventListener('keydown', echap) }
  }, [ouvert])
  return (
    <div className="user-menu" ref={ref}>
      <button className="user" aria-haspopup="menu" aria-expanded={ouvert} onClick={() => setOuvert((o) => !o)}>
        <div className="avatar">{initials(user.nomComplet)}</div>
        <div><b>{user.nomComplet}</b><span>{role.label}</span></div>
        <ChevronDown size={15} className={`chev ${ouvert ? 'up' : ''}`} />
      </button>
      {ouvert && (
        <div className="user-pop" role="menu">
          <div className="user-pop-head">
            <div className="avatar avatar-lg">{initials(user.nomComplet)}</div>
            <div><b>{user.nomComplet}</b><span>{user.email}</span></div>
          </div>
          <div className="user-pop-row"><RoleIcon size={15} />{role.label}{agence ? ` · ${agence.nom}` : ''}</div>
          {user.derniereConnexion && <div className="user-pop-row"><Clock size={15} />Session ouverte le {fmtDate(user.derniereConnexion)}</div>}
          <button role="menuitem" className="user-pop-out" onClick={onLogout}><LogOut size={15} />Se déconnecter</button>
        </div>
      )}
    </div>
  )
}
