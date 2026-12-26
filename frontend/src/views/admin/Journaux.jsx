import { useState } from 'react'
import { PageHeader, Card, DataTable, Badge, Pager, Loading, ErrorBox } from '../../components/ui'
import { useApi } from '../../api/hooks'
import { useAuth } from '../../context/AuthContext'
import { fmtDate } from '../../utils/format'

const ACTIONS = {
  CONNEXION: ['Connexion', 'low'], DECONNEXION: ['Déconnexion', 'gray'], ECHEC_CONNEXION: ['Échec de connexion', 'high'], DEMANDE_REINITIALISATION: ['Mot de passe oublié', 'mid'],
  ACCES_REFUSE: ['Accès refusé', 'high'], TRAITEMENT_ALERTE: ['Traitement d\'alerte', 'primary'],
  CONSULTATION_GRAPHE: ['Consultation du graphe', 'gray'], SIMULATION_REPONSE_CLIENT: ['Réponse client (simulée)', 'info'],
  CREATION_UTILISATEUR: ['Création d\'utilisateur', 'mid'], MODIFICATION_UTILISATEUR: ['Modification d\'utilisateur', 'mid'],
  MODIFICATION_REGLE: ['Modification de règle', 'mid'], MODIFICATION_SEUILS: ['Modification des seuils', 'mid'],
  VERIFICATION_IMPORT: ['Vérification d\'import', 'info'], CHARGEMENT_BASE: ['Chargement de la base', 'gray'],
  ENVOI_SMS_CLIENT: ['SMS envoyé au client', 'primary'], REPONSE_CLIENT: ['Réponse du client (lien SMS)', 'info'],
  SMS_TEST: ['SMS de test', 'gray'], COMPTE_DEMO_SMS: ['Compte de démonstration SMS', 'mid'],
}
const TAILLE = 25

/** Journal d'activité : traçabilité des connexions, décisions, modifications et accès refusés. */
export default function Journaux() {
  const { refs } = useAuth()
  const [action, setAction] = useState('')
  const [utilisateur, setUtilisateur] = useState('')
  const [page, setPage] = useState(1)
  const { data, error, reload } = useApi('/api/admin/journaux', { action, utilisateur, page, taille: TAILLE })

  return (
    <>
      <PageHeader title="Journal d'activité" subtitle="Chaque action sensible est enregistrée : qui, quoi, quand, depuis quelle adresse." />
      <Card pad={false}>
        <div className="toolbar">
          <select className="select" value={action} onChange={(e) => { setAction(e.target.value); setPage(1) }}>
            <option value="">Toutes les actions</option>
            {Object.entries(ACTIONS).map(([k, [v]]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <select className="select" value={utilisateur} onChange={(e) => { setUtilisateur(e.target.value); setPage(1) }}>
            <option value="">Tous les utilisateurs</option>
            {Object.values(refs.users).map((u) => <option key={u.id} value={u.id}>{u.nomComplet}</option>)}
          </select>
        </div>
        <ErrorBox error={error} onRetry={reload} />
        {!data ? !error && <Loading /> : (
          <>
            <DataTable rows={data.items} serveur pageSize={TAILLE} empty="Aucune entrée."
              columns={[
                { key: 'date', label: 'Date', render: (j) => fmtDate(j.date) },
                { key: 'action', label: 'Action', render: (j) => <Badge tone={ACTIONS[j.action]?.[1] || 'gray'}>{ACTIONS[j.action]?.[0] || j.action}</Badge> },
                { key: 'utilisateur', label: 'Utilisateur', render: (j) => j.utilisateur || <span className="muted">Système</span> },
                { key: 'ressource', label: 'Ressource', render: (j) => <span className="mono small">{j.ressource || '—'}</span> },
                { key: 'details', label: 'Détails', render: (j) => <span className="small muted">{j.details ? Object.entries(j.details).map(([k, v]) => `${k} : ${typeof v === 'object' ? JSON.stringify(v) : v}`).join(' · ') : '—'}</span> },
                { key: 'ip', label: 'Adresse IP', render: (j) => <span className="mono small">{j.ip || '—'}</span> },
              ].map((c) => ({ ...c, sortable: false }))} />
            <Pager page={page} taille={TAILLE} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>
    </>
  )
}
