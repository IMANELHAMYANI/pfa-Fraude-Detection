"""Tableau de bord : indicateurs, évolution des alertes, règles déclenchées (périmètre de l'utilisateur)."""
from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from fraudsense.api.dependances import base, json_ok, lignes
from fraudsense.api.securite import TOUS
from fraudsense.api.services.commun import agence_du_perimetre, date_reference
from fraudsense.db import schema as S

routeur = APIRouter(prefix="/api", tags=["Tableau de bord"])


@routeur.get("/tableau-de-bord")
def tableau_de_bord(mois: int = Query(12, ge=1, le=72), u: S.Utilisateur = Depends(TOUS), db: Session = Depends(base)):
    """Indicateurs sur les ``mois`` derniers mois avant la date de référence (dernière opération connue)."""
    fin = date_reference()
    p = {"agence": agence_du_perimetre(u), "depuis": fin - timedelta(days=30.44 * mois)}
    filtre = "(CAST(:agence AS text) IS NULL OR c.agence_id = :agence)"

    kpi = db.execute(text(f"""
        SELECT
          (SELECT count(*) FROM operations o JOIN comptes c USING (compte_id)
             WHERE {filtre} AND o.horodatage >= :depuis) AS operations,
          (SELECT count(*) FROM predictions pr JOIN operations o USING (operation_id) JOIN comptes c USING (compte_id)
             WHERE {filtre} AND o.horodatage >= :depuis AND pr.niveau <> 'Normale') AS "operationsSignalees",
          (SELECT count(*) FROM alertes a JOIN comptes c USING (compte_id) WHERE {filtre} AND a.debut >= :depuis) AS alertes,
          (SELECT count(*) FROM alertes a JOIN comptes c USING (compte_id)
             WHERE {filtre} AND a.statut IN ('NOUVELLE', 'EN_COURS')) AS "alertesOuvertes",
          (SELECT count(*) FROM alertes a JOIN comptes c USING (compte_id)
             WHERE {filtre} AND a.statut = 'NOUVELLE') AS "alertesNouvelles",
          (SELECT COALESCE(sum(a.montant_total), 0) FROM alertes a JOIN comptes c USING (compte_id)
             WHERE {filtre} AND a.debut >= :depuis AND a.statut = 'CONFIRMEE') AS "montantFraudeConfirme",
          (SELECT count(*) FROM notifications n JOIN alertes a USING (alerte_id) JOIN comptes c ON c.compte_id = a.compte_id
             WHERE {filtre} AND n.envoyee_le >= :depuis) AS "notificationsEnvoyees",
          (SELECT count(*) FROM notifications n JOIN alertes a USING (alerte_id) JOIN comptes c ON c.compte_id = a.compte_id
             WHERE {filtre} AND n.type = 'DEMANDE_CONFIRMATION' AND n.reponse IS NULL) AS "confirmationsEnAttente"
    """), p).mappings().one()

    par = lambda col: {r[0]: r[1] for r in db.execute(text(
        f"SELECT a.{col}, count(*) FROM alertes a JOIN comptes c USING (compte_id) "
        f"WHERE {filtre} AND a.debut >= :depuis GROUP BY 1"), p)}
    serie = lignes(db.execute(text(f"""
        SELECT to_char(date_trunc('month', a.debut), 'YYYY-MM') AS mois,
               count(*) FILTER (WHERE a.niveau = 'Urgente') AS "Urgente",
               count(*) FILTER (WHERE a.niveau = 'Investigation') AS "Investigation",
               count(*) FILTER (WHERE a.niveau = 'Suspecte') AS "Suspecte"
        FROM alertes a JOIN comptes c USING (compte_id) WHERE {filtre} AND a.debut >= :depuis
        GROUP BY 1 ORDER BY 1"""), p))
    regles = lignes(db.execute(text(f"""
        SELECT r.code, r.libelle, r.famille, count(*) AS nb
        FROM predictions pr JOIN operations o USING (operation_id) JOIN comptes c USING (compte_id)
             CROSS JOIN LATERAL unnest(string_to_array(pr.motifs, ',')) AS m(code) JOIN regles r ON r.code = m.code
        WHERE {filtre} AND o.horodatage >= :depuis AND pr.niveau <> 'Normale'
        GROUP BY r.code, r.libelle, r.famille ORDER BY nb DESC"""), p))
    canaux = {r[0]: r[1] for r in db.execute(text(
        f"SELECT o.canal, count(*) FROM operations o JOIN comptes c USING (compte_id) "
        f"WHERE {filtre} AND o.horodatage >= :depuis GROUP BY 1"), p)}
    agences = lignes(db.execute(text(f"""
        SELECT c.agence_id AS agence, count(*) AS alertes FROM alertes a JOIN comptes c USING (compte_id)
        WHERE {filtre} AND a.debut >= :depuis GROUP BY 1 ORDER BY 2 DESC LIMIT 10"""), p))
    return json_ok({"dateReference": fin, "depuis": p["depuis"], "kpi": dict(kpi),
                    "alertesParNiveau": par("niveau"), "alertesParStatut": par("statut"), "alertesParAgence": agences,
                    "serieAlertes": serie, "reglesDeclenchees": regles, "operationsParCanal": canaux})


