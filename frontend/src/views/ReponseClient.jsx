import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { ShieldCheck, Check, X, Loader2, ShieldAlert, PhoneCall } from 'lucide-react'
import { api } from '../api/client'
import { fmtDate, fmtMoney } from '../utils/format'

/**
 * Page ouverte par le client depuis le lien du SMS « Est-ce bien vous ? ».
 * Pas de connexion : le lien signé suffit. Le client ne voit que l'opération concernée.
 */
export default function ReponseClient() {
  const { jeton } = useParams()
  const [vue, setVue] = useState(null)
  const [erreur, setErreur] = useState(null)
  const [envoi, setEnvoi] = useState(null)       // CONFIRME | CONTESTE pendant l'envoi
  const [resultat, setResultat] = useState(null)

  useEffect(() => {
    api(`/api/public/reponse/${jeton}`).then(setVue).catch((e) => setErreur(e.message))
  }, [jeton])

  const repondre = async (reponse) => {
    setEnvoi(reponse); setErreur(null)
    try { await api(`/api/public/reponse/${jeton}`, { method: 'POST', body: { reponse } }); setResultat(reponse) }
    catch (e) { setErreur(e.message) } finally { setEnvoi(null) }
  }

  const fait = resultat || vue?.reponse
  return (
    <div className="rc">
      <header className="rc-head"><div className="brand-logo"><ShieldCheck size={18} /></div><strong>FraudDetection</strong></header>
      <main className="rc-card">
        {!vue && !erreur && <div className="rc-centre"><Loader2 className="spin" size={22} /></div>}

        {!vue && erreur && (
          <div className="rc-centre">
            <ShieldAlert size={30} color="var(--high)" />
            <h1>Lien non valide</h1>
            <p>Ce lien est incomplet ou a été modifié. Si vous avez un doute sur une opération, appelez votre agence.</p>
          </div>
        )}

        {vue && !fait && (
          <>
            <h1>Bonjour {vue.prenom},</h1>
            <p className="rc-intro">Nous avons remarqué une opération inhabituelle sur votre compte. Est-ce bien vous ?</p>
            <div className="rc-op">
              <span>{vue.operation}</span>
              <b>{fmtMoney(vue.montant)}</b>
              <span>{fmtDate(vue.date)}</span>
            </div>
            {erreur && <div className="notice t-high" style={{ marginBottom: 14 }}>{erreur}</div>}
            <div className="rc-actions">
              <button className="rc-btn oui" disabled={!!envoi} onClick={() => repondre('CONFIRME')}>
                {envoi === 'CONFIRME' ? <Loader2 className="spin" size={18} /> : <Check size={18} />}Oui, c'est moi
              </button>
              <button className="rc-btn non" disabled={!!envoi} onClick={() => repondre('CONTESTE')}>
                {envoi === 'CONTESTE' ? <Loader2 className="spin" size={18} /> : <X size={18} />}Non, ce n'est pas moi
              </button>
            </div>
            <p className="rc-note">FraudDetection ne vous demandera jamais votre code secret ni votre mot de passe.</p>
          </>
        )}

        {vue && fait && (
          <div className="rc-centre">
            <div className={`rc-ok ${fait === 'CONTESTE' ? 'non' : ''}`}>{fait === 'CONTESTE' ? <PhoneCall size={24} /> : <Check size={24} />}</div>
            <h1>{fait === 'CONTESTE' ? 'Merci, nous nous en occupons' : 'Merci pour votre confirmation'}</h1>
            <p>{fait === 'CONTESTE'
              ? 'Un analyste de la banque traite votre dossier en priorité et votre agence va vous contacter. Ne communiquez vos codes à personne.'
              : "L'opération est confirmée, vous n'avez rien d'autre à faire."}</p>
            {vue.reponduLe && !resultat && <p className="rc-note">Réponse déjà enregistrée le {fmtDate(vue.reponduLe)}.</p>}
          </div>
        )}
      </main>
    </div>
  )
}
