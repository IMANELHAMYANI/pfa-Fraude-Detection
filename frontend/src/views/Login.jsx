import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { ShieldCheck, Eye, EyeOff, AlertTriangle, ArrowLeft, MailCheck, Info, Loader2 } from 'lucide-react'
import { etaitDansApp, useAuth } from '../context/AuthContext'
import { api } from '../api/client'

/* Exemple illustratif : la journée habituelle d'un client (part de ses opérations à chaque heure)
   et trois opérations du jour, dont une hors de ses habitudes. */
const HABITUDE = [0, 0, 0, 0, 0, 0, .05, .15, .45, .8, 1, .9, .7, .6, .65, .75, .85, .7, .45, .25, .12, .05, 0, 0]
const DU_JOUR = [{ h: 3, alerte: true }, { h: 10 }, { h: 16 }]

function JourneeClient() {
  return (
    <figure className="journee" aria-label="Exemple : une opération à 3 h du matin chez un client qui opère d'habitude entre 9 h et 18 h">
      <div className="journee-head">
        <span>Journée habituelle d'un client</span>
        <span className="journee-legende"><i className="pt" />aujourd'hui</span>
      </div>
      <div className="journee-strip">
        {HABITUDE.map((v, h) => {
          const op = DU_JOUR.find((o) => o.h === h)
          return (
            <div key={h} className="journee-h">
              <div className="journee-ops">{op && <i className={`pt ${op.alerte ? 'pt-alerte' : ''}`} />}</div>
              <div className="journee-cell" style={{ '--v': v }} />
            </div>
          )
        })}
      </div>
      <div className="journee-axe"><span>0 h</span><span>6 h</span><span>12 h</span><span>18 h</span><span>23 h</span></div>
      <figcaption className="journee-alerte">
        <div className="journee-alerte-top"><b>03:12</b><span className="pill-urgente">Urgente</span></div>
        <p>Virement de 15 380 DH vers un bénéficiaire jamais vu, soit tout le solde du compte. Le client est prévenu par SMS et l'opération est bloquée.</p>
      </figcaption>
    </figure>
  )
}

