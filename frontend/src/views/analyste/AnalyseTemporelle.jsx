import { useSearchParams, Link } from 'react-router-dom'
import { ResponsiveContainer, ComposedChart, Bar, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, Cell } from 'recharts'
import { Network, CalendarClock, Gauge, Wallet, Moon, Repeat } from 'lucide-react'
import { PageHeader, Card, KpiCard, Loading, ErrorBox, Tabs, DataTable } from '../../components/ui'
import { axis, tip } from '../../components/charts'
import { useApi } from '../../api/hooks'
import { BarreCompte, Suggestions } from './ChoixCompte'
import { NIVEAU_COULEUR, TYPES, fmtMoney, fmtNum, fmtMois, fmtShortDay } from '../../utils/format'

/** Analyse temporelle d'un compte : les habitudes du client, sa limite mensuelle personnalisée et leur évolution. */
export default function AnalyseTemporelle() {
  const [sp, setSp] = useSearchParams()
  const compte = sp.get('compte') || ''
  const mois = Number(sp.get('mois') || 12)
  const jours = Number(sp.get('jours') || 90)
  const maj = (k, v) => { const n = new URLSearchParams(sp); n.set(k, v); setSp(n, { replace: true }) }
  const { data: t, error, loading, reload } = useApi(compte ? `/api/comptes/${compte}/temporel` : null, { mois, jours })
  const h = t?.habitudes
  const depassements = t?.serieMensuelle.filter((m) => m.depasse).length || 0
  const maxHeure = t ? Math.max(...t.heures.map((x) => x.operations), 1) : 1

  return (
    <>
      <PageHeader title="Analyse temporelle" subtitle="Chaque client est comparé à lui-même : son rythme mensuel, sa limite personnalisée, ses heures habituelles et ses paiements récurrents. Tout est calculé uniquement avec le passé du compte." />
      <Card>
        <BarreCompte compte={compte} onChoisir={(c) => maj('compte', c)}>
          <div className="field"><label>Série mensuelle</label><Tabs value={mois} options={[{ value: 12, label: '12 mois' }, { value: 24, label: '24 mois' }, { value: 72, label: 'Tout' }]} onChange={(v) => maj('mois', v)} /></div>
          <div className="field"><label>Série journalière</label><Tabs value={jours} options={[{ value: 30, label: '30 j' }, { value: 90, label: '90 j' }, { value: 365, label: '1 an' }]} onChange={(v) => maj('jours', v)} /></div>
          {compte && <Link className="btn" to={`/analyste/graphe?compte=${compte}`} style={{ alignSelf: 'flex-end' }}><Network size={14} />Graphe du compte</Link>}
        </BarreCompte>
      </Card>

      {!compte ? <Suggestions onChoisir={(c) => maj('compte', c)} /> : (
        <>
          <ErrorBox error={error} onRetry={reload} />
          {!t ? !error && <Loading /> : (
            <div className={loading ? 'loading-overlay' : ''}>
              <div className="grid g-4 mt">
                <KpiCard icon={CalendarClock} label="Habitude : opérations libres par mois" value={fmtNum(Math.round(h.operationsLibresParMois * 10) / 10)}
                  delta={`Médiane des 6 derniers mois · ${fmtNum(h.historiqueJours)} jours d'historique`} tone="primary" />
                <KpiCard icon={Gauge} label="Limite mensuelle personnalisée" value={fmtNum(h.limiteMensuelle)}
                  delta={`Dépassée ${depassements} mois sur ${t.serieMensuelle.length}`} tone={depassements ? 'mid' : 'low'} />
                <KpiCard icon={Wallet} label="Débits mensuels habituels" value={fmtMoney(h.debitsMensuels)} delta={`Solde actuel : ${fmtMoney(h.soldeActuel)}`} tone="info" />
                <KpiCard icon={Moon} label="Heure habituelle" value={h.heureHabituelle === null ? '—' : `${Math.floor(h.heureHabituelle)} h ${String(Math.round((h.heureHabituelle % 1) * 60)).padStart(2, '0')}`}
                  delta={`${Math.round(h.partOperationsDeNuit * 100)} % des opérations la nuit (0 h – 6 h)`} tone="gray" />
              </div>

              <Card className="mt" title="Rythme mensuel et limite personnalisée"
                subtitle="Barres : opérations libres du mois (hors paiements automatiques et récurrents), en orange quand la limite est dépassée. Lignes : habitude et limite du client.">
                <ResponsiveContainer width="100%" height={280}>
                  <ComposedChart data={t.serieMensuelle.map((m) => ({ ...m, mois: fmtMois(m.mois) }))} margin={{ top: 8, right: 8, left: -14, bottom: 0 }}>
                    <CartesianGrid stroke="#f0edf6" vertical={false} />
                    <XAxis dataKey="mois" tick={axis} tickLine={false} axisLine={false} />
                    <YAxis tick={axis} tickLine={false} axisLine={false} allowDecimals={false} />
                    <Tooltip {...tip} />
                    <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="operationsLibres" name="Opérations libres" radius={[5, 5, 0, 0]} barSize={18}>
                      {t.serieMensuelle.map((m) => <Cell key={m.mois} fill={m.depasse ? '#cf8a1c' : '#6b56c6'} />)}
                    </Bar>
                    <Line dataKey="habitude" name="Habitude" stroke="#3d7cc9" strokeWidth={2} dot={false} type="stepAfter" />
                    <Line dataKey="limite" name="Limite personnalisée" stroke="#d3455e" strokeWidth={2} strokeDasharray="5 4" dot={false} type="stepAfter" />
                  </ComposedChart>
                </ResponsiveContainer>
              </Card>

              <Card className="mt" title={`Les ${jours} derniers jours`} subtitle="Débits et crédits par jour. Les jours avec une opération en alerte sont marqués par la couleur du niveau.">
                <ResponsiveContainer width="100%" height={240}>
                  <ComposedChart data={t.serieJournaliere.map((d) => ({ ...d, jour: fmtShortDay(d.jour) }))} margin={{ top: 8, right: 8, left: 4, bottom: 0 }}>
                    <CartesianGrid stroke="#f0edf6" vertical={false} />
                    <XAxis dataKey="jour" tick={axis} tickLine={false} axisLine={false} minTickGap={24} />
                    <YAxis tick={axis} tickLine={false} axisLine={false} />
                    <Tooltip {...tip} formatter={(v, n) => [n === 'Opérations' ? v : fmtMoney(v), n]} />
                    <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="credits" name="Crédits" fill="#cfc3f5" barSize={6} />
                    <Bar dataKey="debits" name="Débits" barSize={6}>
                      {t.serieJournaliere.map((d) => <Cell key={d.jour} fill={d.niveauMax !== 'Normale' ? NIVEAU_COULEUR[d.niveauMax] : '#5f5875'} />)}
                    </Bar>
                  </ComposedChart>
                </ResponsiveContainer>
              </Card>

              <div className="grid g-2 mt">
                <Card title="Heures habituelles" subtitle="Nombre d'opérations libres du client à chaque heure (tout l'historique)">
                  <div className="heatmap">
                    {t.heures.map((x) => (
                      <div key={x.heure} title={`${x.heure} h : ${x.operations} opération(s)`}
                        style={{ background: x.operations ? `rgba(107,86,198,${0.12 + 0.88 * (x.operations / maxHeure)})` : '#f1f5f3' }} />
                    ))}
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 4 }} className="small muted"><span>0 h</span><span>6 h</span><span>12 h</span><span>18 h</span><span>23 h</span></div>
                  <p className="small muted" style={{ marginBottom: 0 }}>Une opération loin de ces heures augmente l'écart à l'heure habituelle, une des variables du modèle.</p>
                </Card>
                <Card pad={false} title="Paiements récurrents reconnus" subtitle="Même partenaire, montant à ±10 %, tous les 25 à 35 jours : jamais comptés comme une activité inhabituelle">
                  <div style={{ marginTop: 10 }}>
                    <DataTable rows={t.paiementsRecurrents} pageSize={6} empty="Aucun paiement récurrent détecté."
                      columns={[
                        { key: 'partenaire', label: 'Partenaire', render: (p) => <span className="mono small">{p.partenaire || '—'}</span> },
                        { key: 'type', label: 'Type', render: (p) => <span className="small">{TYPES[p.type] || p.type}</span> },
                        { key: 'occurrences', label: 'Fois', align: 'right' },
                        { key: 'montantMoyen', label: 'Montant moyen', align: 'right', render: (p) => <span className="num">{fmtMoney(p.montantMoyen)}</span> },
                      ]} />
                  </div>
                </Card>
              </div>
              <div className="notice t-info mt"><Repeat size={16} /><span>Les seuils s'adaptent à chaque client : une limite fixe ne viserait que les clients les plus actifs. La limite tient aussi compte de la <b>saisonnalité</b> (même mois l'année précédente), pour ne pas alerter chaque janvier.</span></div>
            </div>
          )}
        </>
      )}
    </>
  )
}
