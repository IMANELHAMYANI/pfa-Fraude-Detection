"""Explication d'un score : variables qui ont le plus poussé le modèle (SHAP) et comparaison aux habitudes.

Partagée par le chargement de la base (toutes les opérations en alerte) et l'import d'un fichier
(les nouvelles opérations en alerte)."""
import numpy as np
import pandas as pd

from fraudsense.models.entrainement import matrice
from fraudsense.models.libelles import CONTEXTE, LIBELLES


def _valeur(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    return round(float(v), 4)


def expliquer(sel: pd.DataFrame, artefact: dict, nb_contributions: int = 8) -> dict:
    """``sel`` : opérations préparées (``entrainement.preparer``). Renvoie {operation_id: explication}."""
    import shap

    if sel.empty:
        return {}
    sel = sel.reset_index(drop=True)
    variables = artefact["variables"]
    x = matrice(sel, variables)
    valeurs = shap.TreeExplainer(artefact["modele"]).shap_values(x)
    valeurs = valeurs[1] if isinstance(valeurs, list) else valeurs
    sortie = {}
    for i, op in enumerate(sel["operation_id"]):
        ordre = np.argsort(-np.abs(valeurs[i]))[:nb_contributions]
        sortie[op] = {
            "contributions": [{"variable": variables[j], "libelle": LIBELLES.get(variables[j], variables[j]),
                               "valeur": _valeur(x[i, j]), "contribution": round(float(valeurs[i, j]), 4)}
                              for j in ordre],
            "contexte": {v: _valeur(sel.at[i, v]) for v in CONTEXTE},
        }
    return sortie
