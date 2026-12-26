import { useState } from 'react'
import { CheckCircle2, XCircle, Send, Smartphone, Link2, ShieldCheck, Trash2 } from 'lucide-react'
import { PageHeader, Card, DataTable, Badge, Loading, ErrorBox, useToast } from '../../components/ui'
import { useApi } from '../../api/hooks'
import { api } from '../../api/client'
import { fmtDate } from '../../utils/format'

const STATUT_ENVOI = { ACCEPTE: ['Accepté par Infobip', 'low'], ECHEC: ['Échec', 'high'], SIMULE: ['Non envoyé', 'gray'] }

function Ligne({ ok, children }) {
  return (
    <div style={{ display: 'flex', gap: 10, alignItems: 'flex-start', padding: '7px 0' }}>
      {ok ? <CheckCircle2 size={17} color="var(--low)" style={{ flexShrink: 0, marginTop: 1 }} /> : <XCircle size={17} color="var(--high)" style={{ flexShrink: 0, marginTop: 1 }} />}
      <div>{children}</div>
    </div>
  )
}

/** Service SMS : configuration, numéros de téléphone des clients, SMS de test, derniers envois. */
export default function SmsClients() {
  const { data: d, error, reload } = useApi('/api/admin/sms')
  const [compte, setCompte] = useState('')
  const [telephone, setTelephone] = useState('')
  const [telTest, setTelTest] = useState('')
  const [enCours, setEnCours] = useState(null)
  const [toast, notifier] = useToast()

  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!d) return <Loading />

  const enregistrer = async (numeroCompte, tel) => {
    setEnCours('tel')
    try {
      const r = await api('/api/admin/clients/telephone', { method: 'PUT', body: { compte: numeroCompte, telephone: tel || null } })
      notifier(r.telephone ? `${r.client} : ${r.telephone}` : `Numéro retiré pour ${r.client}`)
      setCompte(''); setTelephone(''); reload()
    } catch (e) { notifier(e.message) } finally { setEnCours(null) }
  }
  const tester = async () => {
    setEnCours('test')
    try {
      const r = await api('/api/admin/sms/test', { method: 'POST', body: { telephone: telTest } })
      notifier(r.statut === 'ACCEPTE' ? `SMS de test envoyé au ${r.destinataire}` : `Échec : ${r.erreur}`); reload()
    } catch (e) { notifier(e.message) } finally { setEnCours(null) }
  }

  return (
    <>
      <PageHeader title="SMS aux clients"
        subtitle="Les SMS partent vers le numéro de téléphone du titulaire. Un client sans numéro enregistré ne peut pas être prévenu par SMS." />
      <div className="grid g-2" style={{ alignItems: 'start' }}>
        <Card title="Service SMS" subtitle="Configuration lue dans le fichier .env de l'API. La clé n'est jamais affichée.">
          <Ligne ok={d.infobip}><b>Fournisseur Infobip</b><div className="small muted">{d.infobip ? 'INFOBIP_API_KEY et INFOBIP_BASE_URL sont renseignés.' : 'Ajoutez INFOBIP_API_KEY et INFOBIP_BASE_URL dans .env, puis relancez l\'API.'}</div></Ligne>
          <Ligne ok={d.clients.length > 0}><b>Clients joignables par SMS</b><div className="small muted">{d.clients.length ? `${d.clients.length} client(s) avec un numéro enregistré.` : 'Aucun numéro enregistré : ajoutez-en un ci-contre.'}</div></Ligne>
          <Ligne ok><b>Lien de réponse du client</b><div className="small muted"><Link2 size={12} /> {d.urlPublique}/#/r/… : le téléphone doit être sur le même Wi-Fi que ce PC, et l'interface lancée avec <span className="mono">npm run dev -- --host</span>.</div></Ligne>
          <div className="small muted" style={{ margin: '10px 0 6px' }}>SMS envoyés aujourd'hui : <b>{d.envoyesAujourdhui} / {d.maxParJour}</b> (quota journalier)</div>
          <form className="sms-bar" onSubmit={(e) => { e.preventDefault(); tester() }}>
            <Smartphone size={16} color="var(--primary)" />
            <input className="input" style={{ flex: 1, minWidth: 160 }} placeholder="Numéro pour un SMS de test" value={telTest} onChange={(e) => setTelTest(e.target.value)} />
            <button className="btn btn-primary btn-sm" disabled={!d.infobip || !telTest.trim() || enCours === 'test'}>
              <Send size={14} />{enCours === 'test' ? 'Envoi…' : 'Envoyer un test'}
            </button>
          </form>
        </Card>

        <Card title="Numéros de téléphone des clients" subtitle="Dans une banque, ils viennent du système central. Ici, l'administrateur les saisit.">
          <form style={{ display: 'grid', gridTemplateColumns: '1fr 1fr auto', gap: 8, marginBottom: 14 }}
            onSubmit={(e) => { e.preventDefault(); enregistrer(compte.trim(), telephone.trim()) }}>
            <input className="input mono" placeholder="Compte (MA00010670)" value={compte} onChange={(e) => setCompte(e.target.value)} />
            <input className="input" placeholder="06 12 34 56 78" value={telephone} onChange={(e) => setTelephone(e.target.value)} />
            <button className="btn btn-primary" disabled={!compte.trim() || !telephone.trim() || enCours === 'tel'}>Enregistrer</button>
          </form>
          {d.clients.length === 0 && <div className="muted small">Aucun client n'a encore de numéro.</div>}
          {d.clients.map((c) => (
            <div key={c.id} className="regle" style={{ justifyContent: 'space-between' }}>
              <span style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
                <b>{c.nom}</b><span className="mono small">{c.compte}</span><span className="mono small muted">{c.telephone}</span>
                {c.alertesOuvertes > 0 && <Badge tone="mid">{c.alertesOuvertes} alerte(s) ouverte(s)</Badge>}
              </span>
              <button className="btn btn-sm" title="Retirer le numéro" onClick={() => enregistrer(c.compte, null)}><Trash2 size={14} /></button>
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
      <p className="small muted" style={{ marginTop: 12, display: 'flex', gap: 6, alignItems: 'center' }}><ShieldCheck size={14} />Avec un compte d'essai Infobip, seuls les numéros vérifiés chez Infobip reçoivent les SMS. En production, la banque utilise son propre fournisseur : seule la classe d'envoi change.</p>
      {toast}
    </>
  )
}
