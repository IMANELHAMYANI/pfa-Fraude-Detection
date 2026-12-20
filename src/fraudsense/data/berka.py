"""Chargement et traduction du jeu de données Berka (banque tchèque, 1993-1998, licence CC0).

Les fichiers d'origine utilisent des codes en tchèque et des dates au format AAMMJJ.
Ce module les charge avec des types propres et traduit tous les codes en français,
pour que le reste du projet ne manipule jamais les codes d'origine.

Tables : account (comptes), client, disp (lien client-compte), card (cartes),
loan (crédits), order (ordres permanents), trans (opérations), district (régions).
"""
from pathlib import Path

import numpy as np
import pandas as pd

from fraudsense import config

# --- Traductions des codes tchèques -------------------------------------------------

FREQUENCE_RELEVE = {
    "POPLATEK MESICNE": "MENSUEL",
    "POPLATEK TYDNE": "HEBDOMADAIRE",
    "POPLATEK PO OBRATU": "APRES_CHAQUE_OPERATION",
}

SENS = {"PRIJEM": "CREDIT", "VYDAJ": "DEBIT", "VYBER": "DEBIT"}

OPERATION = {
    "VYBER KARTOU": "RETRAIT_CARTE",
    "VKLAD": "DEPOT_ESPECES",
    "PREVOD Z UCTU": "VIREMENT_RECU",
    "VYBER": "RETRAIT_ESPECES",
    "PREVOD NA UCET": "VIREMENT_EMIS",
}

MOTIF = {  # k_symbol : nature du paiement
    "POJISTNE": "ASSURANCE",
    "SLUZBY": "FRAIS_RELEVE",
    "UROK": "INTERETS",
    "SANKC. UROK": "PENALITE",
    "SIPO": "CHARGES_MENAGE",
    "DUCHOD": "PENSION",
    "UVER": "MENSUALITE_CREDIT",
    "LEASING": "LEASING",
}

ROLE_DISP = {"OWNER": "TITULAIRE", "DISPONENT": "MANDATAIRE"}

STATUT_CREDIT = {
    "A": "TERMINE_REMBOURSE",
    "B": "TERMINE_IMPAYE",
    "C": "EN_COURS_OK",
    "D": "EN_COURS_EN_RETARD",
}

COLONNES_DISTRICT = {
    "A1": "district_id", "A2": "nom", "A3": "region", "A4": "habitants",
    "A5": "communes_moins_500", "A6": "communes_500_2000", "A7": "communes_2000_10000",
    "A8": "communes_plus_10000", "A9": "nb_villes", "A10": "part_urbaine",
    "A11": "salaire_moyen", "A12": "chomage_95", "A13": "chomage_96",
    "A14": "entrepreneurs_pour_1000", "A15": "crimes_95", "A16": "crimes_96",
}


# --- Outils ------------------------------------------------------------------------

def _lire(nom: str, dossier: Path) -> pd.DataFrame:
    return pd.read_csv(dossier / f"{nom}.csv", sep=";", low_memory=False)


def _date_aammjj(serie: pd.Series) -> pd.Series:
    """930101 -> 1993-01-01 (accepte aussi '931107 00:00:00')."""
    texte = serie.astype(str).str.strip().str[:6]
    return pd.to_datetime("19" + texte, format="%Y%m%d")


def _traduire(serie: pd.Series, table: dict, vide: str = "NON_PRECISE") -> pd.Series:
    """Traduit un code ; les valeurs vides ou absentes deviennent ``vide``."""
    s = serie.astype("string").str.strip()
    s = s.mask(s.isna() | (s == ""), None)
    traduit = s.map(table)
    inconnus = s.notna() & traduit.isna()
    if inconnus.any():
        raise ValueError(f"Codes non traduits : {sorted(s[inconnus].unique())}")
    return traduit.fillna(vide).astype("category")


# --- Chargement de chaque table ----------------------------------------------------

def charger_comptes(dossier: Path = config.RAW_BERKA) -> pd.DataFrame:
    df = _lire("account", dossier)
    return pd.DataFrame({
        "compte_id": df["account_id"].astype("int32"),
        "district_id": df["district_id"].astype("int16"),
        "frequence_releve": _traduire(df["frequency"], FREQUENCE_RELEVE),
        "date_ouverture": _date_aammjj(df["date"]),
    })


def charger_clients(dossier: Path = config.RAW_BERKA) -> pd.DataFrame:
    """Le numéro de naissance tchèque code la date de naissance (AAMMJJ),
    avec +50 sur le mois pour les femmes."""
    df = _lire("client", dossier)
    num = df["birth_number"].astype(str).str.zfill(6)
    mois = num.str[2:4].astype(int)
    femme = mois > 50
    naissance = pd.to_datetime(
        "19" + num.str[:2] + (mois - 50 * femme).astype(str).str.zfill(2) + num.str[4:6],
        format="%Y%m%d",
    )
    return pd.DataFrame({
        "client_id": df["client_id"].astype("int32"),
        "district_id": df["district_id"].astype("int16"),
        "date_naissance": naissance,
        "sexe": np.where(femme, "F", "M"),
    })


def charger_disp(dossier: Path = config.RAW_BERKA) -> pd.DataFrame:
    df = _lire("disp", dossier)
    return pd.DataFrame({
        "disp_id": df["disp_id"].astype("int32"),
        "client_id": df["client_id"].astype("int32"),
        "compte_id": df["account_id"].astype("int32"),
        "role": _traduire(df["type"], ROLE_DISP),
    })


