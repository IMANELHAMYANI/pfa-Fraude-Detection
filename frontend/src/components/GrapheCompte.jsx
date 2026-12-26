import { useMemo, useState } from 'react'
import { fmtMoney, fmtDay } from '../utils/format'

const W = 900, H = 520

/** Disposition par forces (Fruchterman-Reingold), déterministe pour un même graphe. */
function layout(nodeIds, edges) {
  const n = nodeIds.length
  const idx = new Map(nodeIds.map((id, i) => [id, i]))
  const pos = nodeIds.map((_, i) => {
    const a = (2 * Math.PI * i) / n
    return { x: W / 2 + (W / 3) * Math.cos(a), y: H / 2 + (H / 3) * Math.sin(a) }
  })
  const k = Math.sqrt((W * H) / Math.max(n, 1)) * 0.8
  let temp = W / 8
  for (let it = 0; it < 320; it++) {
    const disp = pos.map(() => ({ x: 0, y: 0 }))
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      let dx = pos[i].x - pos[j].x, dy = pos[i].y - pos[j].y
      const d = Math.max(Math.hypot(dx, dy), 0.01), f = (k * k) / d
      dx /= d; dy /= d
      disp[i].x += dx * f; disp[i].y += dy * f; disp[j].x -= dx * f; disp[j].y -= dy * f
    }
    for (const e of edges) {
      const a = idx.get(e.source), b = idx.get(e.target)
      if (a === b) continue
      let dx = pos[a].x - pos[b].x, dy = pos[a].y - pos[b].y
      const d = Math.max(Math.hypot(dx, dy), 0.01), f = (d * d) / k
      dx /= d; dy /= d
      disp[a].x -= dx * f; disp[a].y -= dy * f; disp[b].x += dx * f; disp[b].y += dy * f
    }
    for (let i = 0; i < n; i++) {
      disp[i].x += (W / 2 - pos[i].x) * 0.9
      disp[i].y += (H / 2 - pos[i].y) * 0.9
      const d = Math.max(Math.hypot(disp[i].x, disp[i].y), 0.01)
      pos[i].x += (disp[i].x / d) * Math.min(d, temp)
      pos[i].y += (disp[i].y / d) * Math.min(d, temp)
    }
    temp *= 0.985
  }
  // recadrage dans la zone visible
  const xs = pos.map((p) => p.x), ys = pos.map((p) => p.y)
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
  const m = 50
  const fit = (v, lo, hi, size) => (hi - lo < 40 ? size / 2 : m + ((v - lo) / (hi - lo)) * (size - 2 * m))
  return pos.map((p) => ({ x: fit(p.x, x0, x1, W), y: fit(p.y, y0, y1, H) }))
}

const COULEURS = { centre: '#231d38', interne: '#6b56c6', externe: '#b3adc4', especes: '#cf8a1c' }
const ROUGE = '#d3455e'

/**
 * Graphe transactionnel renvoyé par l'API (/api/comptes/{numero}/graphe).
 * Nœuds : le compte étudié (centre), les comptes de la banque, les partenaires externes, les retraits d'espèces.
 * Arêtes : flux d'argent agrégés (nombre, total). En rouge : flux contenant une opération en alerte.
 */
const GRIS_ARETE = '#b3adc4'

