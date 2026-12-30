import { useEffect, useState } from 'react'
import { FlaskConical, Save } from 'lucide-react'
import { PageHeader, Card, Loading, ErrorBox, Switch, RegleCode, Badge, useToast } from '../../components/ui'
import { VBar } from '../../components/charts'
import { useApi } from '../../api/hooks'
import { api } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import { NIVEAU_COULEUR, FAMILLES, fmtPct, fmtDate, fmtNum } from '../../utils/format'

const SEUILS = [
  ['alerte', 'Seuil du modèle', 'Probabilité à partir de laquelle le modèle juge une opération frauduleuse (choisi sur la période de validation).', 0.01],
  ['urgent', 'Seuil d\'urgence', 'Au-delà, un débit passe en Urgente même sans règle de vidage du compte.', 0.01],
  ['investigation', 'Seuil d\'investigation', 'Score minimal pour qu\'une règle « compte relais » (I1, I2) ouvre une investigation.', 0.01],
  ['nb_regles_s', 'Règles « S » à cumuler', 'Nombre de sorties d\'habitudes (S1-S5) qui déclenchent une demande « Est-ce bien vous ? ».', 1],
  ['confirmation', 'Score minimal de confirmation', 'Score minimal pour ce cumul (0 : les habitudes suffisent).', 0.01],
]
const ORDRE = ['Urgente', 'Investigation', 'Suspecte', 'Normale']

