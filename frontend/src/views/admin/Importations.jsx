import { useRef, useState } from 'react'
import { UploadCloud, FileCheck2, FileX2, Download, Play, BellRing } from 'lucide-react'
import { PageHeader, Card, DataTable, Badge, Loading, NiveauBadge, useToast } from '../../components/ui'
import { useApi } from '../../api/hooks'
import { api } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import { fmtDate, fmtNum, fmtMoney } from '../../utils/format'

const STATUT = { TERMINEE: ['Importée et analysée', 'low'], VERIFIEE: ['Vérifiée', 'primary'], REJETEE: ['Rejetée', 'high'] }
const ORDRE = ['Urgente', 'Investigation', 'Suspecte', 'Normale']

/** Résultat de l'analyse d'un fichier importé : niveaux et dossiers d'alerte créés. */
function Analyse({ analyse }) {
  const dossiers = [...analyse.alertesCreees.map((a) => ({ ...a, nouveau: true })), ...analyse.alertesCompletees]
  return (
    <>
      <div className="divider" />
      <h4 style={{ fontSize: 13, margin: '0 0 8px' }}>Analyse par le moteur de détection</h4>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        {ORDRE.filter((n) => analyse.niveaux[n]).map((n) => (
          <span key={n} style={{ display: 'inline-flex', gap: 6, alignItems: 'center' }}><NiveauBadge niveau={n} /><b className="num">{analyse.niveaux[n]}</b></span>
        ))}
      </div>
      <div className="small muted" style={{ marginTop: 6 }}>
        {fmtNum(analyse.operations)} opération(s) enregistrée(s)
        {analyse.virementsRecusCrees > 0 && `, dont ${analyse.virementsRecusCrees} virement(s) reçu(s) créé(s) chez les bénéficiaires de la banque`}.
      </div>
      {dossiers.length === 0 ? <div className="notice t-low" style={{ marginTop: 10 }}>Aucune alerte : toutes les opérations sont normales.</div> : (
        <div className="notice t-info" style={{ marginTop: 10, flexDirection: 'column', alignItems: 'stretch', gap: 6 }}>
          <span style={{ display: 'flex', gap: 6, alignItems: 'center' }}><BellRing size={15} /><b>Dossiers transmis aux analystes</b></span>
          {dossiers.map((d) => (
            <span key={d.alerte} className="small" style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
              <b className="mono">{d.alerte}</b><NiveauBadge niveau={d.niveau} />
              <span>compte <span className="mono">{d.compte}</span> · {fmtMoney(d.montant)} · {d.operations} opération(s)</span>
              {d.regles && <span className="muted">règles {d.regles.split(',').join(' + ')}</span>}
              {!d.nouveau && <Badge tone="gray" dot={false}>dossier existant complété</Badge>}
            </span>
          ))}
        </div>
      )}
    </>
  )
}

