"""Dépendances communes : session de base de données, pagination, utilitaires de conversion."""
from datetime import date, datetime
from decimal import Decimal

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from fraudsense.db.connexion import session


def base():
    """Une session par requête, fermée à la fin."""
    s: Session = session()
    try:
        yield s
    finally:
        s.close()


def json_ok(v):
    """Convertit les types pandas / numpy / SQL en types JSON."""
    if isinstance(v, (datetime, pd.Timestamp)):
        return None if pd.isna(v) else v.isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return None if np.isnan(v) else round(float(v), 4)
    if isinstance(v, np.bool_):
        return bool(v)
    if isinstance(v, dict):
        return {k: json_ok(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [json_ok(x) for x in v]
    if v is pd.NA or v is pd.NaT:
        return None
    return v


def lignes(resultat) -> list[dict]:
    """Résultat SQL -> liste de dictionnaires JSON."""
    return [json_ok(dict(r._mapping)) for r in resultat]


def page(total: int, numero: int, taille: int, items: list) -> dict:
    return {"total": total, "page": numero, "taille": taille, "pages": -(-total // taille), "items": items}
