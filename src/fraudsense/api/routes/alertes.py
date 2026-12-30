"""Alertes : liste filtrée, dossier complet, traitement par l'analyste (statut, analyse, historique)."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from fraudsense.api.dependances import base, json_ok, lignes, page
from fraudsense.api.securite import ANALYSTE, ANALYSTE_OU_RESPONSABLE
from fraudsense.api.services.commun import STATUTS, agence_du_perimetre, libelles_regles
from fraudsense.api.services.journal import journaliser
from fraudsense.api.services.canaux import masquer
from fraudsense.api.services.service_notification import ServiceNotification
from fraudsense.db import schema as S

routeur = APIRouter(prefix="/api/alertes", tags=["Alertes"])

COLONNES = """a.alerte_id AS id, a.niveau, a.statut, a.debut, a.fin, a.nb_operations AS "nbOperations",
              a.montant_total AS "montantTotal", a.score_max AS score, a.motifs, a.analyste_id AS analyste,
              a.traitee_le AS "traiteeLe", c.numero AS compte, c.agence_id AS agence, cl.nom_affiche AS client"""
JOINTURE = """FROM alertes a JOIN comptes c USING (compte_id) JOIN clients cl ON cl.client_id = c.titulaire_id"""
PERIMETRE = "(CAST(:perimetre AS text) IS NULL OR c.agence_id = :perimetre)"


@routeur.get("")
def lister(statut: Literal["NOUVELLE", "EN_COURS", "CONFIRMEE", "REJETEE", "OUVERTE"] | None = None,
           niveau: Literal["Urgente", "Investigation", "Suspecte"] | None = None, agence: str | None = None,
           q: str | None = None, debut: str | None = None, fin: str | None = None,
           tri: Literal["date", "score", "montant"] = "date",
           mes: bool = False, bloque: bool = False, reponse: Literal["CONTESTE", "CONFIRME"] | None = None,
           numero: int = Query(1, alias="page", ge=1), taille: int = Query(20, ge=1, le=200),
           u: S.Utilisateur = Depends(ANALYSTE_OU_RESPONSABLE), db: Session = Depends(base)):
    """``mes`` : dossiers pris en charge par l'utilisateur connecté ; ``bloque`` : comptes actuellement bloqués ;
    ``reponse`` : dossiers dont le client a répondu (CONTESTE = « ce n'est pas moi »)."""
    conditions, p = [PERIMETRE], {"perimetre": agence_du_perimetre(u)}
    if mes:
        conditions.append("a.analyste_id = :moi")
        p["moi"] = u.utilisateur_id
    if bloque:
        conditions.append("c.bloque")
    if reponse:
        conditions.append("EXISTS (SELECT 1 FROM notifications n WHERE n.alerte_id = a.alerte_id AND n.reponse = :reponse)")
        p["reponse"] = reponse
    if statut == "OUVERTE":
        conditions.append("a.statut IN ('NOUVELLE', 'EN_COURS')")
    elif statut:
        conditions.append("a.statut = :statut")
        p["statut"] = statut
    if niveau:
        conditions.append("a.niveau = :niveau")
        p["niveau"] = niveau
    if agence:
        conditions.append("c.agence_id = :agence")
        p["agence"] = agence
    if q:
        conditions.append("(a.alerte_id ILIKE :q OR c.numero ILIKE :q)")
        p["q"] = f"%{q.strip()}%"
    if debut:
        conditions.append("a.debut >= CAST(:debut AS date)")
        p["debut"] = debut
    if fin:
        conditions.append("a.debut < CAST(:fin AS date) + 1")
        p["fin"] = fin
    where = "WHERE " + " AND ".join(conditions)
    ordre = {"date": "a.debut DESC", "score": "a.score_max DESC", "montant": "a.montant_total DESC"}[tri]
    total = db.execute(text(f"SELECT count(*) {JOINTURE} {where}"), p).scalar()
    items = lignes(db.execute(text(f"SELECT {COLONNES} {JOINTURE} {where} ORDER BY {ordre} LIMIT :l OFFSET :d"),
                              p | {"l": taille, "d": (numero - 1) * taille}))
    return page(total, numero, taille, items)


def _alerte(db: Session, u: S.Utilisateur, alerte_id: str) -> S.Alerte:
    a = db.get(S.Alerte, alerte_id)
    perimetre = agence_du_perimetre(u)
    if not a or (perimetre and db.get(S.Compte, a.compte_id).agence_id != perimetre):
        raise HTTPException(404, "Alerte introuvable ou hors de votre périmètre")
    return a


@routeur.get("/{alerte_id}")
def dossier(alerte_id: str, u: S.Utilisateur = Depends(ANALYSTE_OU_RESPONSABLE), db: Session = Depends(base)):
    _alerte(db, u, alerte_id)
    v = json_ok(dict(db.execute(text(f"SELECT {COLONNES} {JOINTURE} WHERE a.alerte_id = :a"),
                                {"a": alerte_id}).mappings().one()))
    regles = libelles_regles(db)
    v["regles"] = [{"code": c, **regles[c]} for c in (v["motifs"] or "").split(",") if c in regles]
    v["operations"] = lignes(db.execute(text("""
        SELECT o.operation_id AS id, o.horodatage AS date, o.type_operation AS type, o.canal, o.sens, o.montant,
               o.solde_avant AS "soldeAvant", o.solde_apres AS "soldeApres", o.compte_partenaire AS partenaire,
               p.score, p.niveau, p.motifs, p.explication
        FROM alerte_operations ao JOIN operations o USING (operation_id) LEFT JOIN predictions p USING (operation_id)
        WHERE ao.alerte_id = :a ORDER BY o.horodatage"""), {"a": alerte_id}))
    v["historique"] = lignes(db.execute(text("""
        SELECT h.horodatage AS date, h.statut_avant AS "statutAvant", h.statut_apres AS "statutApres", h.origine,
               h.commentaire, u.nom AS auteur
        FROM historique_alertes h LEFT JOIN utilisateurs u USING (utilisateur_id)
        WHERE h.alerte_id = :a ORDER BY h.horodatage, h.historique_id"""), {"a": alerte_id}))
    v["analyses"] = lignes(db.execute(text("""
        SELECT an.decision, an.commentaire, an.commencee_le AS "commenceeLe", an.terminee_le AS "termineeLe",
               u.nom AS analyste
        FROM analyses_fraude an JOIN utilisateurs u ON u.utilisateur_id = an.analyste_id
        WHERE an.alerte_id = :a ORDER BY an.commencee_le"""), {"a": alerte_id}))
    v["notifications"] = lignes(db.execute(text("""
        SELECT notification_id AS id, type, canal, message, envoyee_le AS "envoyeeLe", reponse,
               repondue_le AS "reponduLe"
        FROM notifications WHERE alerte_id = :a ORDER BY envoyee_le"""), {"a": alerte_id}))
    envois = lignes(db.execute(text("""
        SELECT e.notification_id AS notification, e.fournisseur, e.destinataire, e.statut, e.erreur,
               e.envoye_le AS "envoyeLe"
        FROM envois_messages e JOIN notifications n USING (notification_id)
        WHERE n.alerte_id = :a ORDER BY e.envoye_le"""), {"a": alerte_id}))
    for n in v["notifications"]:
        n["envois"] = [e for e in envois if e["notification"] == n["id"]]
    service = ServiceNotification(db)
    alerte = db.get(S.Alerte, alerte_id)
    possible, raison = service.sms_possible(alerte)
    v["sms"] = {"possible": possible, "raison": raison, "telephone": masquer(service.telephone(alerte))
                if service.telephone(alerte) else None}
    compte = db.get(S.Compte, alerte.compte_id)
    bloqueur = db.get(S.Utilisateur, compte.bloque_par) if compte.bloque_par else None
    v["blocage"] = {"bloque": bool(compte.bloque), "le": compte.bloque_le, "motif": compte.motif_blocage,
                    "par": bloqueur.nom if bloqueur else None}
    v["statutLibelle"] = STATUTS[v["statut"]]
    v["lectureSeule"] = u.role != "ANALYSTE"
    return json_ok(v)


class Blocage(BaseModel):
    motif: str | None = Field(None, max_length=200)


def _changer_blocage(alerte_id: str, bloquer: bool, corps: Blocage, u: S.Utilisateur, db: Session):
    a = _alerte(db, u, alerte_id)
    c = db.get(S.Compte, a.compte_id)
    if bool(c.bloque) == bloquer:
        raise HTTPException(409, "Le compte est déjà bloqué." if bloquer else "Le compte n'est pas bloqué.")
    if bloquer and a.statut not in ("NOUVELLE", "EN_COURS"):
        raise HTTPException(409, "Le dossier est clôturé : le blocage se décide pendant le traitement.")
    maintenant = datetime.now()
    motif = (corps.motif or "").strip() or None
    c.bloque, c.bloque_le, c.bloque_par = bloquer, maintenant if bloquer else None, u.utilisateur_id if bloquer else None
    c.motif_blocage = (motif or f"Blocage décidé sur l'alerte {alerte_id}") if bloquer else None
    action = "Carte et opérations sortantes bloquées" if bloquer else "Compte débloqué"
    db.add(S.HistoriqueAlerte(alerte_id=alerte_id, statut_avant=a.statut, statut_apres=a.statut, origine="ANALYSTE",
                              utilisateur_id=u.utilisateur_id, horodatage=maintenant,
                              commentaire=f"{action} (compte {c.numero})." + (f" Motif : {motif}" if motif else "")))
    journaliser(db, u.utilisateur_id, "BLOCAGE_COMPTE" if bloquer else "DEBLOCAGE_COMPTE", c.numero,
                {"alerte": alerte_id, "motif": motif})
    db.commit()
    return {"bloque": bloquer, "compte": c.numero, "le": c.bloque_le}


@routeur.post("/{alerte_id}/bloquer")
def bloquer(alerte_id: str, corps: Blocage = Blocage(), u: S.Utilisateur = Depends(ANALYSTE),
            db: Session = Depends(base)):
    """Bloque la carte et les opérations sortantes du compte de l'alerte : les débits importés ensuite sont refusés."""
    return _changer_blocage(alerte_id, True, corps, u, db)


@routeur.post("/{alerte_id}/debloquer")
def debloquer(alerte_id: str, corps: Blocage = Blocage(), u: S.Utilisateur = Depends(ANALYSTE),
              db: Session = Depends(base)):
    return _changer_blocage(alerte_id, False, corps, u, db)


@routeur.post("/{alerte_id}/notifier-client")
def notifier_client(alerte_id: str, u: S.Utilisateur = Depends(ANALYSTE), db: Session = Depends(base)):
    """Envoie (ou renvoie) au titulaire, sur son numéro de téléphone, le SMS de l'alerte."""
    a = _alerte(db, u, alerte_id)
    try:
        n, e = ServiceNotification(db).notifier_client(a, u.utilisateur_id)
    except ValueError as err:
        raise HTTPException(409, str(err))
    journaliser(db, u.utilisateur_id, "ENVOI_SMS_CLIENT", alerte_id,
                {"statut": e.statut, "fournisseur": e.fournisseur, "erreur": e.erreur})
    db.commit()
    return {"notification": n.notification_id, "statut": e.statut, "fournisseur": e.fournisseur,
            "destinataire": e.destinataire, "erreur": e.erreur, "texte": e.texte}


class Traitement(BaseModel):
    statut: Literal["EN_COURS", "CONFIRMEE", "REJETEE"] | None = None
    commentaire: str | None = Field(None, max_length=2000)


@routeur.patch("/{alerte_id}")
def traiter(alerte_id: str, corps: Traitement, u: S.Utilisateur = Depends(ANALYSTE), db: Session = Depends(base)):
    """Prendre en charge un dossier, confirmer la fraude ou la rejeter, ou ajouter une observation.
    Chaque changement est tracé (historique, analyse, journal) ; confirmer une fraude informe le client."""
    if not corps.statut and not (corps.commentaire or "").strip():
        raise HTTPException(422, "Indiquer un nouveau statut ou un commentaire")
    a = _alerte(db, u, alerte_id)
    maintenant, avant = datetime.now(), a.statut
    if corps.statut and avant in ("CONFIRMEE", "REJETEE") and corps.statut != avant:
        raise HTTPException(409, "Ce dossier est déjà clôturé")
    nouveau = corps.statut or avant
    a.analyste_id = a.analyste_id or u.utilisateur_id
    db.add(S.HistoriqueAlerte(alerte_id=alerte_id, statut_avant=avant, statut_apres=nouveau, origine="ANALYSTE",
                              utilisateur_id=u.utilisateur_id, horodatage=maintenant,
                              commentaire=(corps.commentaire or "").strip() or None))
    if nouveau in ("CONFIRMEE", "REJETEE") and nouveau != avant:
        a.statut, a.traitee_le = nouveau, maintenant
        debut = db.execute(text("SELECT min(horodatage) FROM historique_alertes WHERE alerte_id = :a "
                                "AND statut_apres = 'EN_COURS'"), {"a": alerte_id}).scalar()
        db.add(S.AnalyseFraude(alerte_id=alerte_id, analyste_id=u.utilisateur_id,
                               decision="FRAUDE_CONFIRMEE" if nouveau == "CONFIRMEE" else "FAUSSE_ALERTE",
                               commentaire=corps.commentaire, commencee_le=debut or maintenant, terminee_le=maintenant))
        ServiceNotification(db).informer_decision(a)
    else:
        a.statut = nouveau
    journaliser(db, u.utilisateur_id, "TRAITEMENT_ALERTE", alerte_id, {"avant": avant, "apres": nouveau})
    db.commit()
    return dossier(alerte_id, u, db)
