import { useMemo, useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import { ChevronRight, ArrowUpDown, X, CheckCircle2, ArrowRight, AlertTriangle, Loader2 } from 'lucide-react'
import { niveauTone, statutTone, STATUTS, NIVEAU_COULEUR, FAMILLES } from '../utils/format'

export function PageHeader({ title, subtitle, crumbs, actions }) {
  return (
    <div className="page-head">
      <div>
        {crumbs && (
          <div className="crumbs">
            {crumbs.map((c, i) => (
              <span key={i} style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                {c.to ? <Link to={c.to}>{c.label}</Link> : <span>{c.label}</span>}
                {i < crumbs.length - 1 && <ChevronRight size={13} />}
              </span>
            ))}
          </div>
        )}
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {actions && <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>{actions}</div>}
    </div>
  )
}

export function Card({ title, subtitle, actions, children, pad = true, className = '', style }) {
  return (
    <div className={`card ${className}`} style={style}>
      {(title || actions) && (
        <div className="card-head">
          <div>
            {title && <h3>{title}</h3>}
            {subtitle && <div className="sub">{subtitle}</div>}
          </div>
          {actions}
        </div>
      )}
      {pad ? <div className="card-body">{children}</div> : children}
    </div>
  )
}

/** Indicateur clé. Avec `to`, la carte devient un lien vers la liste filtrée correspondante. */
export function KpiCard({ icon: Icon, label, value, delta, deltaClass = 'neutral', tone = 'primary', to, linkLabel = 'Voir' }) {
  const inner = (
    <>
      <div className={`kpi-icon t-${tone}`}><Icon size={20} /></div>
      <div>
        <div className="kpi-label">{label}</div>
        <div className="kpi-value num">{value}</div>
        {delta && <div className={`kpi-delta ${deltaClass}`}>{delta}</div>}
        {to && <div className="kpi-link">{linkLabel}<ArrowRight size={12} /></div>}
      </div>
    </>
  )
  return to ? <Link to={to} className="card kpi">{inner}</Link> : <div className="card kpi">{inner}</div>
}

export const Badge = ({ tone = 'gray', children, dot = true }) => (
  <span className={`badge t-${tone}`}>{dot && <span className="bdot" />}{children}</span>
)
/** Niveau d'alerte du moteur : Urgente, Investigation, Suspecte, Normale. */
export const NiveauBadge = ({ niveau }) => <Badge tone={niveauTone(niveau)}>{niveau}</Badge>
/** Statut d'un dossier (code de l'API : NOUVELLE, EN_COURS, CONFIRMEE, REJETEE). */
export const StatutBadge = ({ statut }) => <Badge tone={statutTone(statut)}>{STATUTS[statut] || statut}</Badge>
/** Code d'une règle métier, coloré selon sa famille (U, S, I). */
export const RegleCode = ({ code, title }) => (
  <span className={`code t-${FAMILLES[code?.[0]]?.tone || 'gray'}`} title={title}>{code}</span>
)
export const Motifs = ({ motifs, regles }) => (
  <span style={{ display: 'inline-flex', gap: 4, flexWrap: 'wrap', minWidth: 96 }}>
    {(motifs || '').split(',').filter(Boolean).map((c) => <RegleCode key={c} code={c} title={regles?.[c]?.libelle} />)}
  </span>
)

/** États de chargement et d'erreur des appels à l'API. */
export function Loading({ label = 'Chargement…', pad = 40 }) {
  return <div className="empty" style={{ padding: pad, display: 'flex', gap: 8, justifyContent: 'center', alignItems: 'center' }}><Loader2 size={16} className="spin" />{label}</div>
}
export function ErrorBox({ error, onRetry }) {
  if (!error) return null
  return (
    <div className="notice t-high" style={{ margin: 16 }}>
      <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 1 }} />
      <span style={{ flex: 1 }}>{error.message}</span>
      {onRetry && <button className="btn btn-sm" onClick={onRetry}>Réessayer</button>}
    </div>
  )
}
/** Pagination côté serveur. */
export function Pager({ page, taille, total, onPage }) {
  const pages = Math.max(1, Math.ceil(total / taille))
  if (total <= taille) return <div className="table-foot"><span>{total} résultat(s)</span></div>
  return (
    <div className="table-foot">
      <span>{(page - 1) * taille + 1}–{Math.min(page * taille, total)} sur {total.toLocaleString('fr-FR')}</span>
      <div style={{ display: 'flex', gap: 6 }}>
        <button className="btn btn-sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>Précédent</button>
        <span style={{ padding: '5px 6px' }}>Page {page} / {pages}</span>
        <button className="btn btn-sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>Suivant</button>
      </div>
    </div>
  )
}

/** Une alerte déclenchée par les règles d'habitude et non par le modèle : son score reste sous le seuil. */
export function parRegles(score, niveau, seuil) {
  return niveau && niveau !== 'Normale' && seuil != null && score != null && score < seuil
}

