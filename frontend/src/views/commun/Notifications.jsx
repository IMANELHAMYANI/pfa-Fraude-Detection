import { useSearchParams, useNavigate } from 'react-router-dom'
import { PageHeader, Card, DataTable, NiveauBadge, Badge, Pager, Loading, ErrorBox, useToast } from '../../components/ui'
import { useApi } from '../../api/hooks'
import { api } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import { fmtDate, TYPES_NOTIF, REPONSES } from '../../utils/format'

const TAILLE = 15

/** Notifications envoyées aux clients : alertes urgentes, demandes « Est-ce bien vous ? », décisions. */
export default function Notifications({ base }) {
  const { role, agenceName } = useAuth()
  const navigate = useNavigate()
  const [sp, setSp] = useSearchParams()
  const [toast, notifier] = useToast()
  const type = sp.get('type') || ''
  const reponse = sp.get('reponse') || ''
  const page = Number(sp.get('page') || 1)
  const maj = (k, v) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); if (k !== 'page') n.delete('page'); setSp(n, { replace: true }) }
  const { data, error, reload } = useApi('/api/notifications', { type, reponse, page, taille: TAILLE })
  const analyste = role.key === 'analyste'

  const repondre = async (e, n, r) => {
    e.stopPropagation()
    try { await api(`/api/notifications/${n.id}/reponse`, { method: 'POST', body: { reponse: r } }); notifier('Réponse du client enregistrée'); reload() }
    catch (err) { notifier(err.message) }
  }

  return (
    <>
      <PageHeader title={role.key === 'responsable' ? 'Notifications envoyées' : 'Notifications clients'}
        subtitle="Messages envoyés aux titulaires des comptes. Aucune notification n'est envoyée pendant une investigation, pour ne pas alerter un complice." />
      <Card pad={false}>
        <div className="toolbar">
          <select className="select" value={type} onChange={(e) => maj('type', e.target.value)}>
            <option value="">Tous les types</option>
            {Object.entries(TYPES_NOTIF).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <select className="select" value={reponse} onChange={(e) => maj('reponse', e.target.value)}>
            <option value="">Toutes les réponses</option>
            <option value="EN_ATTENTE">En attente de réponse</option>
            {Object.entries(REPONSES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          {data && <span className="small muted" style={{ marginLeft: 'auto' }}>{data.total.toLocaleString('fr-FR')} notification(s)</span>}
        </div>
        <ErrorBox error={error} onRetry={reload} />
        {!data ? !error && <Loading /> : (
          <>
            <DataTable rows={data.items} serveur pageSize={TAILLE} onRowClick={(n) => navigate(`${base}/alertes/${n.alerte}`)}
              columns={[
                { key: 'envoyeeLe', label: 'Envoyée le', render: (n) => fmtDate(n.envoyeeLe) },
                { key: 'type', label: 'Type', render: (n) => <b className="small">{TYPES_NOTIF[n.type]}</b> },
                { key: 'canal', label: 'Canal' },
                { key: 'client', label: 'Client', render: (n) => <span>{n.client}<div className="mono small muted">{n.compte}</div></span> },
                { key: 'agence', label: 'Agence', render: (n) => <span className="small">{agenceName(n.agence).replace('Agence ', '')}</span> },
                { key: 'alerte', label: 'Dossier', render: (n) => <span className="mono">{n.alerte} <NiveauBadge niveau={n.niveau} /></span> },
                { key: 'reponse', label: 'Réponse du client', render: (n) => (n.reponse
                  ? <Badge tone={n.reponse === 'CONTESTE' ? 'high' : 'low'}>{REPONSES[n.reponse]}</Badge>
                  : n.type === 'DEMANDE_CONFIRMATION'
                    ? (analyste ? <span className="dossier-actions">
                        <button className="btn btn-sm" onClick={(e) => repondre(e, n, 'CONFIRME')}>C'est moi</button>
                        <button className="btn btn-sm btn-danger" onClick={(e) => repondre(e, n, 'CONTESTE')}>Conteste</button>
                      </span> : <Badge tone="mid">En attente</Badge>)
                    : <span className="muted">—</span>) },
              ].map((c) => ({ ...c, sortable: false }))} />
            <Pager page={page} taille={TAILLE} total={data.total} onPage={(p) => maj('page', p)} />
          </>
        )}
      </Card>
      {analyste && <p className="small muted" style={{ marginTop: 10 }}>Les boutons « C'est moi » et « Conteste » simulent la réponse du client depuis son application bancaire (démonstration).</p>}
      {toast}
    </>
  )
}