export default function GrapheCompte({ graphe, height = 500, onSelect }) {
  const [survol, setSurvol] = useState(null)
  const { noeuds, aretes } = useMemo(() => {
    const ids = graphe.noeuds.map((n) => n.id)
    const edges = graphe.aretes.map((a) => ({ ...a, target: a.cible }))
    const pos = layout(ids, edges)
    const degre = Object.fromEntries(ids.map((id) => [id, 0]))
    graphe.aretes.forEach((a) => { degre[a.source]++; degre[a.cible]++ })
    return { noeuds: graphe.noeuds.map((n, i) => ({ ...n, ...pos[i], degre: degre[n.id] })), aretes: graphe.aretes }
  }, [graphe])
  const parId = new Map(noeuds.map((n) => [n.id, n]))
  const nom = (id) => { const n = parId.get(id); return n ? `${n.libelle} (${n.sousLibelle})` : id }
  const totalMax = Math.max(...aretes.map((a) => a.total), 1)
  const rayon = (n) => (n.type === 'centre' ? 15 : n.type === 'especes' ? 7 : 8 + Math.min(n.degre, 6) * 1.3)

  if (!noeuds.length) return <div className="empty">Aucune relation sur cette période avec ces filtres.</div>
  return (
    <div className="graph-wrap" style={{ height }}>
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid meet">
        <defs>
          {[GRIS_ARETE.slice(1), ROUGE.slice(1)].map((c) => (
            <marker key={c} id={`fl-${c}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="11" markerHeight="11" markerUnits="userSpaceOnUse" orient="auto-start-reverse">
              <path d="M0,0 L10,5 L0,10 z" fill={`#${c}`} />
            </marker>
          ))}
        </defs>
        {aretes.map((a) => {
          const s = parId.get(a.source), c = parId.get(a.cible)
          if (!s || !c) return null
          const dx = c.x - s.x, dy = c.y - s.y, d = Math.hypot(dx, dy) || 1
          const ex = c.x - (dx / d) * (rayon(c) + 3), ey = c.y - (dy / d) * (rayon(c) + 3)
          const couleur = a.signalee ? ROUGE : GRIS_ARETE
          return (
            <line key={`${a.source}>${a.cible}`} x1={s.x} y1={s.y} x2={ex} y2={ey} stroke={couleur}
              strokeWidth={1.2 + 4 * (a.total / totalMax)} strokeOpacity={a.signalee ? 0.95 : 0.6}
              markerEnd={`url(#fl-${couleur.slice(1)})`}>
              <title>{`${nom(a.source)} → ${nom(a.cible)}\n${a.nb} opération(s) · ${fmtMoney(a.total)}\ndu ${fmtDay(a.premiere)} au ${fmtDay(a.derniere)}${a.signalee ? '\nContient une opération en alerte' : ''}`}</title>
            </line>
          )
        })}
        {noeuds.map((n) => (
          <g key={n.id} style={{ cursor: n.compte && onSelect ? 'pointer' : 'default' }}
            onClick={() => n.compte && onSelect?.(n.compte)} onMouseEnter={() => setSurvol(n)} onMouseLeave={() => setSurvol(null)}>
            {n.signale && <circle cx={n.x} cy={n.y} r={rayon(n) + 6} fill={ROUGE} opacity="0.15" />}
            <circle cx={n.x} cy={n.y} r={rayon(n)} fill={COULEURS[n.type]} stroke="#fff" strokeWidth="2" />
            {(() => {
              // Près des bords, on aligne le texte vers l'intérieur pour qu'il ne soit pas coupé
              const ancre = n.x > W - 110 ? 'end' : n.x < 110 ? 'start' : 'middle'
              const tx = ancre === 'end' ? n.x + rayon(n) : ancre === 'start' ? n.x - rayon(n) : n.x
              return (
                <text x={tx} y={n.y + rayon(n) + 17} textAnchor={ancre} paintOrder="stroke" stroke="#fff" strokeWidth="4"
                  strokeLinejoin="round">
                  <tspan fontSize={n.type === 'centre' ? 16 : 14.5} fontWeight={n.type === 'especes' ? 500 : 600}
                    fill={n.type === 'especes' ? '#8a5a10' : '#231d38'}>{n.type === 'especes' ? 'Espèces' : n.libelle}</tspan>
                  {n.type !== 'especes' && (
                    <tspan x={tx} dy="16" fontSize="12.5" fill="#6f6889" fontFamily="Consolas, monospace">{n.sousLibelle}</tspan>
                  )}
                </text>
              )
            })()}
          </g>
        ))}
      </svg>
      {survol && (
        <div className="graph-tip" style={{ left: `${(survol.x / W) * 100}%`, top: `${(survol.y / H) * 100}%` }}>
          <b>{survol.libelle}</b><br />
          <span className="mono">{survol.sousLibelle}</span> · {{ centre: 'compte étudié', interne: 'compte de la banque', externe: 'partenaire externe', especes: 'retraits en espèces' }[survol.type]}
          {survol.compte && survol.type !== 'centre' && <><br />Cliquer pour centrer le graphe</>}
        </div>
      )}
    </div>
  )
}

export function LegendeGraphe() {
  return (
    <div className="legend">
      <span><i style={{ background: COULEURS.centre }} />Compte étudié</span>
      <span><i style={{ background: COULEURS.interne }} />Compte de la banque</span>
      <span><i style={{ background: COULEURS.externe }} />Partenaire externe</span>
      <span><i style={{ background: COULEURS.especes }} />Retraits en espèces</span>
      <span><i style={{ background: ROUGE }} />Flux en alerte</span>
      <span>Épaisseur = montant total · flèche = sens de l'argent</span>
    </div>
  )
}