/** Modèle en service, règles métier activables, seuils du moteur et simulation « et si ? ». */
export default function Detection() {
  const { reloadRefs } = useAuth()
  const { data: m, error, reload } = useApi('/api/admin/modele')
  const [seuils, setSeuils] = useState(null)
  const [regles, setRegles] = useState(null)
  const [simulation, setSimulation] = useState(null)
  const [calcul, setCalcul] = useState(false)
  const [toast, notifier] = useToast()

  useEffect(() => { if (m) { setSeuils(m.seuils); setRegles(Object.fromEntries(m.regles.map((r) => [r.code, r.active]))) } }, [m])
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!m || !seuils || !regles) return <Loading />
  const v = m.versions.find((x) => x.actif)
  const ev = m.evaluation
  const modifie = JSON.stringify(seuils) !== JSON.stringify(m.seuils) || m.regles.some((r) => r.active !== regles[r.code])

  const simuler = async () => {
    setCalcul(true)
    try { setSimulation(await api('/api/admin/detection/simulation', { method: 'POST', body: { ...seuils, regles: Object.keys(regles).filter((c) => regles[c]) } })) }
    catch (e) { notifier(e.message) } finally { setCalcul(false) }
  }
  const enregistrer = async () => {
    try {
      await api('/api/admin/parametres/seuils', { method: 'PUT', body: seuils })
      await Promise.all(m.regles.filter((r) => r.active !== regles[r.code]).map((r) =>
        api(`/api/admin/regles/${r.code}`, { method: 'PATCH', body: { active: regles[r.code] } })))
      notifier('Paramètres enregistrés : ils s\'appliqueront à la prochaine exécution du moteur')
      reload(); reloadRefs()
    } catch (e) { notifier(e.message) }
  }

  return (
    <>
      <PageHeader title="Modèle, règles et seuils" subtitle="Le moteur hybride combine la probabilité donnée par le modèle et des règles métier lisibles pour choisir le niveau d'alerte."
        actions={<>
          <button className="btn" onClick={simuler} disabled={calcul}><FlaskConical size={15} />{calcul ? 'Calcul…' : 'Simuler (et si ?)'}</button>
          <button className="btn btn-primary" onClick={enregistrer} disabled={!modifie}><Save size={15} />Enregistrer</button>
        </>} />
      <div className="grid g-3">
        <Card title="Modèle en service" subtitle={`${v.algorithme} · version ${v.version} · chargé le ${fmtDate(v.entraine_le)}`}>
          <dl className="kv" style={{ gridTemplateColumns: '1fr auto' }}>
            <dt>Variables utilisées</dt><dd>{v.ensemble}</dd>
            <dt>Nombre de variables</dt><dd className="num">{v.variables.length}</dd>
            <dt>Seuil de décision</dt><dd className="num" title="Choisi sur la période de validation (meilleur F1)">{fmtPct(v.seuil)}</dd>
          </dl>
          <div className="divider" />
          <div className="small muted" style={{ marginBottom: 6 }}>Évaluation sur l'année de test, jamais vue pendant la mise au point</div>
          <dl className="kv" style={{ gridTemplateColumns: '1fr auto' }}>
            {ev && <><dt>Fraudes détectées</dt><dd className="num"><b>{fmtNum(ev.fraudesDetectees)}</b> / {fmtNum(ev.fraudesTest)}</dd></>}
            <dt>PR-AUC</dt><dd className="num">{v.metriques['PR-AUC'].toFixed(3)}</dd>
            <dt>Précision</dt><dd className="num">{fmtPct(v.metriques['précision'])}</dd>
            <dt>Rappel</dt><dd className="num">{fmtPct(v.metriques.rappel)}</dd>
            <dt>Fausses alertes / 10 000</dt><dd className="num">{v.metriques['fausses alertes / 10 000'].toFixed(2)}</dd>
          </dl>
          {ev?.sansEtudeTemporelle != null && (
            <div className="notice t-info" style={{ marginTop: 12, flexDirection: 'column', alignItems: 'stretch', gap: 4 }}>
              <b>Apport de l'étude temporelle</b>
              <span className="small">Le même modèle sans les habitudes du client n'atteint qu'une PR-AUC de <b>{ev.sansEtudeTemporelle.toFixed(2)}</b> ;
                avec les seules habitudes, elle monte à <b>{ev.temporelPur.toFixed(2)}</b>.</span>
            </div>
          )}
        </Card>
        <Card title="Seuils du moteur" subtitle="Modifiez puis simulez avant d'enregistrer">
          {SEUILS.map(([cle, libelle, aide, pas]) => (
            <div className="field" key={cle} title={aide}>
              <label>{libelle}</label>
              <input className="input num" type="number" step={pas} min="0" max={cle === 'nb_regles_s' ? 5 : 1} value={seuils[cle]}
                onChange={(e) => setSeuils({ ...seuils, [cle]: cle === 'nb_regles_s' ? parseInt(e.target.value || '1', 10) : parseFloat(e.target.value || '0') })} />
              <span className="small muted">{aide}</span>
            </div>
          ))}
        </Card>
        <Card title="Règles métier" subtitle="Désactiver une règle la retire du moteur">
          {m.regles.map((r) => (
            <div className="regle" key={r.code}>
              <RegleCode code={r.code} />
              <div style={{ flex: 1 }}><div>{r.libelle}</div><Badge tone={FAMILLES[r.famille].tone} dot={false}>{FAMILLES[r.famille].nom}</Badge></div>
              <Switch on={regles[r.code]} onChange={(on) => setRegles({ ...regles, [r.code]: on })} />
            </div>
          ))}
        </Card>
      </div>
      <Card className="mt" title="Simulation « et si ? »" subtitle="Répartition des 537 469 opérations évaluées entre les niveaux, avec les paramètres actuels et avec les paramètres modifiés. Rien n'est modifié en base.">
        {!simulation ? <div className="muted">Modifiez des seuils ou des règles, puis cliquez sur « Simuler ».</div> : (
          <div className="grid g-2-1">
            <VBar data={ORDRE.filter((n) => n !== 'Normale').map((n) => ({ niveau: n, Actuel: simulation.actuel[n] || 0, Simulé: simulation.simule[n] || 0 }))}
              xKey="niveau" bars={[{ key: 'Actuel', color: '#b3adc4' }, { key: 'Simulé', color: '#6b56c6' }]} height={240} />
            <table className="table">
              <thead><tr><th>Niveau</th><th className="right">Actuel</th><th className="right">Simulé</th><th className="right">Écart</th></tr></thead>
              <tbody>{ORDRE.map((n) => {
                const a = simulation.actuel[n] || 0, s = simulation.simule[n] || 0
                return <tr key={n}><td><i style={{ display: 'inline-block', width: 10, height: 10, borderRadius: 5, background: NIVEAU_COULEUR[n], marginRight: 6 }} />{n}</td>
                  <td className="right num">{fmtNum(a)}</td><td className="right num">{fmtNum(s)}</td>
                  <td className="right num" style={{ color: s > a ? 'var(--high)' : s < a ? 'var(--low)' : undefined }}>{s - a > 0 ? '+' : ''}{fmtNum(s - a)}</td></tr>
              })}</tbody>
            </table>
          </div>
        )}
      </Card>
      {toast}
    </>
  )
}
