"""Injection des fraudes PaySim dans les comptes réels de Berka (jeu de données semi-synthétique).

Scénario rejoué (notebook 01) : un fraudeur prend le contrôle du compte d'une **victime**, vire
une part de son solde vers un **compte mule**, puis l'argent est **retiré en espèces** depuis ce
compte mule, presque toujours dans l'heure. La banque **rembourse** ensuite la victime.

Ce qui vient de PaySim : l'enchaînement virement → retrait, l'heure de l'attaque (profil horaire
des fraudes) et le délai entre virement et retrait.
Ce qui vient de Berka : la victime, son vrai solde au moment de l'attaque, ses habitudes.
Ce qui est volontairement différent de PaySim : la part du solde vidée. PaySim vide le compte
entier dans 96 % des cas, ce qui rendrait la détection artificiellement triviale.

Toutes les opérations existantes gardent leur montant ; seuls les soldes des comptes touchés
sont recalculés (``recalculer_soldes``).
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from fraudsense import config


@dataclass
class ParametresInjection:
    nb_victimes: int = 500              # une attaque par victime, comme dans PaySim
    historique_min_jours: int = 180     # la victime a au moins 6 mois d'historique avant l'attaque
    solde_min_dh: float = 1_000.0       # pas d'attaque sur un compte presque vide
    part_vidage_total: float = 0.40     # 40 % des attaques vident tout le solde (96 % dans PaySim)
    ratio_partiel: tuple = (0.30, 0.95) # sinon, part du solde tirée uniformément dans cet intervalle
    proba_nb_virements: tuple = (0.85, 0.10, 0.05)  # 1, 2 ou 3 virements successifs
    part_mules_nouvelles: float = 0.50  # 50 % de comptes ouverts pour l'occasion, 50 % de comptes recrutés
    ouverture_mule_jours: tuple = (3, 30)
    delai_remboursement_jours: tuple = (1, 3)
    graine: int = config.GRAINE


# --- 1. Choix des victimes et du moment de l'attaque ----------------------------------

def choisir_attaques(ops: pd.DataFrame, comptes: pd.DataFrame, fraudes_paysim: pd.DataFrame,
                     p: ParametresInjection) -> pd.DataFrame:
    """Tire les victimes, le moment de l'attaque (heure PaySim) et le solde réel à cet instant."""
    rng = np.random.default_rng(p.graine)
    ouverture = comptes.set_index("compte_id")["date_ouverture"]
    candidates = ops[["compte_id", "horodatage", "solde_apres"]].copy()
    candidates["anciennete_j"] = (candidates["horodatage"] - candidates["compte_id"].map(ouverture)).dt.days
    candidates = candidates[(candidates["anciennete_j"] >= p.historique_min_jours)
                            & (candidates["solde_apres"] >= p.solde_min_dh)]
    # On laisse 3 jours après la dernière opération connue pour que l'attaque reste dans la période
    fin = ops["horodatage"].max() - pd.Timedelta(days=3)
    candidates = candidates[candidates["horodatage"] < fin]

    victimes = rng.choice(candidates["compte_id"].unique(), size=p.nb_victimes, replace=False)
    # Pour chaque victime, une opération d'ancrage tirée au hasard dans sa période éligible
    ancrage = candidates[candidates["compte_id"].isin(victimes)]
    ancrage = (ancrage.assign(_tirage=rng.random(len(ancrage)))
               .sort_values("_tirage").drop_duplicates("compte_id")
               .drop(columns="_tirage").reset_index(drop=True))

    # Heure et délai virement -> retrait tirés parmi les vraies paires frauduleuses de PaySim
    tirage = fraudes_paysim.sample(len(ancrage), replace=True, random_state=p.graine).reset_index(drop=True)
    jour = ancrage["horodatage"].dt.normalize() + pd.to_timedelta(rng.integers(0, 3, len(ancrage)), unit="D")
    moment = jour + pd.to_timedelta(tirage["heure"].to_numpy().astype(np.int64) * 3600 + rng.integers(0, 3600, len(ancrage)), unit="s")
    moment = moment.where(moment > ancrage["horodatage"], moment + pd.Timedelta(days=1))

    attaques = pd.DataFrame({
        "attaque_id": [f"AT{i:04d}" for i in range(len(ancrage))],
        "victime_id": ancrage["compte_id"].to_numpy(),
        "horodatage": moment.to_numpy(),
        "delai_retrait_h": tirage["delai_h"].to_numpy(),
    }).sort_values("horodatage", ignore_index=True)

    # Vrai solde de la victime juste avant l'attaque
    soldes = ops[["compte_id", "horodatage", "solde_apres"]].sort_values("horodatage")
    attaques = pd.merge_asof(attaques, soldes, on="horodatage", left_by="victime_id",
                             right_by="compte_id", direction="backward").drop(columns="compte_id")
    return attaques.rename(columns={"solde_apres": "solde_avant_attaque"})


# --- 2. Montants ------------------------------------------------------------------------

