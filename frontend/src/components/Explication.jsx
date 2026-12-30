import { NIVEAU_COULEUR, fmtMoney, fmtNum } from '../utils/format'
import { RegleCode, parRegles, codesRegles } from './ui'

/** Jauge du score : probabilité de fraude (0 à 100 %), couleur du niveau décidé par le moteur. */
export function ScoreJauge({ score, niveau, motifs, seuil, size = 210 }) {
  const w = size, h = size * 0.62 + 14, cx = w / 2, cy = h - 26, r = size * 0.4
  const pt = (v) => { const a = Math.PI * (1 - v); return [cx + r * Math.cos(a), cy - r * Math.sin(a)] }
  const arc = (a, b) => { const [x1, y1] = pt(a), [x2, y2] = pt(b); return `M ${x1} ${y1} A ${r} ${r} 0 0 1 ${x2} ${y2}` }
  const couleur = NIVEAU_COULEUR[niveau] || '#958faa'
  const pct = Math.round((score || 0) * 100)
  const [nx, ny] = pt(score || 0)
  return (
    <div style={{ textAlign: 'center' }}>
      <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`Score : ${pct} %`} style={{ display: 'block', margin: '0 auto 6px' }}>
        <path d={arc(0, 1)} stroke="#eeeaf6" strokeWidth="16" fill="none" />
        <path d={arc(0, Math.max(score || 0, 0.005))} stroke={couleur} strokeWidth="16" strokeLinecap="round" fill="none" />
        <circle cx={nx} cy={ny} r="7" fill="#fff" stroke={couleur} strokeWidth="3" />
        <text x={cx} y={cy - 16} textAnchor="middle" fontSize={size * 0.17} fontWeight="700" fill="#231d38">{pct} %</text>
        <text x={cx} y={cy + 4} textAnchor="middle" fontSize="11.5" fill="#958faa">probabilité de fraude</text>
      </svg>
      <div style={{ display: 'inline-block', padding: '4px 14px', borderRadius: 999, background: couleur, color: '#fff', fontWeight: 700, fontSize: 13 }}>
        {niveau}
      </div>
      {parRegles(score, niveau, seuil) && codesRegles(motifs) && (
        <div className="small" style={{ marginTop: 10, color: 'var(--text-2)' }}>
          Alerte déclenchée par les règles <b>{codesRegles(motifs)}</b> : le score du modèle reste sous son seuil
          ({Math.round(seuil * 100)} %).
        </div>
      )}
    </div>
  )
}

/** Valeur d'une variable, lisible pour un analyste. */
function valeur(variable, v) {
  if (v === null || v === undefined) return '—'
  if (typeof v === 'boolean') return v ? 'oui' : 'non'
  if (/montant_log|solde_avant_log/.test(variable)) return fmtMoney(Math.sign(v) * (Math.exp(Math.abs(v)) - 1))
  if (/^type_|nuit|compte_vide|nouveau|jamais_vu|aucun_|depasse|sortie_apres|fin_annee|recurrent/.test(variable)) return v ? 'oui' : 'non'
  if (/part_|ratio_/.test(variable)) return /part_/.test(variable) ? `${Math.round(v * 100)} %` : `× ${Number(v).toLocaleString('fr-FR', { maximumFractionDigits: 1 })}`
  if (/debits|recu_|retraits_24h/.test(variable)) return fmtMoney(v)
  return fmtNum(Math.round(v * 10) / 10)
}

/** Explication SHAP : ce qui a poussé le score vers « fraude » (rouge) ou vers « normale » (vert). */
export function ExplicationShap({ explication }) {
  if (!explication) return <div className="muted small">Pas d'explication : l'opération n'est pas en alerte ou n'est pas évaluée.</div>
  const contributions = explication.contributions
  const max = Math.max(...contributions.map((c) => Math.abs(c.contribution)), 0.01)
  return (
    <div>
      {contributions.map((c) => {
        const largeur = (Math.abs(c.contribution) / max) * 50
        return (
          <div className="shap" key={c.variable}>
            <span>{c.libelle}</span>
            <span className="num muted small" style={{ textAlign: 'right' }}>{valeur(c.variable, c.valeur)}</span>
            <div className="axe" title={`Contribution : ${c.contribution > 0 ? '+' : ''}${c.contribution.toFixed(2)}`}>
              <div className="barre" style={{ background: c.contribution > 0 ? 'var(--high)' : 'var(--low)',
                left: c.contribution > 0 ? '50%' : `${50 - largeur}%`, width: `${largeur}%` }} />
            </div>
          </div>
        )
      })}
      <div className="legend" style={{ marginTop: 10 }}>
        <span><i style={{ background: 'var(--high)' }} />pousse vers « fraude »</span>
        <span><i style={{ background: 'var(--low)' }} />pousse vers « normale »</span>
      </div>
    </div>
  )
}

const CONTEXTE = [
  ['habitude_ops_mois', 'Habitude : opérations libres par mois', (v) => fmtNum(v)],
  ['nb_ops_mois', 'Opérations libres ce mois-ci', (v) => fmtNum(v)],
  ['habitude_debits_mois', 'Habitude : débits par mois', fmtMoney],
  ['debits_24h', 'Débits des dernières 24 h', fmtMoney],
  ['ratio_montant_vs_max_6m', 'Montant / plus gros montant du même type (6 mois)', (v) => (v === null ? 'type jamais utilisé' : `× ${Number(v).toLocaleString('fr-FR', { maximumFractionDigits: 1 })}`)],
  ['part_du_solde', 'Part du solde débitée', (v) => `${Math.round((v || 0) * 100)} %`],
  ['beneficiaire_nouveau', 'Nouveau bénéficiaire', (v) => (v ? 'oui' : 'non')],
  ['ecart_heure_habituelle', "Écart à l'heure habituelle", (v) => (v === null ? '—' : `${Number(v).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} h`)],
  ['part_nuit_passee', 'Opérations passées la nuit', (v) => `${Math.round((v || 0) * 100)} %`],
  ['recu_24h', 'Reçu dans les 24 h précédentes', fmtMoney],
]

/** L'opération comparée aux habitudes du client (étude temporelle). */
export function ContexteTemporel({ explication }) {
  if (!explication?.contexte) return null
  const c = explication.contexte
  return (
    <dl className="kv" style={{ gridTemplateColumns: '1fr auto' }}>
      {CONTEXTE.map(([cle, libelle, f]) => (
        <span key={cle} style={{ display: 'contents' }}><dt>{libelle}</dt><dd className="num" style={{ textAlign: 'right' }}>{f(c[cle])}</dd></span>
      ))}
    </dl>
  )
}

/** Liste des règles métier déclenchées, avec leur libellé. */
export function ReglesDeclenchees({ regles }) {
  if (!regles?.length) return <div className="muted small">Aucune règle métier déclenchée : l'alerte vient du modèle seul.</div>
  return regles.map((r) => (
    <div className="regle" key={r.code}><RegleCode code={r.code} /><span>{r.libelle}</span></div>
  ))
}
