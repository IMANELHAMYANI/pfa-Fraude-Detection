import { useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, XCircle, Send, Smartphone, Link2, ShieldCheck } from 'lucide-react'
import { PageHeader, Card, DataTable, Badge, Loading, ErrorBox, useToast, NiveauBadge } from '../../components/ui'
import { useApi } from '../../api/hooks'
import { api } from '../../api/client'
import { fmtDate, fmtMoney } from '../../utils/format'

const STATUT_ENVOI = { ACCEPTE: ['Accepté par Infobip', 'low'], ECHEC: ['Échec', 'high'], SIMULE: ['Simulé', 'gray'] }

function Ligne({ ok, children }) {
  return (
    <div style={{ display: 'flex', gap: 10, alignItems: 'flex-start', padding: '7px 0' }}>
      {ok ? <CheckCircle2 size={17} color="var(--low)" style={{ flexShrink: 0, marginTop: 1 }} /> : <XCircle size={17} color="var(--high)" style={{ flexShrink: 0, marginTop: 1 }} />}
      <div>{children}</div>
    </div>
  )
}

/** Administration des SMS réels : configuration, compte de démonstration, SMS de test, derniers envois. */
export default function SmsClients() {
  const { data: d, error, reload } = useApi('/api/admin/sms')
  const [compte, setCompte] = useState('')
  const [enCours, setEnCours] = useState(null)
  const [toast, notifier] = useToast()

  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!d) return <Loading />

  const choisir = async (numero) => {
    setEnCours('compte')
    try { await api('/api/admin/sms/compte-demo', { method: 'PUT', body: { compte: numero || null } }); notifier(numero ? `Compte de démonstration : ${numero}` : 'Compte de démonstration retiré'); setCompte(''); reload() }
    catch (e) { notifier(e.message) } finally { setEnCours(null) }
  }
  const tester = async () => {
    setEnCours('test')
    try {
      const r = await api('/api/admin/sms/test', { method: 'POST' })
      notifier(r.statut === 'ACCEPTE' ? `SMS de test envoyé au ${r.destinataire}` : `Échec : ${r.erreur}`); reload()
    } catch (e) { notifier(e.message) } finally { setEnCours(null) }
  }
  const pret = d.infobip && d.numeroConfigure

  return (
    <>
      <PageHeader title="SMS aux clients"
        subtitle="Les alertes du compte de démonstration partent en vrai SMS vers votre téléphone. Toutes les autres restent simulées : aucun message ne part vers un inconnu." />
      <div className="grid g-2" style={{ alignItems: 'start' }}>
        <Card title="Configuration" subtitle="Lue dans le fichier .env de l'API. La clé n'est jamais affichée.">
          <Ligne ok={d.infobip}><b>Fournisseur Infobip</b><div className="small muted">{d.infobip ? 'INFOBIP_API_KEY et INFOBIP_BASE_URL sont renseignés.' : 'Ajoutez INFOBIP_API_KEY et INFOBIP_BASE_URL dans .env, puis relancez l\'API.'}</div></Ligne>
          <Ligne ok={d.numeroConfigure}><b>Numéro qui reçoit les SMS</b><div className="small muted">{d.numeroConfigure ? d.numeroMasque : 'Ajoutez SMS_NUMERO_DEMO (votre numéro vérifié chez Infobip) dans .env.'}</div></Ligne>
          <Ligne ok={Boolean(d.compteDemo)}><b>Compte de démonstration</b><div className="small muted">{d.compteDemo ? <><span className="mono">{d.compteDemo}</span> ({d.titulaireDemo})</> : 'Choisissez-le ci-contre.'}</div></Ligne>
          <Ligne ok><b>Lien de réponse du client</b><div className="small muted"><Link2 size={12} /> {d.urlPublique}/#/r/… : le téléphone doit être sur le même Wi-Fi que ce PC, et l'interface lancée avec <span className="mono">npm run dev -- --host</span>.</div></Ligne>
          <div className="sms-bar" style={{ marginTop: 12 }}>
            <Smartphone size={16} color="var(--primary)" />
            <span className="small">SMS réels envoyés aujourd'hui : <b>{d.envoyesAujourdhui} / {d.maxParJour}</b></span>
            <button className="btn btn-primary btn-sm" style={{ marginLeft: 'auto' }} disabled={!pret || enCours === 'test'} onClick={tester}>
              <Send size={14} />{enCours === 'test' ? 'Envoi…' : 'Envoyer un SMS de test'}
            </button>
          </div>
        </Card>

        <Card title="Compte de démonstration" subtitle="Ses alertes partent en vrai SMS quand l'analyste clique sur « Envoyer le SMS au client » dans le dossier.">
          <form style={{ display: 'flex', gap: 8, marginBottom: 14 }} onSubmit={(e) => { e.preventDefault(); choisir(compte.trim()) }}>
            <input className="input mono" placeholder="MA00010670" value={compte} onChange={(e) => setCompte(e.target.value)} />
            <button className="btn btn-primary" disabled={!compte.trim() || enCours === 'compte'}>Choisir</button>
            {d.compteDemo && <button type="button" className="btn" onClick={() => choisir(null)}>Retirer</button>}
          </form>
          <div className="small muted" style={{ marginBottom: 8 }}>Suggestions : comptes avec une alerte nouvelle (une Suspecte montre la boucle complète « Est-ce bien vous ? »).</div>
          {d.suggestions.map((s) => (
            <div key={s.alerte} className="regle" style={{ justifyContent: 'space-between' }}>
              <span style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                <NiveauBadge niveau={s.niveau} /><span className="mono">{s.compte}</span>{s.titulaire}<span className="muted small">{fmtMoney(s.montant)} · {s.alerte}</span>
              </span>
              <button className="btn btn-sm" disabled={s.compte === d.compteDemo} onClick={() => choisir(s.compte)}>{s.compte === d.compteDemo ? 'Choisi' : 'Choisir'}</button>
            </div>
          ))}
        </Card>
      </div>

      <Card title="Derniers envois" subtitle="Preuve de chaque envoi : à qui (numéro masqué), quoi, et la réponse du fournisseur." style={{ marginTop: 16 }} pad={false}>
        <DataTable empty="Aucun SMS envoyé pour l'instant." rows={d.envois} columns={[
          { key: 'date', label: 'Date', render: (r) => fmtDate(r.date) },
          { key: 'alerte', label: 'Alerte', render: (r) => r.alerte ? <span className="mono">{r.alerte}</span> : <span className="muted">Test</span> },
          { key: 'destinataire', label: 'Destinataire', render: (r) => <span className="mono small">{r.destinataire}</span> },
          { key: 'texte', label: 'Message', render: (r) => <span className="small">{r.texte}</span> },
          { key: 'statut', label: 'Résultat', render: (r) => <><Badge tone={STATUT_ENVOI[r.statut]?.[1]}>{STATUT_ENVOI[r.statut]?.[0] || r.statut}</Badge>{r.erreur && <div className="small" style={{ color: 'var(--high)', marginTop: 4 }}>{r.erreur}</div>}</> },
          { key: 'par', label: 'Par', render: (r) => r.par || '—' },
        ]} />
      </Card>
      <p className="small muted" style={{ marginTop: 12, display: 'flex', gap: 6, alignItems: 'center' }}><ShieldCheck size={14} />En production, la banque remplacerait Infobip par son propre fournisseur SMS : seule la classe d'envoi change.</p>
      {toast}
    </>
  )
}
