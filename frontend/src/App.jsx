import { Navigate, Route, Routes, Link } from 'react-router-dom'
import { ShieldX } from 'lucide-react'
import { useAuth } from './context/AuthContext'
import Layout from './components/Layout'
import Login from './views/Login'
import ReponseClient from './views/ReponseClient'

import AlerteListe from './views/commun/AlerteListe'
import AlerteDossier from './views/commun/AlerteDossier'
import Notifications from './views/commun/Notifications'
import Assistant from './views/commun/Assistant'

import TableauDeBordAnalyste from './views/analyste/TableauDeBord'
import Transactions from './views/analyste/Transactions'
import TransactionDetail from './views/analyste/TransactionDetail'
import Graphe from './views/analyste/Graphe'
import AnalyseTemporelle from './views/analyste/AnalyseTemporelle'

import TableauDeBordAdmin from './views/admin/TableauDeBord'
import Utilisateurs from './views/admin/Utilisateurs'
import { Roles, Agences } from './views/admin/Referentiel'
import Importations from './views/admin/Importations'
import Detection from './views/admin/Detection'
import Journaux from './views/admin/Journaux'
import SmsClients from './views/admin/SmsClients'

import TableauDeBordResponsable from './views/responsable/TableauDeBord'

/** Contrôle d'accès par profil côté interface. L'API vérifie aussi les droits à chaque requête. */
function RequireRole({ role, children }) {
  const { user, role: courant, ready } = useAuth()
  if (!ready) return <div className="empty" style={{ paddingTop: 120 }}>Chargement de la session…</div>
  if (!user) return <Navigate to="/login" replace />
  if (courant.key !== role) return <AccesRefuse />
  return children
}

function AccesRefuse() {
  const { role } = useAuth()
  return (
    <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', padding: 24 }}>
      <div className="card card-pad" style={{ maxWidth: 440, textAlign: 'center' }}>
        <div className="kpi-icon t-high" style={{ margin: '0 auto 12px', width: 52, height: 52 }}><ShieldX size={26} /></div>
        <h2 style={{ fontSize: 19 }}>Accès refusé</h2>
        <p className="muted">Votre profil <b>{role?.label}</b> ne dispose pas des droits nécessaires pour cette fonctionnalité. L'API refuse aussi ces données à votre profil, et la tentative est enregistrée dans le journal d'activité.</p>
        <Link className="btn btn-primary" to={role?.home || '/login'}>Retour à mon espace</Link>
      </div>
    </div>
  )
}

function Accueil() {
  const { user, role, ready } = useAuth()
  if (!ready) return null
  return <Navigate to={user ? role.home : '/login'} replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/r/:jeton" element={<ReponseClient />} />
      <Route path="/" element={<Accueil />} />

      <Route path="/analyste" element={<RequireRole role="analyste"><Layout /></RequireRole>}>
        <Route index element={<TableauDeBordAnalyste />} />
        <Route path="alertes" element={<AlerteListe base="/analyste" />} />
        <Route path="alertes/:id" element={<AlerteDossier base="/analyste" />} />
        <Route path="transactions" element={<Transactions />} />
        <Route path="transactions/:id" element={<TransactionDetail />} />
        <Route path="graphe" element={<Graphe />} />
        <Route path="temporel" element={<AnalyseTemporelle />} />
        <Route path="assistant" element={<Assistant base="/analyste" />} />
        <Route path="notifications" element={<Notifications base="/analyste" />} />
      </Route>

      <Route path="/admin" element={<RequireRole role="admin"><Layout /></RequireRole>}>
        <Route index element={<TableauDeBordAdmin />} />
        <Route path="utilisateurs" element={<Utilisateurs />} />
        <Route path="roles" element={<Roles />} />
        <Route path="agences" element={<Agences />} />
        <Route path="importations" element={<Importations />} />
        <Route path="detection" element={<Detection />} />
        <Route path="journaux" element={<Journaux />} />
        <Route path="sms" element={<SmsClients />} />
        <Route path="assistant" element={<Assistant base="/admin" />} />
      </Route>

      <Route path="/responsable" element={<RequireRole role="responsable"><Layout /></RequireRole>}>
        <Route index element={<TableauDeBordResponsable />} />
        <Route path="alertes" element={<AlerteListe base="/responsable" />} />
        <Route path="alertes/:id" element={<AlerteDossier base="/responsable" />} />
        <Route path="notifications" element={<Notifications base="/responsable" />} />
        <Route path="assistant" element={<Assistant base="/responsable" />} />
      </Route>

      <Route path="*" element={<Accueil />} />
    </Routes>
  )
}
