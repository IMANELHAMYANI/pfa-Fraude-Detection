"""Connexion à PostgreSQL. L'adresse de la base vient de la variable ``DATABASE_URL`` du fichier ``.env``."""
import os
import time
from functools import lru_cache

from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from fraudsense import config

load_dotenv(config.RACINE / ".env")

URL_PAR_DEFAUT = "postgresql+psycopg://fraudsense:fraudsense@localhost:5433/fraudsense"


def url_base() -> str:
    return os.getenv("DATABASE_URL", URL_PAR_DEFAUT)


def _fuseau_local() -> str:
    """Décalage horaire de l'ordinateur qui lance l'API, au format PostgreSQL (« +01:00 » à Rabat ou Paris)."""
    minutes = time.localtime().tm_gmtoff // 60
    return f"{'+' if minutes >= 0 else '-'}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}"


@lru_cache
def moteur() -> Engine:
    m = create_engine(url_base(), pool_pre_ping=True)

    @event.listens_for(m, "connect")
    def _heure_locale(connexion, _):
        # Le conteneur PostgreSQL est en UTC ; on aligne l'heure de la base (now(), horodatages du journal)
        # sur celle de l'API (datetime.now()), sinon les comparaisons de dates seraient décalées d'une heure.
        with connexion.cursor() as c:
            c.execute(f"SET TIME ZONE INTERVAL '{_fuseau_local()}' HOUR TO MINUTE")
        connexion.commit()

    return m


def session():
    """Session ORM (à utiliser avec ``with session() as s: ...``)."""
    return sessionmaker(bind=moteur(), expire_on_commit=False)()
