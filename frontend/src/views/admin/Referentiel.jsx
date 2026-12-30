import { Check, Minus } from 'lucide-react'
import { PageHeader, Card, DataTable, Loading, ErrorBox } from '../../components/ui'
import { useApi } from '../../api/hooks'
import { useAuth } from '../../context/AuthContext'
import { fmtNum } from '../../utils/format'

/** Droits de chaque profil : ce tableau reflète les contrôles réellement appliqués par l'API. */
const DROITS = [
  ['Tableau de bord', true, true, 'son agence'],
  ['Consulter les alertes', true, false, 'son agence'],
  ['Traiter une alerte (prise en charge, décision, observation)', true, false, false],
  ['Envoyer le SMS d\'une alerte au client', true, false, false],
  ['Rechercher les opérations et voir leur explication', true, false, false],
  ['Graphe transactionnel et analyse temporelle d\'un compte', true, false, false],
  ['Notifications envoyées aux clients', true, false, 'son agence'],
  ['Assistant IA', true, true, 'son agence'],
  ['Gérer les utilisateurs', false, true, false],
  ['Modèle, règles, seuils et simulation', false, true, false],
  ['Vérifier un fichier d\'opérations', false, true, false],
  ['Numéros de téléphone des clients et service SMS', false, true, false],
  ['Journal d\'activité', false, true, false],
]
const Cellule = ({ v }) => (v === true ? <Check size={16} color="var(--low)" /> : v === false ? <Minus size={16} color="var(--text-3)" /> : <span className="small">{v}</span>)

export function Roles() {
  return (
    <>
      <PageHeader title="Rôles et permissions" subtitle="Le client bancaire n'a pas d'accès : il reçoit des notifications et répond à « Est-ce bien vous ? ». Toute tentative d'accès hors de ses droits est refusée par l'API et enregistrée dans le journal." />
      <Card pad={false}>
        <table className="table perm">
          <thead><tr><th>Fonctionnalité</th><th>Analyste</th><th>Administrateur</th><th>Responsable d'agence</th></tr></thead>
          <tbody>{DROITS.map(([f, ...r]) => <tr key={f}><td>{f}</td>{r.map((v, i) => <td key={i}><Cellule v={v} /></td>)}</tr>)}</tbody>
        </table>
      </Card>
    </>
  )
}

export function Agences() {
  const { userName } = useAuth()
  const { data, error, reload } = useApi('/api/agences')
  return (
    <>
      <PageHeader title="Agences" subtitle="Une agence par district de la banque Berka. Les responsables d'agence sont rattachés depuis la page Utilisateurs." />
      <Card pad={false}>
        <ErrorBox error={error} onRetry={reload} />
        {!data ? !error && <Loading /> : (
          <DataTable rows={data} pageSize={20} initialSort={{ key: 'comptes', dir: 'desc' }}
            columns={[
              { key: 'id', label: 'Code', render: (a) => <span className="mono">{a.id}</span> },
              { key: 'nom', label: 'Agence' },
              { key: 'region', label: 'Région' },
              { key: 'comptes', label: 'Comptes', align: 'right', render: (a) => <span className="num">{fmtNum(a.comptes)}</span> },
              { key: 'alertesOuvertes', label: 'Alertes ouvertes', align: 'right', render: (a) => <span className="num">{fmtNum(a.alertesOuvertes)}</span> },
              { key: 'responsable', label: 'Responsable', render: (a) => (a.responsable ? userName(a.responsable) : <span className="muted">—</span>) },
            ]} />
        )}
      </Card>
    </>
  )
}