GRAVITE = "CASE a.niveau WHEN 'Urgente' THEN 0 WHEN 'Investigation' THEN 1 ELSE 2 END"


@routeur.get("/tableau-de-bord/a-suivre")
def a_suivre(u: S.Utilisateur = Depends(TOUS), db: Session = Depends(base)):
    """Ce qui attend une action, indépendamment de la période : réponses « ce n'est pas moi » sur des dossiers
    ouverts, dossiers pris en charge par l'utilisateur connecté et comptes actuellement bloqués."""
    p = {"agence": agence_du_perimetre(u), "moi": u.utilisateur_id}
    filtre = "(CAST(:agence AS text) IS NULL OR c.agence_id = :agence)"
    base_alerte = """a.alerte_id AS id, a.niveau, a.statut, a.montant_total AS "montantTotal", c.numero AS compte,
                     cl.nom_affiche AS client"""
    jointure = "FROM alertes a JOIN comptes c USING (compte_id) JOIN clients cl ON cl.client_id = c.titulaire_id"

    reponses = lignes(db.execute(text(f"""
        SELECT {base_alerte}, n.reponse, n.repondue_le AS "reponduLe"
        {jointure} JOIN notifications n ON n.alerte_id = a.alerte_id
        WHERE {filtre} AND n.reponse IS NOT NULL AND a.statut IN ('NOUVELLE', 'EN_COURS')
        ORDER BY (n.reponse = 'CONTESTE') DESC, n.repondue_le DESC"""), p))
    mes = lignes(db.execute(text(f"""
        SELECT {base_alerte}, a.debut {jointure}
        WHERE {filtre} AND a.analyste_id = :moi AND a.statut = 'EN_COURS'
        ORDER BY {GRAVITE}, a.debut DESC"""), p))
    bloques = lignes(db.execute(text(f"""
        SELECT c.numero AS compte, cl.nom_affiche AS client, c.bloque_le AS "bloqueLe", u.nom AS par,
               (SELECT a.alerte_id FROM alertes a WHERE a.compte_id = c.compte_id ORDER BY a.fin DESC LIMIT 1) AS alerte
        FROM comptes c JOIN clients cl ON cl.client_id = c.titulaire_id
             LEFT JOIN utilisateurs u ON u.utilisateur_id = c.bloque_par
        WHERE {filtre} AND c.bloque ORDER BY c.bloque_le DESC"""), p))
    return json_ok({
        "reponses": {"contestees": sum(r["reponse"] == "CONTESTE" for r in reponses),
                     "confirmees": sum(r["reponse"] == "CONFIRME" for r in reponses), "items": reponses[:4]},
        "mesDossiers": {"total": len(mes), "items": mes[:4]},
        "comptesBloques": {"total": len(bloques), "items": bloques[:4]},
    })
