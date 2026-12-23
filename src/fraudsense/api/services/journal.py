"""Journal d'activité : chaque action sensible est tracée (connexion, décision, accès refusé…)."""
from sqlalchemy.orm import Session

from fraudsense.db import schema as S


def journaliser(db: Session, utilisateur_id: int | None, action: str, ressource: str | None = None,
                details: dict | None = None, ip: str | None = None) -> None:
    db.add(S.Journal(utilisateur_id=utilisateur_id, action=action, ressource=ressource, details=details, adresse_ip=ip))
