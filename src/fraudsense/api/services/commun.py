"""Constantes et requêtes partagées par les routes et les services."""
from datetime import datetime
from functools import lru_cache

from sqlalchemy import text
from sqlalchemy.orm import Session

from fraudsense.db import schema as S

NIVEAUX_ALERTE = ["Urgente", "Investigation", "Suspecte"]
STATUTS = {"NOUVELLE": "Nouvelle", "EN_COURS": "En cours d'analyse", "CONFIRMEE": "Fraude confirmée",
           "REJETEE": "Rejetée (fausse alerte)"}
STATUTS_OUVERTS = ("NOUVELLE", "EN_COURS")
TYPES_OPERATION = {"RETRAIT_ESPECES": "Retrait d'espèces", "DEPOT_ESPECES": "Dépôt d'espèces",
                   "VIREMENT_EMIS": "Virement émis", "VIREMENT_RECU": "Virement reçu", "RETRAIT_CARTE": "Retrait par carte",
                   "INTERETS": "Intérêts", "FRAIS_BANCAIRES": "Frais bancaires", "REMBOURSEMENT": "Remboursement"}


def numero(compte_id) -> str:
    return f"MA{int(compte_id):08d}"


def compte_id(numero_ou_id: str) -> int | None:
    """Accepte « MA00001234 » ou « 1234 »."""
    texte = str(numero_ou_id).strip().upper().removeprefix("MA")
    return int(texte) if texte.isdigit() else None


def agence_du_perimetre(u: S.Utilisateur) -> str | None:
    """Un responsable d'agence ne voit que son agence ; les autres profils voient tout."""
    return u.agence_id if u.role == "RESPONSABLE" else None


@lru_cache
def date_reference(db_url: str = "") -> datetime:
    """« Aujourd'hui » pour l'application : la date de la dernière opération connue (26/12/2026, ou plus tard après un import)."""
    from fraudsense.db.connexion import moteur
    with moteur().connect() as c:
        return c.execute(text("SELECT max(horodatage) FROM operations")).scalar()


def libelles_regles(db: Session) -> dict:
    return {r.code: {"libelle": r.libelle, "famille": r.famille, "active": r.active}
            for r in db.query(S.Regle).all()}
