import { useRef, useState } from 'react'
import { UploadCloud, FileCheck2, FileX2 } from 'lucide-react'
import { PageHeader, Card, DataTable, Badge, Loading } from '../../components/ui'
import { useApi } from '../../api/hooks'
import { api } from '../../api/client'
import { fmtDate, fmtNum } from '../../utils/format'

const STATUT = { TERMINEE: ['Importée', 'low'], VERIFIEE: ['Vérifiée', 'primary'], REJETEE: ['Rejetée', 'high'] }

/** Contrôle qualité d'un fichier CSV d'opérations avant import, et historique des importations. */
export default function Importations() {
  const { data: historique, reload } = useApi('/api/admin/importations')
  const [resultat, setResultat] = useState(null)
  const [enCours, setEnCours] = useState(false)
  const [survol, setSurvol] = useState(false)
  const input = useRef(null)

  const verifier = async (fichier) => {
    if (!fichier) return
    setEnCours(true); setResultat(null)
    const form = new FormData()
    form.append('fichier', fichier)
    try { setResultat({ nom: fichier.name, ...(await api('/api/admin/importations/verifier', { method: 'POST', form })) }); reload() }
    catch (e) { setResultat({ nom: fichier.name, valide: false, erreurs: [e.message], avertissements: [] }) }
    finally { setEnCours(false) }
  }

  return (
    <>
      <PageHeader title="Importations" subtitle="Vérifiez un fichier d'opérations avant de l'intégrer : format, colonnes, montants, dates, comptes connus, doublons." />
      <div className="grid g-2">
        <Card title="Vérifier un fichier CSV" subtitle="Colonnes requises : compte, horodatage, type_operation, montant">
          <div className={`dropzone ${survol ? 'drag' : ''}`} onClick={() => input.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setSurvol(true) }} onDragLeave={() => setSurvol(false)}
            onDrop={(e) => { e.preventDefault(); setSurvol(false); verifier(e.dataTransfer.files[0]) }}>
            <UploadCloud size={30} color="var(--primary)" />
            <div style={{ marginTop: 8, fontWeight: 600 }}>{enCours ? 'Vérification…' : 'Déposez un fichier CSV ici ou cliquez pour le choisir'}</div>
            <div className="small muted">Exemple de ligne : MA00000576,2022-12-30 10:15,VIREMENT_EMIS,1500</div>
            <input ref={input} type="file" accept=".csv" hidden onChange={(e) => verifier(e.target.files[0])} />
          </div>
        </Card>
        <Card title="Rapport de contrôle">
          {!resultat ? <div className="muted">Aucun fichier vérifié pour l'instant.</div> : (
            <>
              <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
                {resultat.valide ? <FileCheck2 color="var(--low)" /> : <FileX2 color="var(--high)" />}
                <b>{resultat.nom}</b>
                <Badge tone={resultat.valide ? 'low' : 'high'}>{resultat.valide ? 'Fichier exploitable' : 'Fichier rejeté'}</Badge>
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
                { key: 'rejetees', label: 'Rejetées', align: 'right', render: (i) => <span className="num">{fmtNum(i.rejetees)}</span> },
                { key: 'statut', label: 'Statut', render: (i) => <Badge tone={STATUT[i.statut]?.[1]}>{STATUT[i.statut]?.[0] || i.statut}</Badge> },
              ]} />
          )}
        </div>
      </Card>
    </>
  )
}
