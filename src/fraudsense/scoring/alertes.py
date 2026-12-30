"""Moteur hybride : score du modèle + règles métier -> niveau d'alerte -> dossiers d'alerte.

Niveaux :
- **Urgente** : le compte d'un client est probablement en train d'être vidé. Notification immédiate du
  client et proposition de bloquer l'opération.
- **Suspecte** : opération inhabituelle pour ce client. Le client reçoit « Est-ce bien vous ? » et confirme
  ou conteste.
- **Investigation** : le compte semble servir de relais (mule). Seul l'analyste est prévenu : informer le
  titulaire pourrait alerter un complice.
- **Normale** : aucune action.

Une attaque produit souvent plusieurs opérations rapprochées : les alertes d'un même compte à moins de
24 h d'intervalle sont regroupées en un seul **dossier**, que l'analyste traite en une fois.
"""
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from fraudsense.models.entrainement import matrice
from fraudsense.scoring import regles as R

NIVEAUX = ["Urgente", "Investigation", "Suspecte", "Normale"]


@dataclass
class Seuils:
    alerte: float = 0.122      # seuil du modèle, choisi sur la validation (notebook 07)
    urgent: float = 0.90       # score au-delà duquel un débit est traité en urgence
    investigation: float = 0.02  # score minimal pour qu'une règle « I » (compte relais) ouvre une investigation
    nb_regles_s: int = 2         # règles « S » à cumuler pour demander une confirmation au client
    confirmation: float = 0.0    # score minimal pour ce cumul (0 : les habitudes suffisent)

    def dict(self):
        return asdict(self)


def scorer(df: pd.DataFrame, artefact: dict) -> pd.Series:
    """Probabilité de fraude donnée par le modèle retenu (notebook 07)."""
    x = matrice(df, artefact["variables"])
    return pd.Series(artefact["modele"].predict_proba(x)[:, 1], index=df.index)


def classer(df: pd.DataFrame, score: pd.Series, seuils: Seuils = Seuils(),
            actives: set[str] | None = None) -> pd.DataFrame:
    """Niveau d'alerte et motifs de chaque opération. ``actives`` : règles activées par l'administrateur
    (toutes par défaut)."""
    regles = R.appliquer(df)
    if actives is not None:
        regles.loc[:, [c for c in regles.columns if c not in actives]] = False
    famille = {f: regles[[r.code for r in R.REGLES if r.famille == f]] for f in "USI"}
    debit = df["sens"].astype(str).eq("DEBIT")
    modele = score >= seuils.alerte

    # Côté mule : une règle « I » confirmée par un score minimal, ou un crédit jugé frauduleux par le modèle
    relais = (famille["I"].any(axis=1) & (score >= seuils.investigation)) | (modele & ~debit)
    urgente = debit & ~relais & ((modele & famille["U"].any(axis=1)) | (score >= seuils.urgent))
    suspecte = (~urgente & ~relais
                & (modele | ((famille["S"].sum(axis=1) >= seuils.nb_regles_s) & (score >= seuils.confirmation))))

    niveau = np.select([relais, urgente, suspecte],
                       ["Investigation", "Urgente", "Suspecte"], default="Normale")
    out = pd.DataFrame({"score": score.round(4), "niveau": niveau, "motifs": R.motifs(regles)}, index=df.index)
    return pd.concat([out, regles], axis=1)


def regrouper(df: pd.DataFrame, classes: pd.DataFrame, fenetre_h: int = 24) -> pd.DataFrame:
    """Regroupe les opérations en alerte d'un même compte (moins de ``fenetre_h`` heures d'écart) en dossiers.
    Le niveau d'un dossier est le plus grave de ses opérations."""
    a = df[["operation_id", "compte_id", "horodatage", "montant", "type_operation"]].join(classes)
    a = a[a["niveau"] != "Normale"].sort_values(["compte_id", "horodatage"])
    nouveau = (a["compte_id"].ne(a["compte_id"].shift())
               | (a["horodatage"] - a["horodatage"].shift()).gt(pd.Timedelta(hours=fenetre_h)))
    a["dossier"] = nouveau.cumsum()
    gravite = {n: i for i, n in enumerate(NIVEAUX)}
    dossiers = a.groupby("dossier").agg(
        compte_id=("compte_id", "first"), debut=("horodatage", "min"), fin=("horodatage", "max"),
        nb_operations=("operation_id", "size"), montant_total=("montant", "sum"), score_max=("score", "max"),
        niveau=("niveau", lambda s: min(s, key=gravite.get)),
        motifs=("motifs", lambda s: ",".join(sorted({m for x in s for m in x.split(",") if m}))),
        operations=("operation_id", list))
    dossiers.insert(0, "alerte_id", [f"AL-{i:06d}" for i in range(1, len(dossiers) + 1)])
    return dossiers.reset_index(drop=True)