def tirer_montants(attaques: pd.DataFrame, p: ParametresInjection) -> pd.DataFrame:
    rng = np.random.default_rng(p.graine + 1)
    n = len(attaques)
    total = rng.random(n) < p.part_vidage_total
    ratio = np.where(total, 1.0, rng.uniform(*p.ratio_partiel, n))
    nb_vir = rng.choice([1, 2, 3], size=n, p=p.proba_nb_virements)
    montant = np.floor(attaques["solde_avant_attaque"].to_numpy() * ratio * 100) / 100
    return attaques.assign(ratio_vidage=ratio.round(4), vidage_total=total,
                           nb_virements=nb_vir, montant_total=montant)


# --- 3. Comptes mules ----------------------------------------------------------------------

def creer_mules(attaques: pd.DataFrame, comptes: pd.DataFrame, agences: pd.DataFrame,
                p: ParametresInjection) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Associe un compte mule à chaque attaque (jamais réutilisé, comme dans PaySim).

    - mule **nouvelle** : compte ouvert quelques jours avant, avec un petit dépôt d'ouverture ;
    - mule **recrutée** : compte Berka existant (hors victimes) dont le titulaire prête son compte.

    Retourne les attaques complétées, les nouveaux comptes et les nouveaux clients.
    """
    rng = np.random.default_rng(p.graine + 2)
    n = len(attaques)
    nouvelle = rng.random(n) < p.part_mules_nouvelles

    eligibles = comptes.loc[~comptes["compte_id"].isin(attaques["victime_id"]), ["compte_id", "date_ouverture"]]
    recrutees = rng.choice(eligibles["compte_id"].to_numpy(), size=(~nouvelle).sum(), replace=False)
    # une mule recrutée doit exister au moment de l'attaque
    ouverture = eligibles.set_index("compte_id")["date_ouverture"]
    moments = attaques.loc[~nouvelle, "horodatage"].to_numpy()
    trop_recentes = ouverture.reindex(recrutees).to_numpy() > moments
    nouvelle[np.flatnonzero(~nouvelle)[trop_recentes]] = True
    recrutees = recrutees[~trop_recentes]

    premier_id = int(comptes["compte_id"].max()) + 1
    ids_nouveaux = np.arange(premier_id, premier_id + nouvelle.sum())
    mule = np.empty(n, dtype=np.int64)
    mule[nouvelle] = ids_nouveaux
    mule[~nouvelle] = recrutees

    jours_avant = rng.integers(*p.ouverture_mule_jours, nouvelle.sum())
    ouverture_mule = (attaques.loc[nouvelle, "horodatage"].dt.normalize()
                      - pd.to_timedelta(jours_avant, unit="D")).to_numpy()
    agence = rng.choice(agences["agence_id"].to_numpy(), size=nouvelle.sum())
    clients_mules = pd.DataFrame({
        "client_id": ids_nouveaux + 100_000,
        "nom_affiche": [f"Client {c + 100_000:06d}" for c in ids_nouveaux],
        "compte_id": ids_nouveaux, "role": "TITULAIRE", "agence_id": agence,
        "date_naissance": pd.NaT, "sexe": None,
    })
    comptes_mules = pd.DataFrame({
        "compte_id": ids_nouveaux, "numero": [f"MA{c:08d}" for c in ids_nouveaux],
        "agence_id": agence, "titulaire_id": ids_nouveaux + 100_000,
        "date_ouverture": ouverture_mule, "frequence_releve": "MENSUEL",
        "type_carte": None, "date_carte": pd.NaT, "a_credit": False, "statut_credit": None,
    })
    attaques = attaques.assign(mule_id=mule, mule_nouvelle=nouvelle)
    return attaques, comptes_mules, clients_mules


# --- 4. Opérations injectées ---------------------------------------------------------------

def _ligne(op_id, compte, moment, type_op, canal, sens, montant, partenaire, fraude, scenario, attaque, auto=False):
    return {"operation_id": op_id, "compte_id": compte, "horodatage": moment, "type_operation": type_op,
            "canal": canal, "sens": sens, "montant": montant,
            "montant_signe": montant if sens == "CREDIT" else -montant,
            "motif": "NON_PRECISE", "compte_partenaire": partenaire, "est_automatique": auto,
            "est_recurrent": False, "est_fraude": fraude, "scenario": scenario,
            "source": "INJECTION_PAYSIM", "attaque_id": attaque}


def generer_operations(attaques: pd.DataFrame, comptes_mules: pd.DataFrame,
                       p: ParametresInjection) -> pd.DataFrame:
    """Opérations de chaque attaque : virement(s) de la victime, réception et retrait(s) sur la
    mule, remboursement de la victime. Plus le dépôt d'ouverture des mules nouvelles."""
    rng = np.random.default_rng(p.graine + 3)
    lignes, k = [], 0
    numero = lambda c: f"MA{int(c):08d}"

    for a in attaques.itertuples():
        parts = np.full(a.nb_virements, np.floor(a.montant_total / a.nb_virements * 100) / 100)
        parts[-1] = round(a.montant_total - parts[:-1].sum(), 2)
        t = pd.Timestamp(a.horodatage)
        for montant in parts:
            k += 1
            lignes.append(_ligne(f"F{k:07d}", a.victime_id, t, "VIREMENT_EMIS", "VIREMENT", "DEBIT",
                                 montant, numero(a.mule_id), 1, "FRAUDE_VIREMENT", a.attaque_id))
            k += 1
            lignes.append(_ligne(f"F{k:07d}", a.mule_id, t, "VIREMENT_RECU", "VIREMENT", "CREDIT",
                                 montant, numero(a.victime_id), 1, "FRAUDE_RECEPTION_MULE", a.attaque_id))
            retrait = t + pd.Timedelta(hours=int(a.delai_retrait_h)) + pd.Timedelta(minutes=int(rng.integers(2, 50)))
            k += 1
            lignes.append(_ligne(f"F{k:07d}", a.mule_id, retrait, "RETRAIT_ESPECES", "GUICHET", "DEBIT",
                                 montant, None, 1, "FRAUDE_RETRAIT_MULE", a.attaque_id))
            t = t + pd.Timedelta(minutes=int(rng.integers(3, 25)))
        # Remboursement de la victime par la banque après signalement (opération légitime)
        jours = int(rng.integers(*p.delai_remboursement_jours, endpoint=True))
        remb = pd.Timestamp(a.horodatage).normalize() + pd.Timedelta(days=jours, hours=10) \
            + pd.Timedelta(minutes=int(rng.integers(0, 360)))
        k += 1
        lignes.append(_ligne(f"F{k:07d}", a.victime_id, remb, "REMBOURSEMENT", "AUTOMATIQUE", "CREDIT",
                             round(a.montant_total, 2), None, 0, "REMBOURSEMENT_FRAUDE", a.attaque_id, auto=True))

    # Dépôt d'ouverture des mules nouvelles (opération légitime en apparence)
    for c in comptes_mules.itertuples():
        k += 1
        moment = pd.Timestamp(c.date_ouverture) + pd.Timedelta(hours=int(rng.integers(9, 17)),
                                                                minutes=int(rng.integers(0, 60)))
        lignes.append(_ligne(f"F{k:07d}", c.compte_id, moment, "DEPOT_ESPECES", "GUICHET", "CREDIT",
                             float(rng.integers(20, 100) * 10), None, 0, "OUVERTURE_MULE", None))
    return pd.DataFrame(lignes)


