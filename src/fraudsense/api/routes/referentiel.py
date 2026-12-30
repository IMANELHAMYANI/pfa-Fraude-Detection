"""Référentiel : agences, annuaire des utilisateurs, règles, état du système."""
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from fraudsense.api.dependances import base, lignes
from fraudsense.api.securite import TOUS, vue_utilisateur
from fraudsense.api.services.commun import STATUTS, TYPES_OPERATION, date_reference
from fraudsense.db import schema as S

routeur = APIRouter(prefix="/api", tags=["Référentiel"])


@routeur.get("/sante", tags=["Système"])
def sante(db: Session = Depends(base)):
    n = db.execute(text("SELECT (SELECT count(*) FROM operations), (SELECT count(*) FROM alertes)")).one()
    seuils = db.get(S.Parametre, "seuils_moteur")
    return {"statut": "ok", "operations": n[0], "alertes": n[1], "dateReference": date_reference().isoformat(),
            "seuilModele": seuils.valeur.get("alerte") if seuils else None}


@routeur.get("/agences")
def agences(u: S.Utilisateur = Depends(TOUS), db: Session = Depends(base)):
    return lignes(db.execute(text("""
        SELECT ag.agence_id AS id, ag.nom, ag.region,
               count(DISTINCT c.compte_id) AS comptes,
               count(DISTINCT a.alerte_id) FILTER (WHERE a.statut IN ('NOUVELLE', 'EN_COURS')) AS "alertesOuvertes",
               (SELECT u.utilisateur_id FROM utilisateurs u WHERE u.agence_id = ag.agence_id
                  AND u.role = 'RESPONSABLE' LIMIT 1) AS responsable
        FROM agences ag LEFT JOIN comptes c USING (agence_id) LEFT JOIN alertes a ON a.compte_id = c.compte_id
        WHERE (CAST(:agence AS text) IS NULL OR ag.agence_id = :agence)
        GROUP BY ag.agence_id ORDER BY comptes DESC"""), {"agence": u.agence_id if u.role == "RESPONSABLE" else None}))


@routeur.get("/utilisateurs/annuaire")
def annuaire(u: S.Utilisateur = Depends(TOUS), db: Session = Depends(base)):
    """Noms et rôles (sans données sensibles), pour afficher l'analyste d'une alerte ou l'auteur d'une action."""
    return [{k: v for k, v in vue_utilisateur(x).items() if k in ("id", "nomComplet", "role", "roleLibelle", "agence")}
            for x in db.query(S.Utilisateur).all()]


@routeur.get("/regles")
def regles(u: S.Utilisateur = Depends(TOUS), db: Session = Depends(base)):
    return lignes(db.execute(text("SELECT code, famille, libelle, active FROM regles ORDER BY code")))


@routeur.get("/libelles")
def libelles(u: S.Utilisateur = Depends(TOUS)):
    """Libellés affichés par l'interface (statuts d'alerte, types d'opération)."""
    return {"statuts": STATUTS, "typesOperation": TYPES_OPERATION}
