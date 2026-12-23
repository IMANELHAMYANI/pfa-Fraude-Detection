"""Comptes : fiche, graphe transactionnel filtrable, analyse temporelle, comportements à surveiller."""
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from fraudsense.api.dependances import base, json_ok, lignes
from fraudsense.api.securite import ANALYSTE
from fraudsense.api.services.analyse_temporelle import analyser_compte
from fraudsense.api.services.commun import compte_id, date_reference
from fraudsense.api.services.graphe_transactionnel import GrapheTransactionnel
from fraudsense.api.services.journal import journaliser
from fraudsense.db import schema as S

routeur = APIRouter(prefix="/api", tags=["Comptes, graphe et analyse temporelle"])


def _compte(db: Session, numero: str) -> int:
    cid = compte_id(numero)
    if cid is None or not db.get(S.Compte, cid):
        raise HTTPException(404, "Compte introuvable")
    return cid


@routeur.get("/comptes/{numero}")
def fiche(numero: str, u: S.Utilisateur = Depends(ANALYSTE), db: Session = Depends(base)):
    cid = _compte(db, numero)
    r = db.execute(text("""
        SELECT c.numero, c.compte_id AS id, c.agence_id AS agence, ag.nom AS "agenceNom", c.date_ouverture AS ouverture,
               c.type_carte AS carte, c.a_credit AS credit, c.statut_credit AS "statutCredit", cl.nom_affiche AS titulaire,
               (SELECT count(*) FROM operations o WHERE o.compte_id = c.compte_id) AS operations,
               (SELECT solde_apres FROM operations o WHERE o.compte_id = c.compte_id ORDER BY horodatage DESC LIMIT 1) AS solde
        FROM comptes c JOIN agences ag USING (agence_id) JOIN clients cl ON cl.client_id = c.titulaire_id
        WHERE c.compte_id = :c"""), {"c": cid}).mappings().one()
    v = json_ok(dict(r))
    v["mandataires"] = lignes(db.execute(text(
        "SELECT cl.nom_affiche AS nom, ac.role FROM acces_comptes ac JOIN clients cl USING (client_id) "
        "WHERE ac.compte_id = :c ORDER BY ac.role DESC"), {"c": cid}))
    v["alertes"] = lignes(db.execute(text(
        "SELECT alerte_id AS id, niveau, statut, debut, montant_total AS \"montantTotal\" FROM alertes "
        "WHERE compte_id = :c ORDER BY debut DESC LIMIT 20"), {"c": cid}))
    return v


@routeur.get("/comptes/{numero}/graphe")
def graphe(numero: str, profondeur: int = Query(2, ge=1, le=2), debut: str | None = None, fin: str | None = None,
           montantMin: float = Query(0, ge=0), sansRecurrents: bool = False, sansEspeces: bool = False,
           u: S.Utilisateur = Depends(ANALYSTE), db: Session = Depends(base)):
    """Relations du compte jusqu'à 2 sauts, filtrées par période, montant, paiements récurrents et espèces."""
    cid = _compte(db, numero)
    g = GrapheTransactionnel(db).voisinage(cid, profondeur, pd.Timestamp(debut) if debut else None,
                                           pd.Timestamp(fin) + pd.Timedelta(days=1) if fin else None,
                                           montantMin, sansRecurrents, sansEspeces)
    journaliser(db, u.utilisateur_id, "CONSULTATION_GRAPHE", g["centre"])
    db.commit()
    return g


@routeur.get("/comptes/{numero}/temporel")
def temporel(numero: str, mois: int = Query(12, ge=3, le=72), jours: int = Query(90, ge=7, le=365),
             fin: str | None = None, u: S.Utilisateur = Depends(ANALYSTE), db: Session = Depends(base)):
    """Habitudes du client et leur évolution : série mensuelle (avec la limite personnalisée), série journalière,
    heures habituelles, paiements récurrents reconnus."""
    cid = _compte(db, numero)
    resultat = analyser_compte(db, cid, pd.Timestamp(fin) + pd.Timedelta(days=1) if fin else pd.Timestamp(date_reference()),
                               mois, jours)
    if resultat is None:
        raise HTTPException(404, "Aucune opération pour ce compte sur la période")
    return resultat


@routeur.get("/comportements")
def comportements(debut: str | None = None, fin: str | None = None, famille: str | None = None,
                  u: S.Utilisateur = Depends(ANALYSTE), db: Session = Depends(base)):
    """Comptes ayant déclenché des règles sur la période, avec le nombre de déclenchements par règle."""
    fin_ = pd.Timestamp(fin) + pd.Timedelta(days=1) if fin else pd.Timestamp(date_reference()) + pd.Timedelta(seconds=1)
    debut_ = pd.Timestamp(debut) if debut else fin_ - pd.Timedelta(days=30)
    return lignes(db.execute(text("""
        SELECT c.numero AS compte, r.code, r.libelle, r.famille, count(*) AS nb, max(o.horodatage) AS dernier,
               max(p.score) AS "scoreMax"
        FROM predictions p JOIN operations o USING (operation_id) JOIN comptes c USING (compte_id)
             CROSS JOIN LATERAL unnest(string_to_array(p.motifs, ',')) AS m(code) JOIN regles r ON r.code = m.code
        WHERE o.horodatage >= :debut AND o.horodatage < :fin AND (CAST(:famille AS text) IS NULL OR r.famille = :famille)
        GROUP BY c.numero, r.code, r.libelle, r.famille ORDER BY dernier DESC LIMIT 300"""),
        {"debut": debut_, "fin": fin_, "famille": famille}))
