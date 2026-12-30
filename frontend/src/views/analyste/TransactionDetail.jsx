import { useParams, Link } from 'react-router-dom'
import { Network, Activity, FolderOpen } from 'lucide-react'
import { PageHeader, Card, Loading, ErrorBox, Badge } from '../../components/ui'
import { ScoreJauge, ExplicationShap, ContexteTemporel, ReglesDeclenchees } from '../../components/Explication'
import { useApi } from '../../api/hooks'
import { useAuth } from '../../context/AuthContext'
import { fmtDate, fmtMoney, TYPES, CANAUX, NIVEAU_ACTION } from '../../utils/format'

/** Détail d'une opération : données, prédiction du modèle, règles, explication SHAP, contexte temporel. */
export default function TransactionDetail() {
  const { id } = useParams()
  const { data: t, error, reload } = useApi(`/api/transactions/${id}`)
  const { refs } = useAuth()
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!t) return <Loading />
  const evaluee = t.score !== null

  return (
    <>
      <PageHeader title={`Opération ${t.id}`} crumbs={[{ label: 'Opérations', to: '/analyste/transactions' }, { label: t.id }]}
        subtitle={`${TYPES[t.type] || t.type} · ${fmtDate(t.date)} · compte ${t.compte} (${t.client})`}
        actions={<>
          {t.alerte && <Link className="btn btn-primary" to={`/analyste/alertes/${t.alerte}`}><FolderOpen size={15} />Dossier {t.alerte}</Link>}
          <Link className="btn" to={`/analyste/graphe?compte=${t.compte}`}><Network size={15} />Graphe</Link>
          <Link className="btn" to={`/analyste/temporel?compte=${t.compte}`}><Activity size={15} />Analyse temporelle</Link>
        </>} />
      <div className="grid g-3">
        <Card title="Opération">
          <dl className="kv">
            <dt>Montant</dt><dd className="num">{t.sens === 'CREDIT' ? '+' : '−'}{fmtMoney(t.montant)}</dd>
            <dt>Solde avant</dt><dd className="num">{fmtMoney(t.soldeAvant)}</dd>
            <dt>Solde après</dt><dd className="num">{fmtMoney(t.soldeApres)}</dd>
            <dt>Canal</dt><dd>{CANAUX[t.canal] || t.canal}</dd>
            <dt>Partenaire</dt><dd className="mono">{t.partenaire || '—'}</dd>
            <dt>Agence</dt><dd>{t.agenceNom}</dd>
            <dt>Nature</dt><dd>{t.automatique ? <Badge tone="gray">automatique</Badge> : <Badge tone="primary">déclenchée par le client</Badge>} {t.recurrent && <Badge tone="info">récurrente</Badge>}</dd>
          </dl>
        </Card>
        <Card title="Évaluation du moteur" subtitle={evaluee ? `Modèle ${t.versionModele}` : undefined}>
          {evaluee ? (
            <>
              <ScoreJauge score={t.score} niveau={t.niveau} motifs={t.motifs} seuil={refs.seuilModele} />
              <div className="notice t-info" style={{ marginTop: 14 }}><span><b>Action :</b> {NIVEAU_ACTION[t.niveau]}</span></div>
            </>
          ) : <div className="muted">Opération automatique (intérêts, frais, ordre permanent…) : elle n'est pas évaluée par le moteur.</div>}
        </Card>
        <Card title="Règles métier déclenchées"><ReglesDeclenchees regles={t.regles} /></Card>
      </div>
      {evaluee && (
        <div className="grid g-2 mt">
          <Card title="Pourquoi ce score ?" subtitle="Contribution de chaque variable (SHAP), calculée pour les opérations en alerte"><ExplicationShap explication={t.explication} /></Card>
          <Card title="Comparée aux habitudes du client" subtitle="Valeurs calculées uniquement avec le passé du compte"><ContexteTemporel explication={t.explication} />
            {!t.explication && <div className="muted small">Disponible pour les opérations en alerte.</div>}</Card>
        </div>
      )}
    </>
  )
}
