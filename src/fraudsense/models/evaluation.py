"""Métriques adaptées à un problème très déséquilibré (≈ 0,3 % de fraudes dans la population scorée).

L'exactitude (accuracy) n'a pas de sens ici : un modèle qui ne détecte rien aurait 99,7 %.
On utilise la **PR-AUC** (aire sous la courbe précision-rappel) pour comparer les modèles,
puis précision, rappel et F1 au seuil choisi sur la validation.
"""
import numpy as np
import pandas as pd
from sklearn.metrics import (average_precision_score, f1_score, precision_recall_curve,
                             precision_score, recall_score, roc_auc_score)


def seuil_optimal(y, score) -> float:
    """Seuil qui maximise le F1 (choisi sur la validation, jamais sur le test)."""
    p, r, s = precision_recall_curve(y, score)
    f1 = 2 * p * r / np.maximum(p + r, 1e-12)
    return float(s[np.argmax(f1[:-1])])


def evaluer(y, score, seuil: float) -> dict:
    pred = score >= seuil
    y = np.asarray(y)
    return {
        "PR-AUC": average_precision_score(y, score),
        "ROC-AUC": roc_auc_score(y, score),
        "précision": precision_score(y, pred, zero_division=0),
        "rappel": recall_score(y, pred),
        "F1": f1_score(y, pred),
        "fausses alertes / 10 000": (pred & (y == 0)).sum() / max((y == 0).sum(), 1) * 1e4,
        "seuil": seuil,
    }


def rappel_par_scenario(df: pd.DataFrame, score, seuil: float) -> pd.Series:
    pred = pd.Series(np.asarray(score) >= seuil, index=df.index)
    fr = df[df["est_fraude"] == 1]
    return pred[fr.index].groupby(fr["scenario"]).mean()
