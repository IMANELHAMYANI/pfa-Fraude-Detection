"""Chemins du projet et constantes partagées.

Tous les notebooks et l'API importent leurs chemins d'ici : aucun chemin écrit en dur ailleurs.
"""
from pathlib import Path


def _racine_projet() -> Path:
    """Remonte depuis ce fichier jusqu'au dossier qui contient pyproject.toml."""
    for dossier in Path(__file__).resolve().parents:
        if (dossier / "pyproject.toml").exists():
            return dossier
    raise FileNotFoundError("pyproject.toml introuvable : le projet est-il bien installé avec `pip install -e .` ?")


RACINE = _racine_projet()

DATA = RACINE / "data"
RAW_PAYSIM = DATA / "raw" / "paysim"
RAW_BERKA = DATA / "raw" / "berka"
INTERIM = DATA / "interim"
PROCESSED = DATA / "processed"

MODELS = RACINE / "models"
FIGURES = RACINE / "reports" / "figures"
METRICS = RACINE / "reports" / "metrics"

for _d in (INTERIM, PROCESSED, MODELS, FIGURES, METRICS):
    _d.mkdir(parents=True, exist_ok=True)

GRAINE = 42  # graine aléatoire unique pour tout le projet (reproductibilité)

# Harmonisation de Berka (notebook 03)
TAUX_CZK_DH = 0.44      # 1 couronne tchèque ≈ 0,44 dirham (taux indicatif, décembre 2026)
DECALAGE_ANNEES = 24    # 1993-1998 -> 2017-2022 ; multiple de 4 : années bissextiles conservées
