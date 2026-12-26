import { useSearchParams, Link } from 'react-router-dom'
import { Activity } from 'lucide-react'
import { PageHeader, Card, Loading, ErrorBox, Switch, Tabs, NiveauBadge, StatutBadge } from '../../components/ui'
import GrapheCompte, { LegendeGraphe } from '../../components/GrapheCompte'
import { useApi } from '../../api/hooks'
import { useAuth } from '../../context/AuthContext'
import { BarreCompte, Suggestions } from './ChoixCompte'
import { fmtMoney, fmtDate, fmtDay, isoJour } from '../../utils/format'

/** Outil de l'analyste : relations d'un compte, filtrées par période, montant, profondeur, type de flux. */
export default function Graphe() {
  const { refs } = useAuth()
  const [sp, setSp] = useSearchParams()
  const compte = sp.get('compte') || ''
  const ref = refs.dateReference
  const f = {
    profondeur: Number(sp.get('profondeur') || 2),
    debut: sp.get('debut') ?? (ref ? isoJour(ref, -365) : ''),
    fin: sp.get('fin') ?? '',
    montantMin: sp.get('montantMin') || '',
    sansRecurrents: sp.get('sansRecurrents') === '1',
    sansEspeces: sp.get('sansEspeces') === '1',
  }
  const maj = (k, v) => { const n = new URLSearchParams(sp); v === '' || v === null || v === false ? (k === 'debut' ? n.set(k, '') : n.delete(k)) : n.set(k, v === true ? '1' : v); setSp(n, { replace: true }) }
  const { data: g, error, loading, reload } = useApi(compte ? `/api/comptes/${compte}/graphe` : null, {
    profondeur: f.profondeur, debut: f.debut, fin: f.fin, montantMin: f.montantMin || 0,
    sansRecurrents: f.sansRecurrents, sansEspeces: f.sansEspeces,
  })
  const { data: fiche } = useApi(compte ? `/api/comptes/${compte}` : null)

  return (
    <>
      <PageHeader title="Graphe transactionnel" subtitle="Qui envoie de l'argent à qui, et ce que devient cet argent. Cliquez sur un compte de la banque pour centrer le graphe sur lui." />
      <Card>
        <BarreCompte compte={compte} onChoisir={(c) => maj('compte', c)}>
          <div className="field"><label>Profondeur</label><Tabs value={f.profondeur} options={[{ value: 1, label: '1 saut' }, { value: 2, label: '2 sauts' }]} onChange={(v) => maj('profondeur', v)} /></div>
          <div className="field"><label>Du</label><input className="input" type="date" value={f.debut} onChange={(e) => maj('debut', e.target.value)} /></div>
          <div className="field"><label>Au</label><input className="input" type="date" value={f.fin} onChange={(e) => maj('fin', e.target.value)} /></div>
          <div className="field"><label>Montant min. (DH)</label><input className="input" type="number" min="0" style={{ width: 130 }} value={f.montantMin} onChange={(e) => maj('montantMin', e.target.value)} /></div>
          <div className="field"><label>Sans paiements récurrents</label><Switch on={f.sansRecurrents} onChange={(v) => maj('sansRecurrents', v)} /></div>
          <div className="field"><label>Sans retraits d'espèces</label><Switch on={f.sansEspeces} onChange={(v) => maj('sansEspeces', v)} /></div>
        </BarreCompte>
      </Card>

      {!compte ? <Suggestions onChoisir={(c) => maj('compte', c)} /> : (
        <>
          <ErrorBox error={error} onRetry={reload} />
          <div className="grid g-3-2 mt" style={{ gridTemplateColumns: '3fr 1fr' }}>
            <Card title={`Relations de ${g?.noeuds.find((n) => n.type === 'centre')?.libelle || 'ce compte'} (${compte})`} subtitle={g ? `${g.noeuds.length} nœuds · ${g.aretes.length} relations${f.debut ? ` · depuis le ${fmtDay(f.debut)}` : ''}` : ''}
              actions={<Link className="btn btn-sm" to={`/analyste/temporel?compte=${compte}`}><Activity size={14} />Analyse temporelle</Link>}>
              {!g ? !error && <Loading /> : <div className={loading ? 'loading-overlay' : ''}><GrapheCompte graphe={g} onSelect={(c) => maj('compte', c)} /><div style={{ marginTop: 10 }}><LegendeGraphe /></div></div>}
            </Card>
            <div className="stack">
              {fiche && (
                <Card title="Compte">
                  <dl className="kv" style={{ gridTemplateColumns: '100px 1fr' }}>
                    <dt>Titulaire</dt><dd>{fiche.titulaire}</dd>
                    <dt>Agence</dt><dd>{fiche.agenceNom.replace('Agence ', '')}</dd>
                    <dt>Ouvert le</dt><dd>{fmtDay(fiche.ouverture)}</dd>
                    <dt>Solde</dt><dd className="num">{fmtMoney(fiche.solde)}</dd>
                    <dt>Opérations</dt><dd className="num">{fiche.operations.toLocaleString('fr-FR')}</dd>
                    <dt>Carte</dt><dd>{fiche.carte || '—'}</dd>
                  </dl>
                </Card>
              )}
              {g?.resume?.compte && (
                <Card title="Flux sur la période">
                  <dl className="kv" style={{ gridTemplateColumns: '1fr auto' }}>
                    <dt>Bénéficiaires distincts</dt><dd className="num">{g.resume.beneficiaires_distincts}</dd>
                    <dt>Émetteurs distincts</dt><dd className="num">{g.resume.emetteurs_distincts}</dd>
                    <dt>Virements émis</dt><dd className="num">{fmtMoney(g.resume.virements_emis_dh)}</dd>
                    <dt>Virements reçus</dt><dd className="num">{fmtMoney(g.resume.virements_recus_dh)}</dd>
                    <dt>Retraits d'espèces</dt><dd className="num">{fmtMoney(g.resume.retraits_especes_dh)}</dd>
                  </dl>
                </Card>
              )}
              {fiche && (
                <Card title="Alertes du compte">
                  {fiche.alertes.length === 0 ? <div className="muted small">Aucune alerte.</div> : fiche.alertes.slice(0, 6).map((a) => (
                    <Link key={a.id} to={`/analyste/alertes/${a.id}`} className="regle" style={{ color: 'inherit' }}>
                      <span className="mono" style={{ whiteSpace: 'nowrap' }}>{a.id}</span><NiveauBadge niveau={a.niveau} /><StatutBadge statut={a.statut} />
                      <span className="small muted" style={{ marginLeft: 'auto' }}>{fmtDate(a.debut)}</span>
                    </Link>
                  ))}
                </Card>
              )}
            </div>
          </div>
        </>
      )}
    </>
  )
}
