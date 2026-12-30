import { Link } from 'react-router-dom'
import { Users, Cpu, Upload, ScrollText } from 'lucide-react'
import { PageHeader, Card, Loading, ErrorBox, Tabs, Badge } from '../../components/ui'
import { HBar } from '../../components/charts'
import { useApi } from '../../api/hooks'
import { useAuth } from '../../context/AuthContext'
import { Indicateurs, Graphiques, PERIODES, usePeriode } from '../commun/TableauDeBord'
import { fmtPct, fmtDate } from '../../utils/format'

/** Vue globale de l'administrateur : activité, état du modèle, utilisateurs, agences les plus touchées. */
export default function TableauDeBordAdmin() {
  const [mois, setMois] = usePeriode()
  const { agenceName } = useAuth()
  const { data: d, error, reload } = useApi('/api/tableau-de-bord', { mois })
  const { data: modele } = useApi('/api/admin/modele')
  const { data: users } = useApi('/api/admin/utilisateurs')
  const actif = modele?.versions.find((v) => v.actif)

  return (
    <>
      <PageHeader title="Tableau de bord administrateur" subtitle="Vue globale de la plateforme : activité de détection, modèle en service, utilisateurs"
        actions={<Tabs value={mois} options={PERIODES} onChange={setMois} />} />
      <ErrorBox error={error} onRetry={reload} />
      {!d ? !error && <Loading /> : (
        <>
          <Indicateurs d={d} base={null} />
          <div className="grid g-3 mt">
            <Card title="Modèle en service" actions={<Link className="btn btn-sm" to="/admin/detection"><Cpu size={14} />Gérer</Link>}>
              {!actif ? <Loading /> : (
                <dl className="kv" style={{ gridTemplateColumns: '1fr auto' }}>
                  <dt>Algorithme</dt><dd>{actif.algorithme} · {actif.version}</dd>
                  <dt>Précision (année de test)</dt><dd className="num">{fmtPct(actif.metriques['précision'])}</dd>
                  <dt>Rappel (année de test)</dt><dd className="num">{fmtPct(actif.metriques.rappel)}</dd>
                  <dt>PR-AUC</dt><dd className="num">{actif.metriques['PR-AUC'].toFixed(3)}</dd>
                  <dt>Règles actives</dt><dd className="num">{modele.regles.filter((r) => r.active).length} / {modele.regles.length}</dd>
                </dl>
              )}
            </Card>
            <Card title="Utilisateurs" actions={<Link className="btn btn-sm" to="/admin/utilisateurs"><Users size={14} />Gérer</Link>}>
              {!users ? <Loading /> : (
                <dl className="kv" style={{ gridTemplateColumns: '1fr auto' }}>
                  {['admin', 'analyste', 'responsable'].map((r) => (
                    <span key={r} style={{ display: 'contents' }}><dt>{users.find((u) => u.role === r)?.roleLibelle || r}</dt>
                      <dd className="num">{users.filter((u) => u.role === r && u.actif).length}</dd></span>
                  ))}
                  <dt>Désactivés</dt><dd className="num">{users.filter((u) => !u.actif).length}</dd>
                  <dt>Dernière connexion</dt><dd className="small">{fmtDate(users.map((u) => u.derniereConnexion).filter(Boolean).sort().at(-1))}</dd>
                </dl>
              )}
            </Card>
            <Card title="Accès rapides">
              <div className="stack" style={{ gap: 8 }}>
                <Link className="btn" to="/admin/importations"><Upload size={14} />Vérifier un fichier d'opérations</Link>
                <Link className="btn" to="/admin/detection"><Cpu size={14} />Simuler d'autres seuils</Link>
                <Link className="btn" to="/admin/journaux"><ScrollText size={14} />Journal d'activité</Link>
                <span className="small muted">Prédictions : {modele && Object.entries(modele.predictionsParNiveau).map(([k, v]) => <Badge key={k} tone="gray" dot={false}>{k} {v.toLocaleString('fr-FR')}</Badge>)}</span>
              </div>
            </Card>
          </div>
          <Graphiques d={d} />
          <Card className="mt" title="Agences avec le plus d'alertes" subtitle="Dossiers créés sur la période">
            <HBar data={d.alertesParAgence.map((a) => ({ nom: agenceName(a.agence), n: a.alertes }))} height={Math.max(200, d.alertesParAgence.length * 28)} />
          </Card>
        </>
      )}
    </>
  )
}