/** Import d'un fichier CSV d'opérations : contrôle qualité, puis analyse complète par le moteur de détection. */
export default function Importations() {
  const { data: historique, reload } = useApi('/api/admin/importations')
  const { reloadRefs } = useAuth()
  const [fichier, setFichier] = useState(null)
  const [resultat, setResultat] = useState(null)
  const [enCours, setEnCours] = useState(null)      // 'verification' | 'import'
  const [survol, setSurvol] = useState(false)
  const [toast, notifier] = useToast()
  const input = useRef(null)

  const envoyer = async (f, url, etape) => {
    setEnCours(etape)
    const form = new FormData()
    form.append('fichier', f)
    try {
      const r = await api(url, { method: 'POST', form })
      setResultat({ nom: f.name, ...r })
      if (etape === 'import' && r.valide) {
        notifier(`${r.analyse.alertesCreees.length} nouveau(x) dossier(s) d'alerte`)
        reloadRefs?.()
      }
      reload()
    } catch (e) { setResultat({ nom: f.name, valide: false, erreurs: [e.message], avertissements: [] }) }
    finally { setEnCours(null) }
  }
  const choisir = (f) => {
    if (!f) return
    setFichier(f); setResultat(null)
    envoyer(f, '/api/admin/importations/verifier', 'verification')
  }
  const importer = () => fichier && envoyer(fichier, '/api/admin/importations', 'import')
  const importe = resultat?.statut === 'TERMINEE'

  return (
    <>
      <PageHeader title="Importations"
        subtitle="Contrôle d'un fichier d'opérations, puis analyse par le moteur : variables, score, règles et dossiers d'alerte."
        actions={<a className="btn" href="/exemple_operations.csv" download><Download size={15} />Fichier d'exemple</a>} />
      <div className="grid g-2">
        <Card title="1. Choisir et vérifier un fichier CSV" subtitle="Colonnes : compte, horodatage, type_operation, montant (et compte_partenaire pour un virement)">
          <div className={`dropzone ${survol ? 'drag' : ''}`} onClick={() => input.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setSurvol(true) }} onDragLeave={() => setSurvol(false)}
            onDrop={(e) => { e.preventDefault(); setSurvol(false); choisir(e.dataTransfer.files[0]) }}>
            <UploadCloud size={30} color="var(--primary)" />
            <div style={{ marginTop: 8, fontWeight: 600 }}>{enCours === 'verification' ? 'Vérification…' : 'Déposez un fichier CSV ici ou cliquez pour le choisir'}</div>
            <div className="small muted">Exemple de ligne : MA00000363,2026-12-28 14:02,VIREMENT_EMIS,32000,MA00011692</div>
            <input ref={input} type="file" accept=".csv" hidden onChange={(e) => { choisir(e.target.files[0]); e.target.value = '' }} />
          </div>
          <div className="small muted" style={{ marginTop: 10 }}>
            Chaque opération doit être postérieure à la dernière opération de son compte. Un débit sur un compte bloqué est refusé.
          </div>
        </Card>
        <Card title="2. Rapport de contrôle et import">
          {!resultat ? <div className="muted">Aucun fichier vérifié pour l'instant.</div> : (
            <>
              <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
                {resultat.valide ? <FileCheck2 color="var(--low)" /> : <FileX2 color="var(--high)" />}
                <b>{resultat.nom}</b>
                <Badge tone={!resultat.valide ? 'high' : importe ? 'low' : 'primary'}>
                  {!resultat.valide ? 'Fichier rejeté' : importe ? 'Importé et analysé' : 'Fichier exploitable'}</Badge>
              </div>
              {resultat.lignes !== undefined && (
                <dl className="kv" style={{ marginTop: 12 }}>
                  <dt>Lignes lues</dt><dd className="num">{fmtNum(resultat.lignes)}</dd>
                  <dt>Lignes acceptées</dt><dd className="num">{fmtNum(resultat.acceptees)}</dd>
                  <dt>Lignes rejetées</dt><dd className="num">{fmtNum(resultat.rejetees)}</dd>
                </dl>
              )}
              {resultat.erreurs?.map((e) => <div key={e} className="notice t-high" style={{ marginTop: 8 }}>{e}</div>)}
              {resultat.avertissements?.map((e) => <div key={e} className="notice t-mid" style={{ marginTop: 8 }}>{e}</div>)}
              {resultat.valide && !importe && (
                <button className="btn btn-primary" style={{ marginTop: 14 }} disabled={!!enCours} onClick={importer}>
                  <Play size={15} />{enCours === 'import' ? 'Analyse en cours…' : `Importer et analyser ${fmtNum(resultat.acceptees)} opération(s)`}
                </button>
              )}
              {importe && resultat.analyse && <Analyse analyse={resultat.analyse} />}
            </>
          )}
        </Card>
      </div>
      <Card className="mt" pad={false} title="Historique des importations">
        <div style={{ marginTop: 12 }}>
          {!historique ? <Loading /> : (
            <DataTable rows={historique} pageSize={10} empty="Aucune importation."
              columns={[
                { key: 'date', label: 'Date', render: (i) => fmtDate(i.date) },
                { key: 'fichier', label: 'Fichier', render: (i) => <span className="mono small">{i.fichier}</span> },
                { key: 'utilisateur', label: 'Par' },
                { key: 'lignes', label: 'Lignes', align: 'right', render: (i) => <span className="num">{fmtNum(i.lignes)}</span> },
                { key: 'acceptees', label: 'Acceptées', align: 'right', render: (i) => <span className="num">{fmtNum(i.acceptees)}</span> },
                { key: 'alertes', label: 'Alertes créées', align: 'right', render: (i) => <span className="num">{i.rapport?.analyse ? i.rapport.analyse.alertesCreees.length : '—'}</span> },
                { key: 'statut', label: 'Statut', render: (i) => <Badge tone={STATUT[i.statut]?.[1]}>{STATUT[i.statut]?.[0] || i.statut}</Badge> },
              ]} />
          )}
        </div>
      </Card>
      {toast}
    </>
  )
}
