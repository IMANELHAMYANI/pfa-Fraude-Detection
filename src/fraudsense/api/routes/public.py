"""Page publique de réponse du client (lien reçu par SMS) : « Est-ce bien vous ? ».

Pas de connexion : le lien signé suffit. On ne montre au client que le strict nécessaire (montant, date,
type d'opération), jamais le score, les règles ou d'autres données.
"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from fraudsense.api.dependances import base, json_ok
from fraudsense.api.services.commun import TYPES_OPERATION
from fraudsense.api.services.journal import journaliser
from fraudsense.api.services.liens_client import lire_jeton
from fraudsense.api.services.service_notification import ServiceNotification
from fraudsense.db import schema as S

routeur = APIRouter(prefix="/api/public", tags=["Réponse du client (public)"])


def _notification(db: Session, jeton: str) -> S.Notification:
    nid = lire_jeton(jeton)
    n = db.get(S.Notification, nid) if nid else None
    if not n or n.type != "DEMANDE_CONFIRMATION":
        raise HTTPException(404, "Ce lien n'est pas valide.")
    return n


@routeur.get("/reponse/{jeton}")
def consulter(jeton: str, db: Session = Depends(base)):
    n = _notification(db, jeton)
    a = db.get(S.Alerte, n.alerte_id)
    op = db.execute(text("""SELECT o.type_operation, o.montant, o.horodatage FROM alerte_operations ao
                            JOIN operations o USING (operation_id) WHERE ao.alerte_id = :a
                            ORDER BY o.montant DESC LIMIT 1"""), {"a": a.alerte_id}).mappings().first()
    prenom = db.get(S.Client, n.client_id).nom_affiche.split(" ")[0]
    return json_ok({"prenom": prenom, "montant": float(a.montant_total), "date": a.debut,
                    "operation": TYPES_OPERATION.get(op["type_operation"], "Opération") if op else "Opération",
                    "reponse": n.reponse, "reponduLe": n.repondue_le})


class Reponse(BaseModel):
    reponse: Literal["CONFIRME", "CONTESTE"]


@routeur.post("/reponse/{jeton}")
def repondre(jeton: str, corps: Reponse, requete: Request, db: Session = Depends(base)):
    n = _notification(db, jeton)
    try:
        alerte = ServiceNotification(db).enregistrer_reponse(n, corps.reponse)
    except ValueError as e:
        raise HTTPException(409, str(e))
    journaliser(db, None, "REPONSE_CLIENT", n.alerte_id, {"reponse": corps.reponse, "via": "lien SMS"},
                requete.client.host if requete.client else None)
    db.commit()
    return {"reponse": corps.reponse, "statutAlerte": alerte.statut}