def charger_cartes(dossier: Path = config.RAW_BERKA) -> pd.DataFrame:
    df = _lire("card", dossier)
    return pd.DataFrame({
        "carte_id": df["card_id"].astype("int32"),
        "disp_id": df["disp_id"].astype("int32"),
        "type_carte": df["type"].str.strip().str.upper().astype("category"),
        "date_emission": _date_aammjj(df["issued"]),
    })


def charger_credits(dossier: Path = config.RAW_BERKA) -> pd.DataFrame:
    df = _lire("loan", dossier)
    return pd.DataFrame({
        "credit_id": df["loan_id"].astype("int32"),
        "compte_id": df["account_id"].astype("int32"),
        "date_octroi": _date_aammjj(df["date"]),
        "montant": df["amount"].astype(float),
        "duree_mois": df["duration"].astype("int16"),
        "mensualite": df["payments"].astype(float),
        "statut": _traduire(df["status"], STATUT_CREDIT),
    })


def charger_ordres(dossier: Path = config.RAW_BERKA) -> pd.DataFrame:
    """Ordres permanents : paiements programmés chaque mois (paiements récurrents légitimes)."""
    df = _lire("order", dossier)
    return pd.DataFrame({
        "ordre_id": df["order_id"].astype("int32"),
        "compte_id": df["account_id"].astype("int32"),
        "banque_dest": df["bank_to"].astype("string").str.strip(),
        "compte_dest": df["account_to"].astype("string").str.strip(),
        "montant": df["amount"].astype(float),
        "motif": _traduire(df["k_symbol"], MOTIF),
    })


def charger_districts(dossier: Path = config.RAW_BERKA) -> pd.DataFrame:
    df = _lire("district", dossier).rename(columns=COLONNES_DISTRICT)
    for col in ("chomage_95", "crimes_95"):  # une valeur manquante notée « ? »
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["district_id"] = df["district_id"].astype("int16")
    return df


def charger_operations(dossier: Path = config.RAW_BERKA) -> pd.DataFrame:
    """Opérations (environ 1 million). Le solde après opération est fourni par la banque.

    ``montant_signe`` est positif pour un crédit et négatif pour un débit.
    """
    df = _lire("trans", dossier)
    sens = _traduire(df["type"], SENS)
    montant = df["amount"].astype(float)
    ops = pd.DataFrame({
        "operation_id": df["trans_id"].astype("int32"),
        "compte_id": df["account_id"].astype("int32"),
        "date": _date_aammjj(df["date"]),
        "sens": sens,
        "operation": _traduire(df["operation"], OPERATION),
        "montant": montant,
        "montant_signe": np.where(sens == "CREDIT", montant, -montant),
        "solde_apres": df["balance"].astype(float),
        "motif": _traduire(df["k_symbol"], MOTIF),
        "banque_partenaire": df["bank"].astype("string").str.strip().replace("", pd.NA),
        "compte_partenaire": pd.to_numeric(df["account"], errors="coerce").astype("Int64"),
    })
    ops = ops.sort_values(["compte_id", "date", "operation_id"], ignore_index=True)
    ops["rang_jour"] = ordre_dans_la_journee(ops)
    return ops.sort_values(["compte_id", "date", "rang_jour"], ignore_index=True)


def ordre_dans_la_journee(ops: pd.DataFrame, tolerance: float = 0.1) -> np.ndarray:
    """Reconstitue l'ordre réel des opérations d'un même compte et d'un même jour.

    Berka ne donne que la date : le numéro d'opération ne suit pas l'ordre réel dans la journée
    (par exemple, les intérêts sont crédités avant les frais de relevé). On reconstitue la chaîne
    des soldes : l'opération suivante est celle dont le solde avant (solde après - montant)
    est égal au solde après de l'opération courante. La tolérance absorbe les arrondis à 0,1 CZK.

    ``ops`` doit être trié par compte puis par date. Retourne le rang (0, 1, 2…) dans la journée.
    """
    tol = round(tolerance * 100)
    apres = np.round(ops["solde_apres"].to_numpy() * 100).astype(np.int64)
    avant = apres - np.round(ops["montant_signe"].to_numpy() * 100).astype(np.int64)
    jour = ops["date"].to_numpy().astype("datetime64[D]").astype(np.int64)
    cle = ops["compte_id"].to_numpy().astype(np.int64) * 100_000 + jour
    debuts = np.r_[0, np.flatnonzero(np.diff(cle)) + 1]
    fins = np.r_[debuts[1:], len(cle)]
    rang = np.zeros(len(ops), dtype=np.int16)

    for a, b in zip(debuts, fins):
        if b - a < 2:
            continue
        av, ap = avant[a:b], apres[a:b]
        restants = set(range(b - a))
        # Première opération : son solde avant n'est le solde après d'aucune autre opération du jour
        premieres = [i for i in restants
                     if not any(abs(ap[j] - av[i]) <= tol for j in restants if j != i)]
        courant = premieres[0] if premieres else 0
        for r in range(b - a):
            rang[a + courant] = r
            restants.discard(courant)
            if not restants:
                break
            suivants = [j for j in restants if abs(av[j] - ap[courant]) <= tol]
            courant = suivants[0] if suivants else min(restants)
    return rang


def charger_tout(dossier: Path = config.RAW_BERKA) -> dict[str, pd.DataFrame]:
    """Charge les 8 tables, traduites, dans un dictionnaire."""
    return {
        "comptes": charger_comptes(dossier),
        "clients": charger_clients(dossier),
        "disp": charger_disp(dossier),
        "cartes": charger_cartes(dossier),
        "credits": charger_credits(dossier),
        "ordres": charger_ordres(dossier),
        "districts": charger_districts(dossier),
        "operations": charger_operations(dossier),
    }
