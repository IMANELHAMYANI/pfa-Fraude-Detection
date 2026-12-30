/** Mise en forme des nombres, dates et libellés renvoyés par l'API. */

export const fmtMoney = (x) => (x === null || x === undefined ? '—'
  : `${Number(x).toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} DH`)
export const fmtMoneyRond = (x) => `${Number(x || 0).toLocaleString('fr-FR', { maximumFractionDigits: 0 })} DH`
export const fmtNum = (x) => Number(x || 0).toLocaleString('fr-FR')
export const fmtPct = (x, d = 1) => `${(Number(x || 0) * 100).toLocaleString('fr-FR', { maximumFractionDigits: d })} %`
export const fmtCompact = (x) => {
  if (x >= 1e6) return `${(x / 1e6).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} M`
  if (x >= 1e3) return `${(x / 1e3).toLocaleString('fr-FR', { maximumFractionDigits: 0 })} k`
  return fmtNum(x)
}

const pad = (n) => String(n).padStart(2, '0')
export const toDate = (d) => (d instanceof Date ? d : new Date(d))
export const fmtDate = (d) => {
  if (!d) return '—'
  d = toDate(d)
  return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}
export const fmtDay = (d) => { if (!d) return '—'; d = toDate(d); return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()}` }
export const fmtShortDay = (d) => { d = toDate(d); return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}` }
const MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.']
export const fmtMois = (ym) => { const [y, m] = ym.split('-'); return `${MOIS[Number(m) - 1]} ${y.slice(2)}` }
/** Date ISO (AAAA-MM-JJ) décalée de `jours` par rapport à une date de référence. */
export const isoJour = (d, jours = 0) => { const x = toDate(d); x.setDate(x.getDate() + jours); return x.toISOString().slice(0, 10) }

/* --- Niveaux d'alerte du moteur hybride --- */
export const NIVEAUX = ['Urgente', 'Investigation', 'Suspecte']
export const NIVEAU_COULEUR = { Urgente: '#d3455e', Investigation: '#3d7cc9', Suspecte: '#cf8a1c', Normale: '#2f9573', 'Non évaluée': '#958faa' }
export const niveauTone = (n) => ({ Urgente: 'high', Investigation: 'info', Suspecte: 'mid', Normale: 'low' }[n] || 'gray')
export const NIVEAU_ACTION = {
  Urgente: 'SMS d\'urgence au client et blocage du compte recommandés',
  Suspecte: 'Le client reçoit « Est-ce bien vous ? »',
  Investigation: 'Analyste seul : le titulaire n\'est pas prévenu',
  Normale: 'Aucune action',
}

/* --- Statuts d'un dossier d'alerte --- */
export const STATUTS = { NOUVELLE: 'Nouvelle', EN_COURS: "En cours d'analyse", CONFIRMEE: 'Fraude confirmée', REJETEE: 'Rejetée' }
export const statutTone = (s) => ({ NOUVELLE: 'primary', EN_COURS: 'mid', CONFIRMEE: 'high', REJETEE: 'gray' }[s] || 'gray')

/* --- Opérations --- */
export const TYPES = {
  RETRAIT_ESPECES: "Retrait d'espèces", DEPOT_ESPECES: "Dépôt d'espèces", VIREMENT_EMIS: 'Virement émis',
  VIREMENT_RECU: 'Virement reçu', RETRAIT_CARTE: 'Retrait par carte', INTERETS: 'Intérêts',
  FRAIS_BANCAIRES: 'Frais bancaires', REMBOURSEMENT: 'Remboursement',
}
export const CANAUX = { GUICHET: 'Guichet', VIREMENT: 'Virement', CARTE: 'Carte', AUTOMATIQUE: 'Automatique' }
export const FAMILLES = { U: { nom: 'Urgence', tone: 'high' }, S: { nom: 'Sortie des habitudes', tone: 'mid' }, I: { nom: 'Investigation', tone: 'info' } }

/* --- Notifications --- */
export const TYPES_NOTIF = { ALERTE_URGENTE: 'Alerte urgente', DEMANDE_CONFIRMATION: 'Est-ce bien vous ?', INFORMATION_DECISION: 'Décision communiquée' }
export const REPONSES = { CONFIRME: 'Confirmé par le client', CONTESTE: 'Contesté par le client' }

export const initials = (nom) => (nom || '?').split(' ').map((p) => p[0]).slice(0, 2).join('').toUpperCase()
