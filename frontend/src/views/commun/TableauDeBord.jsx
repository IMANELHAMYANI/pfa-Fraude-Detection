import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { ArrowLeftRight, ShieldAlert, Clock, Banknote, MessageSquareWarning, Briefcase, Ban } from 'lucide-react'
import { PageHeader, Card, KpiCard, DataTable, StatutBadge, ScoreBar, NiveauBadge, Motifs, Loading, ErrorBox, Tabs, Badge } from '../../components/ui'
import { AlertsTrend, RiskDonut, HBar, VBar } from '../../components/charts'
import { useApi } from '../../api/hooks'
import { useAuth } from '../../context/AuthContext'
import { NIVEAUX, NIVEAU_COULEUR, STATUTS, fmtNum, fmtCompact, fmtDate, fmtMoney, fmtMois } from '../../utils/format'

export const PERIODES = [{ value: 3, label: '3 mois' }, { value: 12, label: '12 mois' }, { value: 24, label: '2 ans' }, { value: 72, label: 'Tout' }]

export function usePeriode() { return useState(12) }

export function Indicateurs({ d, base }) {
  const k = d.kpi
  return (
    <div className="grid g-4">
      <KpiCard icon={ArrowLeftRight} label="Opérations sur la période" value={fmtNum(k.operations)}
        delta={`${fmtNum(k.operationsSignalees)} en alerte (${((k.operationsSignalees / Math.max(k.operations, 1)) * 100).toFixed(2)} %)`} tone="primary"
        to={base === '/analyste' ? '/analyste/transactions' : undefined} linkLabel="Consulter" />
      <KpiCard icon={Clock} label="Alertes à traiter" value={fmtNum(k.alertesNouvelles)} delta={`${fmtNum(k.alertesOuvertes)} ouvertes au total`}
        tone="mid" to={base && `${base}/alertes?statut=NOUVELLE`} linkLabel="Voir les nouvelles" />
      <KpiCard icon={ShieldAlert} label="Dossiers d'alerte sur la période" value={fmtNum(k.alertes)}
        delta={`${fmtNum(d.alertesParNiveau.Urgente || 0)} urgentes · ${fmtNum(d.alertesParNiveau.Investigation || 0)} investigations`} tone="high"
        to={base && `${base}/alertes`} linkLabel="Toutes les alertes" />
      <KpiCard icon={Banknote} label="Fraudes confirmées" value={`${fmtCompact(k.montantFraudeConfirme)} DH`}
        delta={`${fmtNum(k.notificationsEnvoyees)} notifications · ${fmtNum(k.confirmationsEnAttente)} réponses attendues`} tone="info"
        to={base && `${base}/notifications`} linkLabel="Notifications clients" />
    </div>
  )
}

export function Graphiques({ d, avecCanaux = true }) {
  const serie = d.serieAlertes.map((x) => ({ ...x, mois: fmtMois(x.mois) }))
  return (
    <>
      <div className="grid g-2-1 mt">
        <Card title="Évolution des alertes" subtitle="Dossiers créés chaque mois, par niveau">
          <AlertsTrend data={serie} keys={NIVEAUX} colors={NIVEAU_COULEUR} xKey="mois" />
        </Card>
        <Card title="Répartition par niveau" subtitle="Dossiers de la période">
          <RiskDonut data={NIVEAUX.map((n) => ({ name: n, value: d.alertesParNiveau[n] || 0, color: NIVEAU_COULEUR[n] }))} centerLabel="dossiers" />
        </Card>
      </div>
      <div className={`grid ${avecCanaux ? 'g-2' : ''} mt`}>
        <Card title="Règles métier déclenchées" subtitle="Opérations en alerte ayant déclenché chaque règle">
          <HBar data={d.reglesDeclenchees.map((r) => ({ nom: `${r.code} · ${r.libelle.length > 36 ? r.libelle.slice(0, 35) + '…' : r.libelle}`, n: r.nb }))}
            height={Math.max(180, d.reglesDeclenchees.length * 32)} />
        </Card>
        {avecCanaux && (
          <Card title="Statut des dossiers" subtitle="Où en est le traitement des alertes de la période">
            <VBar data={Object.entries(STATUTS).map(([k, v]) => ({ statut: v, Dossiers: d.alertesParStatut[k] || 0 }))}
              xKey="statut" bars={[{ key: 'Dossiers', color: '#6b56c6' }]} height={Math.max(180, d.reglesDeclenchees.length * 32)} />
          </Card>
        )}
      </div>
    </>
  )
}

export function AlertesTable({ base, params, pageSize = 8 }) {
  const navigate = useNavigate()
  const { userName, agenceName, refs } = useAuth()
  const { data, loading, error, reload } = useApi('/api/alertes', { taille: pageSize, ...params })
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (loading && !data) return <Loading />
  return (
    <DataTable rows={data.items} pageSize={pageSize} serveur onRowClick={(a) => navigate(`${base}/alertes/${a.id}`)} empty="Aucune alerte."
      columns={[
        { key: 'id', label: 'Dossier', render: (a) => <b className="mono">{a.id}</b> },
        { key: 'niveau', label: 'Niveau', render: (a) => <NiveauBadge niveau={a.niveau} /> },
        { key: 'compte', label: 'Compte', render: (a) => <span className="mono">{a.compte}</span> },
        { key: 'motifs', label: 'Règles', render: (a) => <Motifs motifs={a.motifs} regles={refs.regles} /> },
        { key: 'score', label: 'Score', render: (a) => <ScoreBar score={a.score} niveau={a.niveau} motifs={a.motifs} seuil={refs.seuilModele} /> },
        { key: 'montantTotal', label: 'Montant', align: 'right', render: (a) => <span className="num">{fmtMoney(a.montantTotal)}</span> },
        { key: 'agence', label: 'Agence', render: (a) => <span className="small">{agenceName(a.agence).replace('Agence ', '')}</span> },
        { key: 'debut', label: 'Date', render: (a) => fmtDate(a.debut) },
        { key: 'statut', label: 'Statut', render: (a) => <StatutBadge statut={a.statut} /> },
        { key: 'analyste', label: 'Analyste', render: (a) => (a.analyste ? userName(a.analyste) : <span className="muted">—</span>) },
      ].map((c) => ({ ...c, sortable: false }))}
    />
  )
}

