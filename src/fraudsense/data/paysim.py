"""Chargement de PaySim.

PaySim simule 30 jours (744 pas d'une heure) d'un service de paiement mobile, construit
à partir de journaux réels. Dans ce projet, PaySim sert de **référence pour les fraudes** :
on y apprend comment une fraude se déroule (types, montants, horaires, enchaînement),
puis on rejoue ces fraudes sur les comptes réels de Berka (notebook 04).
"""
from pathlib import Path

import pandas as pd

from fraudsense import config

# Types compacts : 6,3 millions de lignes tiennent ainsi en ~400 Mo de mémoire.
DTYPES = {
    "step": "int16",
    "type": "category",
    "amount": "float64",
    "nameOrig": "string",
    "oldbalanceOrg": "float64",
    "newbalanceOrig": "float64",
    "nameDest": "string",
    "oldbalanceDest": "float64",
    "newbalanceDest": "float64",
    "isFraud": "int8",
    "isFlaggedFraud": "int8",
}


def fichier_paysim(dossier: Path = config.RAW_PAYSIM) -> Path:
    """Retourne le CSV PaySim présent dans data/raw/paysim (son nom varie selon la source)."""
    fichiers = sorted(dossier.glob("*.csv"))
    if not fichiers:
        raise FileNotFoundError(f"Aucun CSV PaySim dans {dossier}")
    return fichiers[0]


def charger_paysim(chemin: Path | None = None, nrows: int | None = None) -> pd.DataFrame:
    """Charge PaySim et ajoute des colonnes temporelles lisibles.

    - ``heure`` : heure de la journée (0-23), car un pas = 1 heure ;
    - ``jour`` : numéro du jour (0-30).
    """
    chemin = chemin or fichier_paysim()
    df = pd.read_csv(chemin, dtype=DTYPES, nrows=nrows)
    df["heure"] = ((df["step"] - 1) % 24).astype("int8")
    df["jour"] = ((df["step"] - 1) // 24).astype("int8")
    return df