# --- 5. Fusion et recalcul des soldes --------------------------------------------------------

def recalculer_soldes(ops: pd.DataFrame) -> pd.DataFrame:
    """Recalcule les soldes après insertion des opérations injectées.

    Pour chaque compte : nouveau solde = solde Berka d'origine (le dernier connu à cet instant)
    + somme des montants injectés jusqu'à cet instant. Les comptes non touchés gardent exactement
    leurs soldes, et l'ordre réel des opérations Berka est conservé.
    """
    ops = ops.sort_values(["compte_id", "horodatage", "ordre_insertion"], kind="stable", ignore_index=True)
    injectee = ops["source"].ne("BERKA")
    delta = ops["montant_signe"].where(injectee, 0.0)
    cumul = delta.groupby(ops["compte_id"]).cumsum()
    base = ops["solde_apres"].where(~injectee).groupby(ops["compte_id"]).ffill().fillna(0.0)
    ops["solde_apres"] = (base + cumul).round(2)
    ops["solde_avant"] = (ops["solde_apres"] - ops["montant_signe"]).round(2)
    return ops


def construire_jeu_hybride(ops: pd.DataFrame, comptes: pd.DataFrame, clients: pd.DataFrame,
                           agences: pd.DataFrame, fraudes_paysim: pd.DataFrame,
                           p: ParametresInjection | None = None):
    """Enchaîne toutes les étapes. Retourne (operations, comptes, clients, attaques)."""
    p = p or ParametresInjection()
    attaques = choisir_attaques(ops, comptes, fraudes_paysim, p)
    attaques = tirer_montants(attaques, p)
    attaques, comptes_mules, clients_mules = creer_mules(attaques, comptes, agences, p)
    injectees = generer_operations(attaques, comptes_mules, p)

    base = ops.assign(attaque_id=pd.NA, ordre_insertion=0)
    injectees = injectees.assign(ordre_insertion=1)
    tout = pd.concat([base, injectees], ignore_index=True)
    for col in ("type_operation", "canal", "sens", "motif"):
        tout[col] = tout[col].astype("category")
    tout["attaque_id"] = tout["attaque_id"].astype("string")
    tout["compte_partenaire"] = tout["compte_partenaire"].astype("string")
    tout["est_fraude"] = tout["est_fraude"].astype("int8")
    tout = recalculer_soldes(tout).drop(columns="ordre_insertion")

    comptes_tout = pd.concat([comptes.assign(est_mule=False), comptes_mules.assign(est_mule=True)], ignore_index=True)
    comptes_tout.loc[comptes_tout["compte_id"].isin(attaques.loc[~attaques["mule_nouvelle"], "mule_id"]), "est_mule"] = True
    comptes_tout["est_victime"] = comptes_tout["compte_id"].isin(attaques["victime_id"])
    clients_tout = pd.concat([clients, clients_mules], ignore_index=True)
    return tout, comptes_tout, clients_tout, attaques