/** Codes des règles d'un dossier ou d'une opération, lisibles : « S2 + S4 ». */
export const codesRegles = (motifs) => (motifs || '').split(',').filter(Boolean).join(' + ')

/** Probabilité de fraude donnée par le modèle (0 à 1), affichée en pourcentage. Quand l'alerte vient des
 * règles d'habitude (score sous le seuil du modèle), on l'indique au lieu d'afficher un score trompeur. */
export function ScoreBar({ score, niveau, motifs, seuil }) {
  if (score === null || score === undefined) return <span className="muted small">non évaluée</span>
  const color = NIVEAU_COULEUR[niveau] || 'var(--primary)'
  const pct = Math.round(score * 100)
  if (parRegles(score, niveau, seuil) && codesRegles(motifs)) {
    return (
      <span className="par-regles" title={`Alerte déclenchée par les règles ${codesRegles(motifs)} : le score du modèle (${pct} %) reste sous son seuil (${Math.round(seuil * 100)} %).`}>
        Règles {codesRegles(motifs)}
      </span>
    )
  }
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 110 }}>
      <div className="bar-track" style={{ flex: 1 }}><div className="bar-fill" style={{ width: `${Math.max(pct, 2)}%`, background: color }} /></div>
      <b className="num" style={{ width: 34, textAlign: 'right', fontSize: 13 }}>{pct} %</b>
    </div>
  )
}

/**
 * Tableau générique : tri par colonne + pagination.
 * columns: [{ key, label, render?, sortValue?, align? }]
 */
export function DataTable({ columns, rows, onRowClick, pageSize = 10, empty = 'Aucun résultat', initialSort, serveur }) {
  const [sort, setSort] = useState(initialSort || null)
  const [page, setPage] = useState(0)
  useEffect(() => setPage(0), [rows])

  const sorted = useMemo(() => {
    if (!sort) return rows
    const col = columns.find((c) => c.key === sort.key)
    const get = col?.sortValue || ((r) => r[sort.key])
    return [...rows].sort((a, b) => {
      const va = get(a), vb = get(b)
      const cmp = va > vb ? 1 : va < vb ? -1 : 0
      return sort.dir === 'asc' ? cmp : -cmp
    })
  }, [rows, sort, columns])

  const pages = Math.max(1, Math.ceil(sorted.length / pageSize))
  const visible = serveur ? sorted : sorted.slice(page * pageSize, page * pageSize + pageSize)
  const toggle = (key) => setSort((s) => (s?.key === key ? { key, dir: s.dir === 'asc' ? 'desc' : 'asc' } : { key, dir: 'desc' }))

  return (
    <>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              {columns.map((c) => (
                <th key={c.key} className={`${c.sortable === false ? '' : 'sortable'} ${c.align === 'right' ? 'right' : ''}`}
                  onClick={() => c.sortable !== false && toggle(c.key)}>
                  {c.label}{c.sortable !== false && <ArrowUpDown size={11} style={{ marginLeft: 4, verticalAlign: -1, opacity: sort?.key === c.key ? 1 : 0.35 }} />}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visible.map((r, i) => (
              <tr key={r.id || i} className={onRowClick ? 'clickable' : ''} onClick={() => onRowClick?.(r)}>
                {columns.map((c) => (
                  <td key={c.key} className={c.align === 'right' ? 'right' : ''}>{c.render ? c.render(r) : r[c.key]}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 && <div className="empty">{empty}</div>}
      </div>
      {!serveur && rows.length > pageSize && (
        <div className="table-foot">
          <span>{page * pageSize + 1}–{Math.min((page + 1) * pageSize, sorted.length)} sur {sorted.length}</span>
          <div style={{ display: 'flex', gap: 6 }}>
            <button className="btn btn-sm" disabled={page === 0} onClick={() => setPage(page - 1)}>Précédent</button>
            <span style={{ padding: '5px 6px' }}>Page {page + 1} / {pages}</span>
            <button className="btn btn-sm" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>Suivant</button>
          </div>
        </div>
      )}
    </>
  )
}

export function Modal({ title, children, onClose, footer }) {
  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h3 style={{ fontSize: 16 }}>{title}</h3>
          <button className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Fermer"><X size={16} /></button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  )
}

export function useToast() {
  const [msg, setMsg] = useState(null)
  useEffect(() => {
    if (!msg) return
    const t = setTimeout(() => setMsg(null), 2800)
    return () => clearTimeout(t)
  }, [msg])
  const node = msg ? <div className="toast"><CheckCircle2 size={16} color="#4ade80" />{msg}</div> : null
  return [node, setMsg]
}

export const Switch = ({ on, onChange }) => (
  <button type="button" className={`switch ${on ? 'on' : ''}`} onClick={() => onChange(!on)} aria-pressed={on} />
)

export function Tabs({ value, options, onChange }) {
  return (
    <div className="tabs">
      {options.map((o) => (
        <button key={o.value ?? o} className={(o.value ?? o) === value ? 'on' : ''} onClick={() => onChange(o.value ?? o)}>{o.label ?? o}</button>
      ))}
    </div>
  )
}
