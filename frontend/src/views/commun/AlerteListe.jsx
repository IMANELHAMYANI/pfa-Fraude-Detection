import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { PageHeader, Card, Pager } from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useApi, useDebounced } from '../../api/hooks'
import { AlertesTable } from './TableauDeBord'
import { STATUTS, NIVEAUX, NIVEAU_ACTION } from '../../utils/format'

const TAILLE = 15

/** Liste des dossiers d'alerte, filtrée et paginée par l'API. Le responsable ne voit que son agence. */
export default function AlerteListe({ base }) {
  const { role, refs } = useAuth()
  const [sp, setSp] = useSearchParams()
  const [q, setQ] = useState(sp.get('q') || '')
  const dq = useDebounced(q)
  const filtres = {
    statut: sp.get('statut') || '', niveau: sp.get('niveau') || '', agence: sp.get('agence') || '',
    debut: sp.get('debut') || '', fin: sp.get('fin') || '', tri: sp.get('tri') || 'date',
    mes: sp.get('mes') || '', bloque: sp.get('bloque') || '', reponse: sp.get('reponse') || '',
  }
  const FILTRES_SUIVI = { mes: 'Mes dossiers', bloque: 'Comptes bloqués', reponse: "Le client a répondu « ce n'est pas moi »" }
  const suivis = Object.keys(FILTRES_SUIVI).filter((k) => filtres[k])
  const page = Number(sp.get('page') || 1)
  const maj = (k, v) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); if (k !== 'page') n.delete('page'); setSp(n, { replace: true }) }
  const params = { ...filtres, q: dq, page }
  const { data } = useApi('/api/alertes', { ...params, taille: TAILLE })

  return (
    <>
      <PageHeader title={role.key === 'responsable' ? "Alertes de l'agence" : 'Alertes'}
        subtitle={role.key === 'responsable' ? 'Consultation des dossiers de votre agence (lecture seule)' : 'Dossiers créés par le moteur : une alerte regroupe les opérations suspectes d\'un compte sur 24 h'} />
      <div className="grid g-3" style={{ marginBottom: 16 }}>
        {NIVEAUX.map((n) => (
          <button key={n} className={`card card-pad ${filtres.niveau === n ? 'on' : ''}`} style={{ textAlign: 'left', cursor: 'pointer', borderColor: filtres.niveau === n ? 'var(--primary)' : undefined }}
            onClick={() => maj('niveau', filtres.niveau === n ? '' : n)}>
            <b>{n}</b><div className="small muted">{NIVEAU_ACTION[n]}</div>
          </button>
        ))}
      </div>
      <Card pad={false}>
        <div className="toolbar">
          <input className="input" style={{ minWidth: 220 }} placeholder="N° de dossier (AL-…) ou de compte (MA…)" value={q} onChange={(e) => { setQ(e.target.value); maj('page', '') }} />
          <select className="select" value={filtres.statut} onChange={(e) => maj('statut', e.target.value)}>
            <option value="">Tous les statuts</option>
            <option value="OUVERTE">Ouvertes (nouvelles + en cours)</option>
            {Object.entries(STATUTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <select className="select" value={filtres.niveau} onChange={(e) => maj('niveau', e.target.value)}>
            <option value="">Tous les niveaux</option>
            {NIVEAUX.map((n) => <option key={n}>{n}</option>)}
          </select>
          {role.key !== 'responsable' && (
            <select className="select" value={filtres.agence} onChange={(e) => maj('agence', e.target.value)}>
              <option value="">Toutes les agences</option>
              {Object.values(refs.agences).map((a) => <option key={a.id} value={a.id}>{a.nom.replace('Agence ', '')}</option>)}
            </select>
          )}
          <input className="input" type="date" value={filtres.debut} onChange={(e) => maj('debut', e.target.value)} title="Du" />
          <input className="input" type="date" value={filtres.fin} onChange={(e) => maj('fin', e.target.value)} title="Au" />
          <select className="select" value={filtres.tri} onChange={(e) => maj('tri', e.target.value)}>
            <option value="date">Plus récentes</option><option value="score">Score décroissant</option><option value="montant">Montant décroissant</option>
          </select>
        </div>
        {suivis.length > 0 && (
          <div className="toolbar" style={{ paddingTop: 0 }}>
            {suivis.map((k) => (
              <button key={k} className="chip-filtre" onClick={() => maj(k, '')} title="Retirer ce filtre">{FILTRES_SUIVI[k]} ✕</button>
            ))}
          </div>
        )}
        <AlertesTable base={base} params={params} pageSize={TAILLE} />
        {data && <Pager page={page} taille={TAILLE} total={data.total} onPage={(p) => maj('page', p)} />}
      </Card>
    </>
  )
}
