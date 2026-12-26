import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { Network, Activity, Play, ShieldCheck, ShieldX, MessageSquarePlus, Smartphone, Lock, ChevronDown, ChevronRight, Send, CheckCircle2, XCircle, CircleDashed } from 'lucide-react'
import { PageHeader, Card, NiveauBadge, StatutBadge, Motifs, Loading, ErrorBox, Modal, useToast, Badge } from '../../components/ui'
import { ScoreJauge, ExplicationShap, ContexteTemporel, ReglesDeclenchees } from '../../components/Explication'
import { useApi } from '../../api/hooks'
import { api } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import { fmtDate, fmtMoney, TYPES, STATUTS, TYPES_NOTIF, REPONSES, NIVEAU_ACTION } from '../../utils/format'

const ORIGINE = { SYSTEME: 'Moteur de détection', ANALYSTE: 'Analyste', CLIENT: 'Client' }
const COULEUR_STATUT = { NOUVELLE: 'var(--primary)', EN_COURS: 'var(--mid)', CONFIRMEE: 'var(--high)', REJETEE: 'var(--text-3)' }

function Operation({ op, ouverte, basculer, regles }) {
  return (
    <>
      <tr className="clickable" onClick={basculer}>
        <td>{ouverte ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</td>
        <td className="mono">{op.id}</td>
        <td>{fmtDate(op.date)}</td>
        <td>{TYPES[op.type] || op.type}</td>
        <td className="right num">{fmtMoney(op.montant)}</td>
        <td className="right num muted">{fmtMoney(op.soldeAvant)}</td>
        <td className="mono small">{op.partenaire || '—'}</td>
        <td><NiveauBadge niveau={op.niveau} /></td>
        <td className="num">{Math.round(op.score * 100)} %</td>
        <td><Motifs motifs={op.motifs} regles={regles} /></td>
      </tr>
      {ouverte && (
        <tr><td colSpan={10} style={{ background: 'var(--surface-2)' }}>
          <div className="grid g-2" style={{ padding: '6px 4px' }}>
            <div><h4 style={{ fontSize: 13, marginBottom: 8 }}>Pourquoi ce score ? (SHAP)</h4><ExplicationShap explication={op.explication} /></div>
            <div><h4 style={{ fontSize: 13, marginBottom: 8 }}>Comparé aux habitudes du client</h4><ContexteTemporel explication={op.explication} /></div>
          </div>
        </td></tr>
      )}
    </>
  )
}

/** Dossier d'alerte : opérations et leurs explications, historique, décisions, notifications au client. */
export default function AlerteDossier({ base }) {
  const { id } = useParams()
  const { role, refs, agenceName } = useAuth()
  const { data: a, error, reload, setData } = useApi(`/api/alertes/${id}`)
  const [ouvertes, setOuvertes] = useState(new Set([0]))
  const [action, setAction] = useState(null)
  const [commentaire, setCommentaire] = useState('')
  const [enCours, setEnCours] = useState(false)
  const [erreur, setErreur] = useState(null)
  const [toast, notifier] = useToast()
  const [envoiSms, setEnvoiSms] = useState(false)

  // Un vrai SMS « Est-ce bien vous ? » attend la réponse du client : on rafraîchit le dossier toutes les 5 s
  // pour voir la réponse arriver en direct pendant la démonstration.
  const attendReponse = a?.notifications?.some((n) => n.type === 'DEMANDE_CONFIRMATION' && !n.reponse
    && n.envois?.some((e) => e.statut === 'ACCEPTE'))
  useEffect(() => {
    if (!attendReponse) return
    const t = setInterval(reload, 5000)
    return () => clearInterval(t)
  }, [attendReponse, reload])

  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!a) return <Loading />
  const analyste = role.key === 'analyste'
  const cloture = ['CONFIRMEE', 'REJETEE'].includes(a.statut)

  const envoyer = async (statut) => {
    setEnCours(true); setErreur(null)
    try {
      setData(await api(`/api/alertes/${id}`, { method: 'PATCH', body: { statut, commentaire: commentaire || null } }))
      notifier(statut ? `Dossier : ${STATUTS[statut]}` : 'Commentaire ajouté')
      setAction(null); setCommentaire('')
    } catch (e) { setErreur(e.message) } finally { setEnCours(false) }
  }
  const envoyerSms = async () => {
    setEnvoiSms(true)
    try {
      const r = await api(`/api/alertes/${id}/notifier-client`, { method: 'POST' })
      notifier(r.statut === 'ACCEPTE' ? `SMS envoyé au ${r.destinataire}` : r.statut === 'SIMULE' ? 'SMS simulé (compte hors démonstration)' : `Échec de l'envoi : ${r.erreur}`)
      reload()
    } catch (e) { notifier(e.message) } finally { setEnvoiSms(false) }
  }
  const reponseClient = async (n, reponse) => {
    try {
      await api(`/api/notifications/${n.id}/reponse`, { method: 'POST', body: { reponse } })
      notifier(reponse === 'CONFIRME' ? 'Le client confirme : fausse alerte' : 'Le client conteste : dossier prioritaire')
      reload()
    } catch (e) { notifier(e.message) }
  }
  const ACTIONS = {
    CONFIRMEE: { titre: 'Confirmer la fraude', bouton: 'Confirmer la fraude', classe: 'btn-danger', aide: 'Le client sera informé par SMS que la fraude est confirmée et que son compte est sécurisé.' },
    REJETEE: { titre: 'Rejeter : fausse alerte', bouton: 'Rejeter l\'alerte', classe: 'btn-primary', aide: 'Le dossier sera clôturé comme fausse alerte.' },
    COMMENTAIRE: { titre: 'Ajouter une observation', bouton: 'Enregistrer', classe: 'btn-primary', aide: 'L\'observation est ajoutée à l\'historique du dossier.' },
  }

  return (
    <>
      <PageHeader title={`Dossier ${a.id}`}
        crumbs={[{ label: 'Alertes', to: `${base}/alertes` }, { label: a.id }]}
        subtitle={`Compte ${a.compte} · ${a.client} · ${agenceName(a.agence)} · ${a.nbOperations} opération(s) du ${fmtDate(a.debut)} au ${fmtDate(a.fin)}`}
        actions={analyste && <>
          <Link className="btn" to={`/analyste/graphe?compte=${a.compte}`}><Network size={15} />Graphe du compte</Link>
          <Link className="btn" to={`/analyste/temporel?compte=${a.compte}`}><Activity size={15} />Analyse temporelle</Link>
        </>} />

      <div className="grid g-3">
        <Card title="Évaluation du moteur">
          <ScoreJauge score={a.score} niveau={a.niveau} />
          <div className="notice t-info" style={{ marginTop: 14 }}><span><b>Action prévue :</b> {NIVEAU_ACTION[a.niveau]}</span></div>
        </Card>
        <Card title="Règles métier déclenchées" subtitle="Sur l'ensemble des opérations du dossier"><ReglesDeclenchees regles={a.regles} /></Card>
        <Card title="Traitement" subtitle={a.lectureSeule ? 'Lecture seule pour votre profil' : 'Décision de l\'analyste'}>
          <dl className="kv">
            <dt>Statut</dt><dd><StatutBadge statut={a.statut} /></dd>
            <dt>Montant total</dt><dd className="num">{fmtMoney(a.montantTotal)}</dd>
            <dt>Analyste</dt><dd>{a.analyste ? refs.users[a.analyste]?.nomComplet : '—'}</dd>
            <dt>Clôturé le</dt><dd>{fmtDate(a.traiteeLe)}</dd>
          </dl>
          {analyste && (
            <div className="dossier-actions" style={{ marginTop: 16 }}>
              {a.statut === 'NOUVELLE' && <button className="btn btn-primary" disabled={enCours} onClick={() => envoyer('EN_COURS')}><Play size={14} />Prendre en charge</button>}
              {!cloture && <button className="btn btn-danger" onClick={() => setAction('CONFIRMEE')}><ShieldX size={14} />Fraude</button>}
              {!cloture && <button className="btn" onClick={() => setAction('REJETEE')}><ShieldCheck size={14} />Fausse alerte</button>}
              <button className="btn" onClick={() => setAction('COMMENTAIRE')}><MessageSquarePlus size={14} />Observation</button>
            </div>
          )}
          {!analyste && <div className="notice t-gray" style={{ marginTop: 14 }}><Lock size={15} /><span>Seuls les analystes traitent les dossiers.</span></div>}
        </Card>
      </div>

      <Card className="mt" pad={false} title="Opérations du dossier" subtitle="Cliquer sur une ligne pour voir l'explication du score et la comparaison aux habitudes du client">
        <div className="table-wrap" style={{ marginTop: 12 }}>
          <table className="table">
            <thead><tr><th /><th>Opération</th><th>Date</th><th>Type</th><th className="right">Montant</th><th className="right">Solde avant</th><th>Partenaire</th><th>Niveau</th><th>Score</th><th>Règles</th></tr></thead>
            <tbody>
              {a.operations.map((op, i) => (
                <Operation key={op.id} op={op} regles={refs.regles} ouverte={ouvertes.has(i)}
                  basculer={() => setOuvertes((s) => { const n = new Set(s); n.has(i) ? n.delete(i) : n.add(i); return n })} />
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid g-2 mt">
        <Card title="Historique du dossier" subtitle="Chaque changement de statut : qui, quand, pourquoi">
          <ul className="timeline">
            {a.historique.map((h, i) => (
              <li key={i}>
                <span className="tdot" style={{ background: COULEUR_STATUT[h.statutApres] }} />
                <div><b>{!h.statutAvant ? STATUTS[h.statutApres] : h.statutAvant === h.statutApres ? 'Observation' : `${STATUTS[h.statutAvant]} → ${STATUTS[h.statutApres]}`}</b>
                  {' '}<Badge tone="gray" dot={false}>{ORIGINE[h.origine]}{h.auteur ? ` · ${h.auteur}` : ''}</Badge></div>
                {h.commentaire && <div className="small" style={{ marginTop: 2 }}>{h.commentaire}</div>}
                <div className="tmeta">{fmtDate(h.date)}</div>
              </li>
            ))}
          </ul>
          {a.analyses.length > 0 && (
            <>
              <div className="divider" />
              {a.analyses.map((x, i) => (
                <div key={i} className="small"><b>{x.decision === 'FRAUDE_CONFIRMEE' ? 'Fraude confirmée' : 'Fausse alerte'}</b> par {x.analyste} · analyse du {fmtDate(x.commenceeLe)} au {fmtDate(x.termineeLe)}</div>
              ))}
            </>
          )}
        </Card>
        <Card title="Notifications au client" subtitle={a.niveau === 'Investigation' ? 'Aucune : le titulaire n\'est pas prévenu pendant une investigation' : 'Messages envoyés au titulaire et ses réponses'}>
          {analyste && a.niveau !== 'Investigation' && !cloture && !a.notifications.some((n) => n.reponse) && (
            <div className="sms-bar">
              <Smartphone size={16} color="var(--primary)" />
              <span className="small" style={{ flex: 1, minWidth: 180 }}>
                {a.sms?.reelPossible ? <>Le titulaire recevra un <b>vrai SMS</b> (compte de démonstration).</> : <>SMS simulé. {a.sms?.raison}</>}
              </span>
              <button className="btn btn-primary btn-sm" disabled={envoiSms} onClick={envoyerSms}>
                <Send size={14} />{envoiSms ? 'Envoi…' : a.notifications.some((n) => n.envois?.length) ? 'Renvoyer le SMS au client' : 'Envoyer le SMS au client'}
              </button>
            </div>
          )}
          {a.notifications.length === 0 && <div className="muted small">Aucune notification.</div>}
          {a.notifications.map((n) => (
            <div key={n.id} className="regle" style={{ flexDirection: 'column', gap: 6 }}>
              <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                <Smartphone size={15} color="var(--text-3)" /><b>{TYPES_NOTIF[n.type]}</b><span className="muted small">· {n.canal} · {fmtDate(n.envoyeeLe)}</span>
              </div>
              <div className="small">« {n.message} »</div>
              {n.envois?.map((e, i) => (
                <span key={i} className={`envoi ${e.statut === 'ACCEPTE' ? 'ok' : e.statut === 'ECHEC' ? 'ko' : 'sim'}`}>
                  {e.statut === 'ACCEPTE' ? <CheckCircle2 size={13} /> : e.statut === 'ECHEC' ? <XCircle size={13} /> : <CircleDashed size={13} />}
                  {e.statut === 'ACCEPTE' ? `SMS réel envoyé au ${e.destinataire}` : e.statut === 'ECHEC' ? `Échec de l'envoi : ${e.erreur}` : 'Envoi simulé'} · {fmtDate(e.envoyeLe)}
                </span>
              ))}
              {n.reponse && <Badge tone={n.reponse === 'CONTESTE' ? 'high' : 'low'}>{REPONSES[n.reponse]} le {fmtDate(n.reponduLe)}</Badge>}
              {!n.reponse && n.type === 'DEMANDE_CONFIRMATION' && n.envois?.some((e) => e.statut === 'ACCEPTE') && (
                <Badge tone="mid">En attente de la réponse du client sur son téléphone…</Badge>
              )}
              {!n.reponse && n.type === 'DEMANDE_CONFIRMATION' && (
                analyste ? (
                  <div className="dossier-actions">
                    <span className="small muted">Simuler la réponse du client :</span>
                    <button className="btn btn-sm" onClick={() => reponseClient(n, 'CONFIRME')}>« Oui, c'est moi »</button>
                    <button className="btn btn-sm btn-danger" onClick={() => reponseClient(n, 'CONTESTE')}>« Non, ce n'est pas moi »</button>
                  </div>
                ) : <Badge tone="mid">En attente de la réponse du client</Badge>
              )}
            </div>
          ))}
        </Card>
      </div>

      {action && (
        <Modal title={ACTIONS[action].titre} onClose={() => setAction(null)}
          footer={<><button className="btn" onClick={() => setAction(null)}>Annuler</button>
            <button className={`btn ${ACTIONS[action].classe}`} disabled={enCours || (action === 'COMMENTAIRE' && !commentaire.trim())}
              onClick={() => envoyer(action === 'COMMENTAIRE' ? null : action)}>{ACTIONS[action].bouton}</button></>}>
          <p className="small muted" style={{ marginTop: 0 }}>{ACTIONS[action].aide}</p>
          <textarea className="textarea" placeholder="Justification (enregistrée dans l'historique et l'analyse)" value={commentaire} onChange={(e) => setCommentaire(e.target.value)} />
          {erreur && <div className="notice t-high" style={{ marginTop: 10 }}>{erreur}</div>}
        </Modal>
      )}
      {toast}
    </>
  )
}
