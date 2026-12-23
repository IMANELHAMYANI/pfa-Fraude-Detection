"""Notifications envoyées aux clients, et simulation de la réponse du client à « Est-ce bien vous ? »."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from fraudsense.api.dependances import base, lignes, page
from fraudsense.api.securite import ANALYSTE, ANALYSTE_OU_RESPONSABLE
from fraudsense.api.services.commun import agence_du_perimetre
from fraudsense.api.services.journal import journaliser
from fraudsense.api.services.service_notification import ServiceNotification
from fraudsense.db import schema as S

routeur = APIRouter(prefix="/api/notifications", tags=["Notifications"])


@routeur.get("")
def lister(type: Literal["ALERTE_URGENTE", "DEMANDE_CONFIRMATION", "INFORMATION_DECISION"] | None = None,
           reponse: Literal["CONFIRME", "CONTESTE", "EN_ATTENTE"] | None = None,
           numero: int = Query(1, alias="page", ge=1), taille: int = Query(20, ge=1, le=200),
           u: S.Utilisateur = Depends(ANALYSTE_OU_RESPONSABLE), db: Session = Depends(base)):
    conditions, p = ["(CAST(:perimetre AS text) IS NULL OR c.agence_id = :perimetre)"], {"perimetre": agence_du_perimetre(u)}
    if type:
        conditions.append("n.type = :type")
        p["type"] = type
    if reponse == "EN_ATTENTE":
        conditions.append("n.type = 'DEMANDE_CONFIRMATION' AND n.reponse IS NULL")
    elif reponse:
        conditions.append("n.reponse = :reponse")
        p["reponse"] = reponse
    jointure = ("FROM notifications n JOIN alertes a USING (alerte_id) JOIN comptes c ON c.compte_id = a.compte_id "
                "JOIN clients cl ON cl.client_id = n.client_id")
    where = "WHERE " + " AND ".join(conditions)
    total = db.execute(text(f"SELECT count(*) {jointure} {where}"), p).scalar()
    items = lignes(db.execute(text(f"""
        SELECT n.notification_id AS id, n.alerte_id AS alerte, a.niveau, n.type, n.canal, n.message,
               n.envoyee_le AS "envoyeeLe", n.reponse, n.repondue_le AS "reponduLe", c.numero AS compte,
               c.agence_id AS agence, cl.nom_affiche AS client
        {jointure} {where} ORDER BY n.envoyee_le DESC LIMIT :l OFFSET :d"""), p | {"l": taille, "d": (numero - 1) * taille}))
    return page(total, numero, taille, items)


class Reponse(BaseModel):
    reponse: Literal["CONFIRME", "CONTESTE"]


@routeur.post("/{notification_id}/reponse")
def repondre(notification_id: int, corps: Reponse, u: S.Utilisateur = Depends(ANALYSTE), db: Session = Depends(base)):
    """Simule la réponse du client depuis son application bancaire (démonstration)."""
    n = db.get(S.Notification, notification_id)
    if not n:
        raise HTTPException(404, "Notification introuvable")
    try:
        alerte = ServiceNotification(db).enregistrer_reponse(n, corps.reponse)
    except ValueError as e:
        raise HTTPException(409, str(e))
    journaliser(db, u.utilisateur_id, "SIMULATION_REPONSE_CLIENT", n.alerte_id, {"reponse": corps.reponse})
    db.commit()
    return {"notification": notification_id, "reponse": corps.reponse, "alerte": alerte.alerte_id, "statutAlerte": alerte.statut}
