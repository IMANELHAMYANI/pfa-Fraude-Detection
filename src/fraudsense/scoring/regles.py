"""Règles métier lisibles par un analyste (issues de l'étude temporelle, notebook 05).

Chaque règle a un code, un libellé affiché dans l'application et une **famille** qui oriente le niveau
d'alerte :
- ``U`` (urgence) : le compte est en train d'être vidé ;
- ``S`` (sortie des habitudes) : l'opération est inhabituelle pour ce client ;
- ``I`` (investigation) : le compte semble servir de relais (mule). Le client n'est **pas** prévenu,
  pour ne pas alerter un éventuel complice.

Les règles qui comparent aux habitudes ne s'appliquent qu'aux clients ayant au moins 30 jours
d'historique (``habitudes_fiables``).
"""
from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Regle:
    code: str
    famille: str          # "U", "S" ou "I"
    libelle: str
    condition: Callable[[pd.DataFrame], pd.Series]


def _debit(d):
    return d["sens"].astype(str).eq("DEBIT")


def _credit(d):
    return d["sens"].astype(str).eq("CREDIT")


def _fiable(d):
    return d["habitudes_fiables"].astype(bool)


REGLES = [
    Regle("U1", "U", "Compte vidé : au moins 80 % du solde débité (≥ 1 000 DH)",
          lambda d: _debit(d) & (d["part_du_solde"] >= 0.8) & (d["montant"] >= 1000)),
    Regle("U2", "U", "Nouveau bénéficiaire recevant au moins 30 % du solde (≥ 1 000 DH)",
          lambda d: d["beneficiaire_nouveau"].astype(bool) & (d["part_du_solde"] >= 0.3) & (d["montant"] >= 1000)),
    Regle("S1", "S", "Montant inhabituel : ≥ 3 fois le plus gros montant du même type sur 6 mois, "
                     "ou type d'opération jamais utilisé (≥ 2 000 DH)",
          lambda d: _fiable(d) & _debit(d) & ((d["ratio_montant_vs_max_6m"] >= 3)
                                              | (d["aucun_historique_type_6m"].astype(bool) & (d["montant"] >= 2000)))),
    Regle("S2", "S", "Dépenses du jour ≥ 3 fois les débits mensuels habituels (≥ 2 000 DH)",
          lambda d: _fiable(d) & _debit(d) & (d["ratio_debits_24h_vs_mois"] >= 3) & (d["debits_24h"] >= 2000)),
    Regle("S3", "S", "Opération de nuit pour un client qui n'agit jamais la nuit",
          lambda d: _fiable(d) & d["nuit"].astype(bool) & (d["part_nuit_passee"] < 0.05)),
    Regle("S4", "S", "Limite mensuelle personnalisée dépassée",
          lambda d: _fiable(d) & d["depasse_limite_mensuelle"].astype(bool)),
    Regle("S5", "S", "Rafale : au moins 2 opérations dans l'heure précédente",
          lambda d: d["nb_ops_1h"] >= 2),
    Regle("I1", "I", "Argent reçu puis ressorti dans les 2 heures (compte relais)",
          lambda d: _debit(d) & d["sortie_apres_reception"].astype(bool)),
    Regle("I2", "I", "Réception d'un émetteur jamais vu sur un compte de moins de 60 jours (≥ 1 000 DH)",
          lambda d: _credit(d) & d["emetteur_nouveau"].astype(bool) & (d["anciennete_jours"] < 60)
          & (d["montant"] >= 1000)),
]
PAR_CODE = {r.code: r for r in REGLES}


def appliquer(d: pd.DataFrame) -> pd.DataFrame:
    """Une colonne booléenne par règle."""
    return pd.DataFrame({r.code: r.condition(d).fillna(False).to_numpy() for r in REGLES}, index=d.index)


def motifs(declenchees: pd.DataFrame) -> pd.Series:
    """Liste des codes de règles déclenchées pour chaque opération, ex. « U2,S1 »."""
    codes = np.array(declenchees.columns)
    return pd.Series([",".join(codes[ligne]) for ligne in declenchees.to_numpy()], index=declenchees.index)
