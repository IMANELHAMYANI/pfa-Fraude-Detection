import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bot, Plus, Send, Sparkles, Database, AlertTriangle } from 'lucide-react'
import { PageHeader, Card, NiveauBadge, StatutBadge, Loading } from '../../components/ui'
import { api } from '../../api/client'
import { useApi } from '../../api/hooks'
import { useAuth } from '../../context/AuthContext'
import { fmtDate, fmtMoney } from '../../utils/format'

const SUGGESTIONS_LLM = {
  analyste: ['Quelles alertes urgentes dois-je traiter en priorité ?', "Explique-moi pourquoi l'alerte AL-004910 est urgente",
    'Quelles sont les habitudes du client du compte MA00001598 ?', 'Résume l\'activité de fraude des 3 derniers mois'],
  responsable: ['Quelles alertes de mon agence sont encore ouvertes ?', 'Résume les alertes de mon agence ce mois-ci',
    'Que signifie la règle S2 ?'],
  admin: ['Le modèle est-il performant ? Explique simplement', 'Quelles agences ont le plus d\'alertes ouvertes ?',
    'Résume les indicateurs des 6 derniers mois'],
}

const SUGGESTIONS = {
  analyste: ["Combien d'alertes urgentes sont nouvelles ?", 'Alertes en investigation ce mois-ci', 'Quelles agences ont le plus d\'alertes ouvertes ?', 'Performances du modèle', 'Quelles sont les règles ?'],
  responsable: ['Alertes ouvertes de mon agence', 'Alertes urgentes de la semaine', 'Quelles sont les règles ?'],
  admin: ['Performances du modèle', 'Quelles sont les règles ?', "Quelles agences ont le plus d'alertes ouvertes ?"],
}

/** Références cliquables jointes à une réponse de l'assistant (alertes, compte, opération). */
function Donnees({ d, base }) {
  if (!d || (base === '/admin' && d.type !== 'agences')) return null   // l'administrateur n'a pas accès aux dossiers
  if ((d.type === 'alertes') && d.lignes?.length) {
    return (
      <div className="refs">
        {d.lignes.map((a) => (
          <Link key={a.alerte_id} className="chip" to={`${base}/alertes/${a.alerte_id}`}>
            <span className="mono">{a.alerte_id}</span> <NiveauBadge niveau={a.niveau} /> <StatutBadge statut={a.statut} />
          </Link>
        ))}
      </div>
    )
  }
  if (d.type === 'alerte') return <div className="refs"><Link className="chip" to={`${base}/alertes/${d.alerte.alerte_id}`}>Ouvrir le dossier {d.alerte.alerte_id}</Link></div>
  if (d.type === 'compte' && base === '/analyste') return <div className="refs"><Link className="chip" to={`/analyste/temporel?compte=${d.compte.numero}`}>Analyse temporelle de {d.compte.numero}</Link><Link className="chip" to={`/analyste/graphe?compte=${d.compte.numero}`}>Graphe</Link></div>
  if (d.type === 'operation' && base === '/analyste') return <div className="refs"><Link className="chip" to={`/analyste/transactions/${d.operation.operation_id}`}>Ouvrir l'opération</Link></div>
  if (d.type === 'agences') return <ul style={{ marginTop: 6 }}>{d.lignes.map((r) => <li key={r.agence_id}>{r.nom} : {r.ouvertes} ouvertes / {r.alertes}</li>)}</ul>
  return null
}

/** D'où vient la réponse : outils consultés par le LLM, ou réponse à base de règles si Groq a échoué. */
function Provenance({ d }) {
  if (!d?.mode) return null
  if (d.erreurLLM) return <div className="provenance warn"><AlertTriangle size={13} />Réponse sans IA : {d.erreurLLM}</div>
  if (d.mode !== 'llm') return null
  return (
    <div className="provenance">
      <Sparkles size={13} />
      {d.outils?.length ? <>A consulté : {[...new Set(d.outils.map((o) => o.libelle))].join(', ')}</> : 'Réponse sans consulter la base'}
    </div>
  )
}

