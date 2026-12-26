import { useState } from 'react'
import { UserPlus, Pencil, KeyRound } from 'lucide-react'
import { PageHeader, Card, DataTable, Badge, Modal, Loading, ErrorBox, Switch, useToast } from '../../components/ui'
import { useApi } from '../../api/hooks'
import { api } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import { fmtDate, initials } from '../../utils/format'

const VIDE = { nom: '', email: '', role: 'analyste', agence: '', motDePasse: '' }
const ROLES = { admin: 'Administrateur', analyste: 'Analyste', responsable: "Responsable d'agence" }

/** Gestion des utilisateurs : création, rôle, agence d'un responsable, activation, mot de passe. */
export default function Utilisateurs() {
  const { user, refs, agenceName, reloadRefs } = useAuth()
  const { data, error, reload } = useApi('/api/admin/utilisateurs')
  const [edition, setEdition] = useState(null)   // null, ou { ...utilisateur } (id absent = création)
  const [erreur, setErreur] = useState(null)
  const [toast, notifier] = useToast()
  // Demandes « Mot de passe oublié » encore sans nouveau mot de passe défini depuis
  const { data: demandes, reload: reloadDemandes } = useApi('/api/admin/journaux', { action: 'DEMANDE_REINITIALISATION', taille: 100 })
  const { data: modifs, reload: reloadModifs } = useApi('/api/admin/journaux', { action: 'MODIFICATION_UTILISATEUR', taille: 200 })
  const enAttente = (() => {
    if (!demandes || !modifs || !data) return []
    const derniere = {}
    demandes.items.forEach((d) => { if (!derniere[d.ressource] || d.date > derniere[d.ressource].date) derniere[d.ressource] = d })
    return Object.values(derniere).filter((d) => !modifs.items.some((m) => m.ressource === d.ressource && m.details?.motDePasse && m.date > d.date))
      .map((d) => ({ ...d, compte: data.find((u) => u.email.toLowerCase() === d.ressource) })).filter((d) => d.compte)
  })()

  const enregistrer = async () => {
    setErreur(null)
    const e = edition
    try {
      if (e.id) {
        await api(`/api/admin/utilisateurs/${e.id}`, { method: 'PATCH', body: { nom: e.nom, role: e.role, agence: e.role === 'responsable' ? e.agence : null, motDePasse: e.motDePasse || null } })
        notifier('Utilisateur modifié')
      } else {
        await api('/api/admin/utilisateurs', { method: 'POST', body: { ...e, agence: e.role === 'responsable' ? e.agence : null } })
        notifier('Utilisateur créé')
      }
      setEdition(null); reload(); reloadRefs(); reloadDemandes(); reloadModifs()
    } catch (err) { setErreur(err.message) }
  }
  const basculer = async (u) => {
    try { await api(`/api/admin/utilisateurs/${u.id}`, { method: 'PATCH', body: { actif: !u.actif } }); notifier(u.actif ? 'Compte désactivé' : 'Compte réactivé'); reload() }
    catch (err) { notifier(err.message) }
  }

  return (
    <>
      <PageHeader title="Utilisateurs" subtitle="Comptes d'accès à la plateforme. Un responsable d'agence ne voit que les données de son agence."
        actions={<button className="btn btn-primary" onClick={() => { setErreur(null); setEdition({ ...VIDE }) }}><UserPlus size={15} />Nouvel utilisateur</button>} />
      {enAttente.length > 0 && (
        <div className="demandes">
          <div className="demandes-head"><KeyRound size={17} /><b>{enAttente.length === 1 ? '1 demande de nouveau mot de passe' : `${enAttente.length} demandes de nouveau mot de passe`}</b></div>
          {enAttente.map((d) => (
            <div key={d.id} className="demandes-row">
              <div className="avatar">{initials(d.compte.nomComplet)}</div>
              <div style={{ flex: 1 }}><b>{d.compte.nomComplet}</b><div className="small muted">Demande faite le {fmtDate(d.date)} depuis la page de connexion</div></div>
              <button className="btn btn-primary btn-sm" onClick={() => { setErreur(null); setEdition({ ...d.compte, nom: d.compte.nomComplet, motDePasse: '', agence: d.compte.agence || '' }) }}>
                Définir un mot de passe</button>
            </div>
          ))}
        </div>
      )}
      <Card pad={false}>
        <ErrorBox error={error} onRetry={reload} />
        {!data ? !error && <Loading /> : (
          <DataTable rows={data} pageSize={15}
            columns={[
              { key: 'nomComplet', label: 'Utilisateur', render: (u) => (
                <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}><div className="avatar">{initials(u.nomComplet)}</div>
                  <div><b>{u.nomComplet}</b><div className="small muted">{u.email}</div></div></div>) },
              { key: 'roleLibelle', label: 'Rôle', render: (u) => <Badge tone={{ admin: 'high', analyste: 'primary', responsable: 'info' }[u.role]}>{u.roleLibelle}</Badge> },
              { key: 'agence', label: 'Agence', render: (u) => (u.agence ? agenceName(u.agence) : <span className="muted">Toutes</span>) },
              { key: 'derniereConnexion', label: 'Dernière connexion', render: (u) => fmtDate(u.derniereConnexion) },
              { key: 'actif', label: 'Actif', sortable: false, render: (u) => <span onClick={(e) => e.stopPropagation()}><Switch on={u.actif} onChange={() => basculer(u)} /></span> },
              { key: 'actions', label: '', sortable: false, render: (u) => (
                <button className="btn btn-sm" onClick={() => { setErreur(null); setEdition({ ...u, nom: u.nomComplet, motDePasse: '', agence: u.agence || '' }) }}><Pencil size={13} />Modifier</button>) },
            ]} />
        )}
      </Card>
      {edition && (
        <Modal title={edition.id ? `Modifier ${edition.nomComplet}` : 'Nouvel utilisateur'} onClose={() => setEdition(null)}
          footer={<><button className="btn" onClick={() => setEdition(null)}>Annuler</button><button className="btn btn-primary" onClick={enregistrer}>Enregistrer</button></>}>
          <div className="field"><label>Nom complet</label><input className="input" value={edition.nom} onChange={(e) => setEdition({ ...edition, nom: e.target.value })} /></div>
          {!edition.id && <div className="field"><label>E-mail</label><input className="input" type="email" value={edition.email} onChange={(e) => setEdition({ ...edition, email: e.target.value })} /></div>}
          <div className="field"><label>Rôle</label>
            <select className="select" value={edition.role} disabled={edition.id === user.id} onChange={(e) => setEdition({ ...edition, role: e.target.value })}>
              {Object.entries(ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select></div>
          {edition.role === 'responsable' && (
            <div className="field"><label>Agence</label>
              <select className="select" value={edition.agence} onChange={(e) => setEdition({ ...edition, agence: e.target.value })}>
                <option value="">Choisir une agence…</option>
                {Object.values(refs.agences).map((a) => <option key={a.id} value={a.id}>{a.nom} ({a.region})</option>)}
              </select></div>
          )}
          <div className="field"><label>{edition.id ? 'Nouveau mot de passe (facultatif)' : 'Mot de passe (8 caractères minimum)'}</label>
            <input className="input" type="password" value={edition.motDePasse} onChange={(e) => setEdition({ ...edition, motDePasse: e.target.value })} /></div>
          {erreur && <div className="notice t-high">{erreur}</div>}
        </Modal>
      )}
      {toast}
    </>
  )
}
