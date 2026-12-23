"""Opérations (transactions) : recherche filtrée et paginée, détail avec la prédiction et son explication."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from fraudsense.api.dependances import base, json_ok, lignes, page
from fraudsense.api.securite import ANALYSTE
from fraudsense.api.services.commun import compte_id, libelles_regles
from fraudsense.db import schema as S

routeur = APIRouter(prefix="/api/transactions", tags=["Transactions"])

COLONNES = """o.operation_id AS id, o.horodatage AS date, o.type_operation AS type, o.canal, o.sens,
              o.montant, o.solde_avant AS "soldeAvant", o.solde_apres AS "soldeApres", o.motif,
              o.compte_partenaire AS partenaire, o.est_automatique AS automatique, o.est_recurrent AS recurrent,
              c.numero AS compte, c.agence_id AS agence, p.score, COALESCE(p.niveau, 'Non évaluée') AS niveau,
              p.motifs"""
TRI = {"date": "o.horodatage DESC", "score": "p.score DESC NULLS LAST", "montant": "o.montant DESC"}


@routeur.get("")
def rechercher(q: str | None = None, type: str | None = None, canal: str | None = None,
               niveau: Literal["Urgente", "Investigation", "Suspecte", "Normale", "Non évaluée"] | None = None,
               compte: str | None = None, debut: str | None = None, fin: str | None = None,
               montantMin: float | None = None, tri: Literal["date", "score", "montant"] = "date",
               numero: int = Query(1, alias="page", ge=1), taille: int = Query(20, ge=1, le=200),
               u: S.Utilisateur = Depends(ANALYSTE), db: Session = Depends(base)):
    conditions, p = [], {}
    if q:
        conditions.append("(o.operation_id ILIKE :q OR c.numero ILIKE :q)")
        p["q"] = f"%{q.strip()}%"
    if compte and (cid := compte_id(compte)) is not None:
        conditions.append("o.compte_id = :compte")
        p["compte"] = cid
    for champ, valeur in (("o.type_operation", type), ("o.canal", canal)):
        if valeur:
            conditions.append(f"{champ} = :{champ[2:]}")
            p[champ[2:]] = valeur
    if niveau == "Non évaluée":
        conditions.append("p.niveau IS NULL")
    elif niveau:
        conditions.append("p.niveau = :niveau")
        p["niveau"] = niveau
    if debut:
        conditions.append("o.horodatage >= CAST(:debut AS date)")
        p["debut"] = debut
    if fin:
        conditions.append("o.horodatage < CAST(:fin AS date) + 1")
        p["fin"] = fin
    if montantMin is not None:
        conditions.append("o.montant >= :montant_min")
        p["montant_min"] = montantMin
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    jointure = "FROM operations o JOIN comptes c USING (compte_id) LEFT JOIN predictions p USING (operation_id)"
    total = db.execute(text(f"SELECT count(*) {jointure} {where}"), p).scalar()
    items = lignes(db.execute(text(f"SELECT {COLONNES} {jointure} {where} ORDER BY {TRI[tri]} "
                                   f"LIMIT :limite OFFSET :decalage"), p | {"limite": taille, "decalage": (numero - 1) * taille}))
    return page(total, numero, taille, items)


@routeur.get("/{operation_id}")
def detail(operation_id: str, u: S.Utilisateur = Depends(ANALYSTE), db: Session = Depends(base)):
    r = db.execute(text(f"""
        SELECT {COLONNES}, p.explication, p.modele_version AS "versionModele", cl.nom_affiche AS client,
               ag.nom AS "agenceNom",
               (SELECT ao.alerte_id FROM alerte_operations ao WHERE ao.operation_id = o.operation_id LIMIT 1) AS alerte
        FROM operations o JOIN comptes c USING (compte_id) JOIN clients cl ON cl.client_id = c.titulaire_id
             JOIN agences ag ON ag.agence_id = c.agence_id LEFT JOIN predictions p USING (operation_id)
        WHERE o.operation_id = :o"""), {"o": operation_id}).mappings().first()
    if not r:
        raise HTTPException(404, "Opération introuvable")
    v = json_ok(dict(r))
    regles = libelles_regles(db)
    v["regles"] = [{"code": c, **regles[c]} for c in (v["motifs"] or "").split(",") if c in regles]
    return v
