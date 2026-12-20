"""Préparation des données, ensembles de variables et modèles (notebook 07).

Population scorée : toutes les opérations **déclenchées par le client** (les opérations automatiques
— intérêts, frais, ordres permanents, pensions, remboursements — ne sont pas scorées).
Cible : ``est_fraude`` (virement de la victime, réception et retrait sur la mule).
Découpage **chronologique** : on apprend sur le passé et on évalue sur le futur, comme en production.
"""
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from fraudsense import config
from fraudsense.features import graphe, temporel

TYPES = ["RETRAIT_ESPECES", "DEPOT_ESPECES", "VIREMENT_EMIS", "VIREMENT_RECU", "RETRAIT_CARTE"]
DEBUT_VALIDATION = pd.Timestamp("2021-07-01")
DEBUT_TEST = pd.Timestamp("2022-01-01")

# Variables de base : ce que voit un système sans étude temporelle (l'opération seule)
BASE = ["montant_log", "solde_avant_log", "heure"] + [f"type_{t}" for t in TYPES]

# Variables dont le signal est en partie construit par le scénario d'injection (notebook 05)
LIEES_AU_SOLDE = ["part_du_solde", "compte_vide"]
# Variables reposant sur des heures simulées (notebook 03)
HORAIRES = ["heure", "nuit", "ecart_heure_habituelle", "part_nuit_passee"]

COMPLET = list(dict.fromkeys(BASE + temporel.VARIABLES + graphe.VARIABLES))

ENSEMBLES = {
    "A. Complet": COMPLET,
    "B. Sans part du solde": [v for v in COMPLET if v not in LIEES_AU_SOLDE],
    "C. Sans part du solde ni heures": [v for v in COMPLET if v not in LIEES_AU_SOLDE + HORAIRES],
    "D. Sans étude temporelle (opération seule)": BASE,
}
# Variables du bénéficiaire et du côté mule : servent à mesurer ce que l'on perd sans elles
BENEFICIAIRE = ["beneficiaire_nouveau", "nb_nouveaux_beneficiaires_24h", "dest_nb_emetteurs_avant",
                "dest_jamais_vu", "emetteur_nouveau", "ratio_sortie_vs_recu_24h", "sortie_apres_reception",
                "recu_2h", "recu_24h"]
ENSEMBLES["E. Temporel pur (ni solde, ni heures, ni bénéficiaire)"] = [
    v for v in ENSEMBLES["C. Sans part du solde ni heures"] if v not in BENEFICIAIRE]


def preparer(temporelles: pd.DataFrame, variables_graphe: pd.DataFrame) -> pd.DataFrame:
    """Assemble les variables et garde la population scorée."""
    df = temporelles.merge(variables_graphe, on="operation_id")
    df = df[~df["est_automatique"]].copy()
    df["montant_log"] = np.log1p(df["montant"])
    df["solde_avant_log"] = np.sign(df["solde_avant"]) * np.log1p(df["solde_avant"].abs())
    for t in TYPES:
        df[f"type_{t}"] = (df["type_operation"].astype(str) == t).astype(np.int8)
    for v in COMPLET:
        if df[v].dtype == bool:
            df[v] = df[v].astype(np.int8)
    return df.sort_values("horodatage", ignore_index=True)


def decouper(df: pd.DataFrame):
    """Apprentissage : jusqu'au 30/06/2021 · validation : 2e semestre 2021 · test : 2022."""
    app = df[df["horodatage"] < DEBUT_VALIDATION]
    val = df[(df["horodatage"] >= DEBUT_VALIDATION) & (df["horodatage"] < DEBUT_TEST)]
    test = df[df["horodatage"] >= DEBUT_TEST]
    return app, val, test


def matrice(df: pd.DataFrame, variables: list[str], pour_lineaire: bool = False) -> np.ndarray:
    """Les modèles à arbres gèrent les valeurs manquantes ; la régression logistique non :
    on remplace alors une valeur manquante par -1 (« aucun historique »)."""
    x = df[variables].astype(float)
    return x.fillna(-1).to_numpy() if pour_lineaire else x.to_numpy()


def modeles() -> dict:
    g = config.GRAINE
    return {
        "Régression logistique": make_pipeline(
            StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=2000, C=0.5)),
        "Random Forest": RandomForestClassifier(
            n_estimators=300, min_samples_leaf=5, class_weight="balanced_subsample",
            n_jobs=-1, random_state=g),
        # Régularisation (min_child_samples, reg_lambda) indispensable avec si peu de fraudes :
        # sans elle, LightGBM sur-apprend et ses scores deviennent instables d'une période à l'autre.
        "LightGBM": LGBMClassifier(
            n_estimators=400, learning_rate=0.05, num_leaves=31, min_child_samples=100, reg_lambda=5,
            subsample=0.8, subsample_freq=1, colsample_bytree=0.8, random_state=g, verbose=-1),
    }