export default function Login() {
  const { login, logout, sessionExpiree, user, role, ready } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [deconnecte, setDeconnecte] = useState(Boolean(location.state?.deconnecte))
  const connexionEnCours = useRef(false)

  // Session encore ouverte en arrivant ici :
  // - retour arrière depuis l'espace → on déconnecte réellement (jeton révoqué par l'API) ;
  // - premier chargement avec « Rester connecté » → on renvoie vers l'espace.
  useEffect(() => {
    if (!ready || !user || connexionEnCours.current) return
    if (etaitDansApp()) logout().then(() => setDeconnecte(true))
    else navigate(role.home, { replace: true })
  }, [ready, user]) // eslint-disable-line react-hooks/exhaustive-deps
  const [mode, setMode] = useState('connexion') // connexion | oubli | envoye
  const [email, setEmail] = useState('')
  const [mdp, setMdp] = useState('')
  const [voir, setVoir] = useState(false)
  const [majuscules, setMajuscules] = useState(false)
  const [rester, setRester] = useState(false)
  const [erreur, setErreur] = useState(null)
  const [enCours, setEnCours] = useState(false)
  const [messageOubli, setMessageOubli] = useState('')

  const connecter = async (e) => {
    e.preventDefault()
    setEnCours(true); setErreur(null)
    connexionEnCours.current = true
    // Pas de « replace » : la page de connexion reste dans l'historique, et y revenir déconnecte.
    try { const accueil = await login(email, mdp, rester); setDeconnecte(false); navigate(accueil) }
    catch (err) { setErreur(err.message); setMdp('') }
    finally { setEnCours(false); connexionEnCours.current = false }
  }
  const demanderReinitialisation = async (e) => {
    e.preventDefault()
    setEnCours(true); setErreur(null)
    try {
      const r = await api('/api/auth/mot-de-passe-oublie', { method: 'POST', body: { email } })
      setMessageOubli(r.message); setMode('envoye')
    } catch (err) { setErreur(err.message) } finally { setEnCours(false) }
  }
  const changerMode = (m) => { setMode(m); setErreur(null) }
  const capsLock = (e) => setMajuscules(e.getModifierState?.('CapsLock') || false)

  return (
    <div className="login">
      <aside className="login-side">
        <div className="login-brand">
          <div className="brand-logo"><ShieldCheck size={19} /></div>
          <strong>FraudDetection</strong>
        </div>
        <div className="login-pitch">
          <h2>Chaque opération est comparée aux habitudes de son propre client.</h2>
          <p>Montants, heures, bénéficiaires, rythme du mois : ce qui est normal pour l'un est suspect pour l'autre. Le moteur décide de l'action et l'analyste voit pourquoi.</p>
          <JourneeClient />
        </div>
        <p className="login-credit">Projet de fin d'année, EMSI 2026-2027. Opérations bancaires réelles (Berka) et fraudes PaySim rejouées.</p>
      </aside>

      <main className="login-main">
        <div className="login-box">
          <div className="login-brand login-brand-mobile">
            <div className="brand-logo"><ShieldCheck size={19} /></div><strong>FraudDetection</strong>
          </div>

          <div className="login-cadre">
          {mode === 'connexion' && (
            <form onSubmit={connecter} noValidate={false}>
              <h1>Connexion</h1>
              <p className="login-sub">Accédez à votre espace avec votre adresse professionnelle.</p>

              {deconnecte && !sessionExpiree && !erreur && (
                <div className="notice t-low login-notice"><Info size={16} /><span>Vous êtes déconnecté. Votre session est fermée sur cet ordinateur.</span></div>
              )}
              {sessionExpiree && !erreur && (
                <div className="notice t-info login-notice"><Info size={16} /><span>Votre session a expiré. Reconnectez-vous pour continuer.</span></div>
              )}
              {erreur && (
                <div className="notice t-high login-notice" role="alert"><AlertTriangle size={16} /><span>{erreur}</span></div>
              )}

              <div className="lfield">
                <label htmlFor="email">Adresse e-mail</label>
                <input id="email" type="email" autoComplete="username" autoFocus placeholder="prenom.nom@banque.ma"
                  value={email} onChange={(e) => setEmail(e.target.value)} required />
              </div>
              <div className="lfield">
                <div className="lfield-top">
                  <label htmlFor="mdp">Mot de passe</label>
                  <button type="button" className="lien" onClick={() => changerMode('oubli')}>Mot de passe oublié ?</button>
                </div>
                <div className="lpass">
                  <input id="mdp" type={voir ? 'text' : 'password'} autoComplete="current-password" value={mdp}
                    onChange={(e) => setMdp(e.target.value)} onKeyUp={capsLock} onKeyDown={capsLock} required />
                  <button type="button" className="lpass-voir" onClick={() => setVoir((v) => !v)}
                    aria-label={voir ? 'Masquer le mot de passe' : 'Afficher le mot de passe'}>
                    {voir ? <EyeOff size={17} /> : <Eye size={17} />}
                  </button>
                </div>
                {majuscules && <div className="lhint"><AlertTriangle size={13} />Majuscules activées</div>}
              </div>

              <label className="lcheck">
                <input type="checkbox" checked={rester} onChange={(e) => setRester(e.target.checked)} />
                <span>Rester connecté sur cet ordinateur</span>
              </label>

              <button className="lbtn" disabled={enCours || !email || !mdp}>
                {enCours ? <><Loader2 size={17} className="spin" />Connexion…</> : 'Se connecter'}
              </button>
            </form>
          )}

          {mode === 'oubli' && (
            <form onSubmit={demanderReinitialisation}>
              <button type="button" className="lien lien-retour" onClick={() => changerMode('connexion')}><ArrowLeft size={15} />Retour à la connexion</button>
              <h1>Mot de passe oublié</h1>
              <p className="login-sub">Indiquez votre adresse professionnelle. L'administrateur de la plateforme recevra votre demande et vous communiquera un nouveau mot de passe.</p>
              {erreur && <div className="notice t-high login-notice" role="alert"><AlertTriangle size={16} /><span>{erreur}</span></div>}
              <div className="lfield">
                <label htmlFor="email-oubli">Adresse e-mail</label>
                <input id="email-oubli" type="email" autoComplete="username" autoFocus placeholder="prenom.nom@banque.ma"
                  value={email} onChange={(e) => setEmail(e.target.value)} required />
              </div>
              <button className="lbtn" disabled={enCours || !email}>
                {enCours ? <><Loader2 size={17} className="spin" />Envoi…</> : 'Envoyer la demande'}
              </button>
            </form>
          )}

          {mode === 'envoye' && (
            <div className="login-ok">
              <div className="login-ok-ico"><MailCheck size={22} /></div>
              <h1>Demande envoyée</h1>
              <p className="login-sub">{messageOubli}</p>
              <button className="lbtn lbtn-ghost" onClick={() => changerMode('connexion')}>Retour à la connexion</button>
            </div>
          )}


          </div>
          <p className="login-legal">Accès réservé au personnel habilité de la banque. Chaque connexion est enregistrée. Les clients ne se connectent pas ici : ils reçoivent les alertes par SMS ou dans leur application.</p>
        </div>
      </main>
    </div>
  )
}
