"""Connexion à PostgreSQL. L'adresse de la base vient de la variable ``DATABASE_URL`` du fichier ``.env``."""
import os
from functools import lru_cache

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from fraudsense import config

load_dotenv(config.RACINE / ".env")

URL_PAR_DEFAUT = "postgresql+psycopg://fraudsense:fraudsense@localhost:5433/fraudsense"


def url_base() -> str:
    return os.getenv("DATABASE_URL", URL_PAR_DEFAUT)


@lru_cache
def moteur() -> Engine:
    return create_engine(url_base(), pool_pre_ping=True)


def session():
    """Session ORM (à utiliser avec ``with session() as s: ...``)."""
    return sessionmaker(bind=moteur(), expire_on_commit=False)()