/** Une carte « à suivre » : un chiffre, une courte liste cliquable et un lien vers la liste complète. */
function CarteSuivi({ icon: Icon, tone, titre, valeur, detail, lien, vide, children }) {
  return (
    <Card title={<span style={{ display: 'inline-flex', gap: 8, alignItems: 'center' }}><Icon size={16} color={`var(--${tone})`} />{titre}</span>}
      actions={lien && <Link to={lien} className="btn btn-sm">Voir</Link>}>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, margin: '4px 0 10px' }}>
        <b style={{ fontSize: 26, color: valeur ? `var(--${tone})` : 'var(--text-2)' }}>{fmtNum(valeur)}</b>
        <span className="small muted">{detail}</span>
      </div>
      {valeur ? <div className="suivi-liste">{children}</div> : <div className="small muted">{vide}</div>}
    </Card>
  )
}

function LigneSuivi({ to, children }) {
  return <Link to={to} className="suivi-ligne">{children}</Link>
}

/** Ce qui attend une action, quelle que soit la période : réponses des clients, dossiers en cours de
 * l'analyste connecté, comptes bloqués. */
export function ASuivre({ base }) {
  const { role } = useAuth()
  const { data: s } = useApi('/api/tableau-de-bord/a-suivre')
  if (!s) return null
  const analyste = role.key === 'analyste'
  return (
    <div className={`grid ${analyste ? 'g-3' : 'g-2'} mt`}>
      <CarteSuivi icon={MessageSquareWarning} tone="high" titre="Réponses des clients"
        valeur={s.reponses.contestees} detail={`« Ce n'est pas moi » · ${fmtNum(s.reponses.confirmees)} « c'est bien moi »`}
        lien={`${base}/alertes?reponse=CONTESTE&statut=OUVERTE`} vide="Aucune réponse de client sur un dossier ouvert.">
        {s.reponses.items.map((r) => (
          <LigneSuivi key={r.id + r.reponduLe} to={`${base}/alertes/${r.id}`}>
            <b className="mono">{r.id}</b><span className="ellipsis">{r.client}</span>
            <Badge tone={r.reponse === 'CONTESTE' ? 'high' : 'low'}>{r.reponse === 'CONTESTE' ? "Ce n'est pas moi" : "C'est moi"}</Badge>
          </LigneSuivi>
        ))}
      </CarteSuivi>
      {analyste && (
        <CarteSuivi icon={Briefcase} tone="primary" titre="Mes dossiers en cours"
          valeur={s.mesDossiers.total} detail="pris en charge, à clôturer"
          lien={`${base}/alertes?mes=1&statut=EN_COURS`} vide="Aucun dossier en cours : prenez-en un dans la liste ci-dessous.">
          {s.mesDossiers.items.map((a) => (
            <LigneSuivi key={a.id} to={`${base}/alertes/${a.id}`}>
              <b className="mono">{a.id}</b><span className="ellipsis">{a.client}</span><NiveauBadge niveau={a.niveau} />
            </LigneSuivi>
          ))}
        </CarteSuivi>
      )}
      <CarteSuivi icon={Ban} tone="high" titre="Comptes bloqués"
        valeur={s.comptesBloques.total} detail="à débloquer après enquête"
        lien={`${base}/alertes?bloque=1`} vide="Aucun compte bloqué.">
        {s.comptesBloques.items.map((c) => (
          <LigneSuivi key={c.compte} to={c.alerte ? `${base}/alertes/${c.alerte}` : `${base}/alertes?bloque=1`}>
            <b className="mono">{c.compte}</b><span className="ellipsis">{c.client}</span><span className="small muted">{fmtDate(c.bloqueLe)}</span>
          </LigneSuivi>
        ))}
      </CarteSuivi>
    </div>
  )
}

/** Tableau de bord commun à l'analyste et au responsable (l'API restreint le responsable à son agence). */
export default function TableauDeBord({ base, titre, sousTitre, actions }) {
  const [mois, setMois] = usePeriode()
  const { data: d, error, reload } = useApi('/api/tableau-de-bord', { mois })
  return (
    <>
      <PageHeader title={titre} subtitle={sousTitre}
        actions={<>{actions}<Tabs value={mois} options={PERIODES} onChange={setMois} /></>} />
      <ErrorBox error={error} onRetry={reload} />
      {!d ? !error && <Loading /> : (
        <>
          <Indicateurs d={d} base={base} />
          <ASuivre base={base} />
          <Graphiques d={d} />
          <Card className="mt" pad={false} title="Dossiers nouveaux, par score décroissant"
            subtitle="Les alertes que personne n'a encore prises en charge"
            actions={<Link to={`${base}/alertes`} className="btn btn-sm">Toutes les alertes</Link>}>
            <div style={{ marginTop: 12 }}><AlertesTable base={base} params={{ statut: 'NOUVELLE', tri: 'score' }} /></div>
          </Card>
        </>
      )}
    </>
  )
}