/** Assistant conversationnel : conversations enregistrées, réponses tirées de la base (périmètre de l'utilisateur). */
export default function Assistant({ base }) {
  const { role } = useAuth()
  const { data: convs, reload: rechargerConvs } = useApi('/api/assistant/conversations')
  const { data: statut } = useApi('/api/assistant/statut')
  const llm = statut?.mode === 'llm'
  const [actuelle, setActuelle] = useState(null)
  const [messages, setMessages] = useState([])
  const [texte, setTexte] = useState('')
  const [attente, setAttente] = useState(false)
  const fin = useRef(null)

  useEffect(() => { if (!actuelle && convs?.length) setActuelle(convs[0].id) }, [convs, actuelle])
  useEffect(() => { if (actuelle) api(`/api/assistant/conversations/${actuelle}/messages`).then(setMessages) }, [actuelle])
  useEffect(() => { fin.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, attente])

  const nouvelle = async () => {
    const c = await api('/api/assistant/conversations', { method: 'POST', body: { titre: `Conversation du ${fmtDate(new Date())}` } })
    await rechargerConvs(); setActuelle(c.id)
  }
  const envoyer = async (q) => {
    const question = (q ?? texte).trim()
    if (!question) return
    let cid = actuelle
    if (!cid) { const c = await api('/api/assistant/conversations', { method: 'POST', body: { titre: question.slice(0, 80) } }); cid = c.id; setActuelle(cid); rechargerConvs() }
    setTexte('')
    setMessages((m) => [...m, { id: `tmp-${Date.now()}`, auteur: 'UTILISATEUR', contenu: question }])
    setAttente(true)
    try {
      const r = await api(`/api/assistant/conversations/${cid}/messages`, { method: 'POST', body: { contenu: question } })
      setMessages((m) => [...m, r])
    } finally { setAttente(false) }
  }

  return (
    <>
      <PageHeader title="Assistant IA"
        subtitle={llm
          ? 'Posez vos questions en langage naturel. Le modèle de langage consulte la base avec vos droits, il ne voit que ce que les outils lui renvoient.'
          : 'Posez vos questions en français : alertes, comptes, opérations, règles, performances du modèle. Les réponses viennent de la base, dans la limite de vos droits.'}
        actions={statut && (
          <span className={`mode-ia ${llm ? 'on' : ''}`} title={llm ? `Fournisseur ${statut.fournisseur}, modèle ${statut.modele}` : 'Aucune clé GROQ_API_KEY : assistant à base de règles'}>
            {llm ? <><Sparkles size={14} />LLM {statut.fournisseur} : {statut.modele}</> : <><Database size={14} />Mode règles (sans LLM)</>}
          </span>
        )} />
      <Card pad={false}>
        <div className="chat">
          <div className="chat-list">
            <div style={{ padding: 12 }}><button className="btn btn-primary btn-sm" style={{ width: '100%', justifyContent: 'center' }} onClick={nouvelle}><Plus size={14} />Nouvelle conversation</button></div>
            {!convs && <Loading />}
            {convs?.map((c) => (
              <div key={c.id} className={`chat-item ${c.id === actuelle ? 'on' : ''}`} onClick={() => setActuelle(c.id)}>
                <b>{c.titre}</b><span>{fmtDate(c.date)}</span>
              </div>
            ))}
          </div>
          <div className="chat-main">
            <div className="chat-msgs">
              {messages.length === 0 && (
                <div className="empty"><Bot size={28} /><div style={{ marginTop: 8 }}>Commencez par une question, ou choisissez une suggestion ci-dessous.</div></div>
              )}
              {messages.map((m) => (
                <div key={m.id} className={`msg ${m.auteur === 'UTILISATEUR' ? 'user' : 'bot'}`}>
                  <div style={{ whiteSpace: 'pre-line' }}>{m.contenu}</div>
                  {m.auteur === 'ASSISTANT' && <Donnees d={m.donnees} base={base} />}
                  {m.auteur === 'ASSISTANT' && <Provenance d={m.donnees} />}
                  {m.donnees?.type === 'compte' && m.donnees?.mode !== 'llm' && <div className="small muted" style={{ marginTop: 4 }}>Solde : {fmtMoney(m.donnees.compte.solde)}</div>}
                </div>
              ))}
              {attente && <div className="msg bot typing"><span /><span /><span /></div>}
              <div ref={fin} />
            </div>
            <div className="chips" style={{ padding: '10px 16px 0' }}>
              {(llm ? SUGGESTIONS_LLM : SUGGESTIONS)[role.key].map((s) => <button key={s} className="chip" onClick={() => envoyer(s)}>{s}</button>)}
            </div>
            <form className="chat-input" onSubmit={(e) => { e.preventDefault(); envoyer() }}>
              <input className="input" placeholder={llm ? 'Ex. : « Pourquoi le compte MA00001598 a-t-il été signalé ? »' : 'Ex. : « Montre-moi le compte MA00001234 » ou « l\'alerte AL-005400 »'} value={texte} onChange={(e) => setTexte(e.target.value)} />
              <button className="btn btn-primary" disabled={attente || !texte.trim()}><Send size={15} />Envoyer</button>
            </form>
          </div>
        </div>
      </Card>
    </>
  )
}
