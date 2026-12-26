import { useState, useEffect } from 'react'
import { Search } from 'lucide-react'
import { Card, NiveauBadge, StatutBadge, Loading } from '../../components/ui'
import { useApi } from '../../api/hooks'
import { fmtDate, fmtMoney } from '../../utils/format'

/** Normalise une saisie (« 1234 », « ma1234 ») en numéro de compte « MA00001234 ». */
export const normaliser = (s) => {
  const chiffres = (s || '').toUpperCase().replace('MA', '').trim()
  return /^\d{1,8}$/.test(chiffres) ? `MA${chiffres.padStart(8, '0')}` : ''
}

/** Barre de choix d'un compte, avec des suggestions : les comptes des dernières alertes urgentes. */
export function BarreCompte({ compte, onChoisir, children }) {
  const [saisie, setSaisie] = useState(compte || '')
  useEffect(() => setSaisie(compte || ''), [compte])
  return (
    <div className="filtres">
      <form className="field" onSubmit={(e) => { e.preventDefault(); const n = normaliser(saisie); if (n) onChoisir(n) }}>
        <label>Compte</label>
        <div style={{ display: 'flex', gap: 6 }}>
          <input className="input mono" style={{ width: 150 }} placeholder="MA00001234" value={saisie} onChange={(e) => setSaisie(e.target.value)} />
          <button className="btn btn-primary"><Search size={14} />Afficher</button>
        </div>
      </form>
      {children}
    </div>
  )
}

export function Suggestions({ onChoisir, titre = 'Choisissez un compte' }) {
  const { data } = useApi('/api/alertes', { niveau: 'Urgente', taille: 8 })
  return (
    <Card className="mt" title={titre} subtitle="Saisissez un numéro de compte, ou partez d'une alerte urgente récente">
      {!data ? <Loading /> : (
        <div className="chips">
          {data.items.map((a) => (
            <button key={a.id} className="chip" onClick={() => onChoisir(a.compte)}>
              <span className="mono">{a.compte}</span> · <NiveauBadge niveau={a.niveau} /> {fmtMoney(a.montantTotal)} · {fmtDate(a.debut)} <StatutBadge statut={a.statut} />
            </button>
          ))}
        </div>
      )}
    </Card>
  )
}
