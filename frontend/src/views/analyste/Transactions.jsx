import { useState } from 'react'
import { useSearchParams, useNavigate } from 'react-router-dom'
import { PageHeader, Card, DataTable, NiveauBadge, ScoreBar, Motifs, Pager, Loading, ErrorBox } from '../../components/ui'
import { useApi, useDebounced } from '../../api/hooks'
import { useAuth } from '../../context/AuthContext'
import { fmtDate, fmtMoney, TYPES, CANAUX } from '../../utils/format'

const TAILLE = 20
const NIVEAUX_FILTRE = ['Urgente', 'Investigation', 'Suspecte', 'Normale', 'Non évaluée']

/** Recherche dans toutes les opérations (1 million), filtrée et paginée par l'API. */
export default function Transactions() {
  const navigate = useNavigate()
  const { refs } = useAuth()
  const [sp, setSp] = useSearchParams()
  const [q, setQ] = useState(sp.get('q') || '')
  const [compte, setCompte] = useState(sp.get('compte') || '')
  const dq = useDebounced(q), dCompte = useDebounced(compte)
  const f = {
    type: sp.get('type') || '', canal: sp.get('canal') || '', niveau: sp.get('niveau') || '',
    debut: sp.get('debut') || '', fin: sp.get('fin') || '', montantMin: sp.get('montantMin') || '', tri: sp.get('tri') || 'date',
  }
  const page = Number(sp.get('page') || 1)
  const maj = (k, v) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); if (k !== 'page') n.delete('page'); setSp(n, { replace: true }) }
  const { data, loading, error, reload } = useApi('/api/transactions', { ...f, q: dq, compte: dCompte, page, taille: TAILLE })

  return (
    <>
      <PageHeader title="Opérations" subtitle="Toutes les opérations des comptes, avec la prédiction du moteur. Les opérations automatiques (intérêts, frais, ordres permanents) ne sont pas évaluées." />
      <Card pad={false}>
        <div className="toolbar">
          <input className="input" placeholder="N° d'opération (B…, F…)" value={q} onChange={(e) => { setQ(e.target.value); maj('page', '') }} />
          <input className="input" placeholder="Compte (MA… ou n°)" value={compte} onChange={(e) => { setCompte(e.target.value); maj('page', '') }} style={{ width: 150 }} />
          <select className="select" value={f.type} onChange={(e) => maj('type', e.target.value)}>
            <option value="">Tous les types</option>{Object.entries(TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <select className="select" value={f.canal} onChange={(e) => maj('canal', e.target.value)}>
            <option value="">Tous les canaux</option>{Object.entries(CANAUX).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <select className="select" value={f.niveau} onChange={(e) => maj('niveau', e.target.value)}>
            <option value="">Tous les niveaux</option>{NIVEAUX_FILTRE.map((n) => <option key={n}>{n}</option>)}
          </select>
          <input className="input" type="date" value={f.debut} onChange={(e) => maj('debut', e.target.value)} title="Du" />
          <input className="input" type="date" value={f.fin} onChange={(e) => maj('fin', e.target.value)} title="Au" />
          <input className="input" type="number" min="0" placeholder="Montant min. (DH)" value={f.montantMin} onChange={(e) => maj('montantMin', e.target.value)} style={{ width: 150 }} />
          <select className="select" value={f.tri} onChange={(e) => maj('tri', e.target.value)}>
            <option value="date">Plus récentes</option><option value="score">Score décroissant</option><option value="montant">Montant décroissant</option>
          </select>
        </div>
        <ErrorBox error={error} onRetry={reload} />
        {!data ? !error && <Loading /> : (
          <div className={loading ? 'loading-overlay' : ''}>
            <DataTable rows={data.items} serveur pageSize={TAILLE} onRowClick={(t) => navigate(`/analyste/transactions/${t.id}`)} empty="Aucune opération ne correspond aux filtres."
              columns={[
                { key: 'id', label: 'Opération', render: (t) => <b className="mono">{t.id}</b> },
                { key: 'date', label: 'Date', render: (t) => fmtDate(t.date) },
                { key: 'compte', label: 'Compte', render: (t) => <span className="mono">{t.compte}</span> },
                { key: 'type', label: 'Type', render: (t) => <span className="small">{TYPES[t.type] || t.type}{t.recurrent && <span className="muted"> · récurrent</span>}</span> },
                { key: 'montant', label: 'Montant', align: 'right', render: (t) => <span className="num" style={{ color: t.sens === 'CREDIT' ? 'var(--low)' : undefined }}>{t.sens === 'CREDIT' ? '+' : '−'}{fmtMoney(t.montant)}</span> },
                { key: 'soldeApres', label: 'Solde après', align: 'right', render: (t) => <span className="num muted">{fmtMoney(t.soldeApres)}</span> },
                { key: 'score', label: 'Score', render: (t) => <ScoreBar score={t.score} niveau={t.niveau} motifs={t.motifs} seuil={refs.seuilModele} /> },
                { key: 'niveau', label: 'Niveau', render: (t) => (t.niveau === 'Non évaluée' ? <span className="muted small">automatique</span> : <NiveauBadge niveau={t.niveau} />) },
                { key: 'motifs', label: 'Règles', render: (t) => <Motifs motifs={t.motifs} regles={refs.regles} /> },
              ].map((c) => ({ ...c, sortable: false }))} />
            <Pager page={page} taille={TAILLE} total={data.total} onPage={(p) => maj('page', p)} />
          </div>
        )}
      </Card>
    </>
  )
}
