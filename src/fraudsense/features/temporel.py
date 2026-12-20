"""Étude temporelle : variables comportementales **causales** pour chaque opération.

Principe : chaque variable d'une opération est calculée **uniquement à partir des opérations
précédentes du même compte** (et de l'opération elle-même pour les cumuls « du jour »).
Aucune information future n'est utilisée : le score d'une opération serait le même si on le
calculait en temps réel, au moment où elle arrive. Le notebook 05 le vérifie par un test.

On distingue :
- les opérations **libres** : déclenchées par le client et non récurrentes (retraits, dépôts,
  virements ponctuels, cartes). Ce sont elles qui définissent les habitudes du client ;
- les opérations **automatiques** ou **récurrentes** (intérêts, frais, ordres permanents, pensions,
  remboursements), qui ne doivent jamais être prises pour une activité inhabituelle.
"""
import numpy as np
import pandas as pd

HEURE_S, JOUR_S = 3_600, 86_400
NUIT = (0, 6)                 # [0 h ; 6 h[
MOIS_HABITUDE = 6             # habitudes calculées sur les 6 derniers mois complets
JOURS_HISTORIQUE_MIN = 30     # en dessous, les habitudes du client ne sont pas encore fiables


# --- Fenêtres glissantes rapides --------------------------------------------------------

def _cles(df: pd.DataFrame) -> np.ndarray:
    """Clé triable compte + temps (en secondes) : les fenêtres ne débordent jamais sur un autre compte."""
    t = df["horodatage"].to_numpy().astype("datetime64[s]").astype(np.int64)
    t = t - t.min()
    return df["compte_id"].to_numpy().astype(np.int64) * 10_000_000_000 + t


def somme_passee(cle: np.ndarray, valeurs: np.ndarray, fenetre_s: int, inclure_courant: bool = False) -> np.ndarray:
    """Somme de ``valeurs`` sur les opérations du même compte dans les ``fenetre_s`` secondes
    **précédentes** (``cle`` doit être triée). Avec ``inclure_courant``, l'opération elle-même compte."""
    cs = np.concatenate([[0.0], np.cumsum(valeurs, dtype=np.float64)])
    debut = np.searchsorted(cle, cle - fenetre_s, side="left")
    fin = np.arange(len(cle)) + (1 if inclure_courant else 0)
    return cs[fin] - cs[debut]


def _ecart_circulaire(h1, h2):
    d = np.abs(h1 - h2) % 24
    return np.minimum(d, 24 - d)


# --- Paiements récurrents ------------------------------------------------------------------

def detecter_recurrents(ops: pd.DataFrame, tolerance_montant: float = 0.10,
                        intervalle_j: tuple = (25, 35)) -> pd.Series:
    """Reconnaît un paiement récurrent **sans utiliser le motif de la banque** : même compte,
    même partenaire, montant à ±10 % et précédent paiement 25 à 35 jours plus tôt."""
    vir = ops[ops["type_operation"].isin(["VIREMENT_EMIS", "VIREMENT_RECU"]) & ops["compte_partenaire"].notna()]
    vir = vir[["compte_id", "compte_partenaire", "horodatage", "montant"]].sort_values("horodatage")
    g = vir.groupby(["compte_id", "compte_partenaire"], observed=True)
    ecart_j = (vir["horodatage"] - g["horodatage"].shift()).dt.total_seconds() / JOUR_S
    ecart_m = (vir["montant"] / g["montant"].shift() - 1).abs()
    recurrent = ecart_j.between(*intervalle_j) & ecart_m.le(tolerance_montant)
    return recurrent.reindex(ops.index, fill_value=False)


# --- Habitudes mensuelles ------------------------------------------------------------------

def _habitude_mensuelle(ops: pd.DataFrame, libre: np.ndarray, debit_libre: np.ndarray,
                        saisonnalite: bool = True) -> pd.DataFrame:
    """Habitude mensuelle : médiane, sur les 6 mois complets précédents, du nombre d'opérations
    libres et des débits libres, ou valeur du même mois l'année précédente si elle est plus élevée
    (effet saisonnier). Les mois sans opération comptent pour 0 (dès l'ouverture du compte)."""
    mois = ops["horodatage"].dt.to_period("M")
    base = pd.DataFrame({"compte_id": ops["compte_id"].to_numpy(), "mois": mois.to_numpy(),
                         "n": libre.astype(int), "d": np.where(debit_libre, ops["montant"].to_numpy(), 0.0)})
    par_mois = base.groupby(["compte_id", "mois"]).agg(n=("n", "sum"), d=("d", "sum"))
    # compléter les mois vides entre le premier et le dernier mois du compte
    complets = []
    for compte, g in par_mois.groupby(level=0):
        g = g.droplevel(0)
        idx = pd.period_range(g.index.min(), g.index.max(), freq="M")
        g = g.reindex(idx, fill_value=0)
        hab = g.shift(1).rolling(MOIS_HABITUDE, min_periods=1).median()  # mois précédents uniquement
        # Saisonnalité : le même mois l'année précédente (Berka a de forts pics en janvier,
        # juin-juillet et décembre). L'habitude retenue est la plus élevée des deux.
        if saisonnalite:
            hab = np.maximum(hab, g.shift(12).fillna(0))
        hab["compte_id"] = compte
        complets.append(hab)
    hab = pd.concat(complets).rename(columns={"n": "habitude_ops_mois", "d": "habitude_debits_mois"})
    hab.index.name = "mois"
    return hab.reset_index()


# --- Calcul principal -----------------------------------------------------------------------

def variables_temporelles(ops: pd.DataFrame, comptes: pd.DataFrame, saisonnalite: bool = True) -> pd.DataFrame:
    """Calcule toutes les variables temporelles. ``ops`` : schéma commun (notebooks 03-04).
    ``saisonnalite=False`` permet de mesurer l'apport de la prise en compte du même mois l'an passé."""
    ops = ops.sort_values(["compte_id", "horodatage"], kind="stable", ignore_index=True)
    cle = _cles(ops)
    type_op = ops["type_operation"].astype(str).to_numpy()
    montant = ops["montant"].to_numpy()
    sens_debit = ops["sens"].astype(str).eq("DEBIT").to_numpy()

    recurrent = ops["est_recurrent"].to_numpy() | detecter_recurrents(ops).to_numpy()
    libre = ~ops["est_automatique"].to_numpy() & ~recurrent
    debit_libre = libre & sens_debit
    retrait = libre & np.isin(type_op, ["RETRAIT_ESPECES", "RETRAIT_CARTE"])
    vir_emis = libre & (type_op == "VIREMENT_EMIS")
    vir_recu = type_op == "VIREMENT_RECU"

    f = pd.DataFrame({"operation_id": ops["operation_id"]})
    f["recurrent_detecte"] = recurrent

    # Contexte du compte
    ouverture = ops["compte_id"].map(comptes.set_index("compte_id")["date_ouverture"])
    f["anciennete_jours"] = (ops["horodatage"] - ouverture).dt.days.clip(lower=0)
    premiere = ops.groupby("compte_id")["horodatage"].transform("min")
    f["historique_jours"] = (ops["horodatage"] - premiere).dt.days
    f["habitudes_fiables"] = f["historique_jours"] >= JOURS_HISTORIQUE_MIN

    # Rythme d'activité (opérations libres)
    for nom, w in [("1h", HEURE_S), ("24h", JOUR_S), ("7j", 7 * JOUR_S), ("30j", 30 * JOUR_S)]:
        f[f"nb_ops_{nom}"] = somme_passee(cle, libre.astype(float), w)          # avant l'opération
    jour = ops["horodatage"].dt.normalize()
    f["nb_ops_jour"] = pd.Series(libre.astype(int)).groupby([ops["compte_id"], jour]).cumsum().to_numpy()
    mois = ops["horodatage"].dt.to_period("M")
    f["nb_ops_mois"] = pd.Series(libre.astype(int)).groupby([ops["compte_id"], mois]).cumsum().to_numpy()

    hab = _habitude_mensuelle(ops, libre, debit_libre, saisonnalite)
    cle_mois = pd.DataFrame({"compte_id": ops["compte_id"], "mois": mois})
    hab = cle_mois.merge(hab, on=["compte_id", "mois"], how="left")
    f["habitude_ops_mois"] = hab["habitude_ops_mois"].fillna(0).to_numpy()
    f["habitude_debits_mois"] = hab["habitude_debits_mois"].fillna(0).to_numpy()
    # Limite mensuelle personnalisée : le double de l'habitude, et au moins habitude + 4
    f["limite_mensuelle"] = np.maximum(2 * f["habitude_ops_mois"], f["habitude_ops_mois"] + 4)
    f["depasse_limite_mensuelle"] = f["nb_ops_mois"] > f["limite_mensuelle"]
    f["ratio_jour_vs_habitude_mois"] = f["nb_ops_jour"] / np.maximum(f["habitude_ops_mois"], 1)

    # Montants
    debits_libres = np.where(debit_libre, montant, 0.0)
    f["debits_24h"] = somme_passee(cle, debits_libres, JOUR_S, inclure_courant=True)
    f["ratio_debits_24h_vs_mois"] = f["debits_24h"] / np.maximum(f["habitude_debits_mois"], 1)

    # Montant par rapport au maximum du même type sur 6 mois (opérations libres)
    f["ratio_montant_vs_max_6m"] = np.nan
    f["aucun_historique_type_6m"] = False
    for t in np.unique(type_op[libre]):
        m = libre & (type_op == t)
        sous = ops.loc[m, ["compte_id", "horodatage", "montant"]]
        maxi = (sous.set_index("horodatage").groupby("compte_id")["montant"]
                    .rolling("182D", closed="left").max().to_numpy())
        f.loc[m, "ratio_montant_vs_max_6m"] = sous["montant"].to_numpy() / maxi
        f.loc[m, "aucun_historique_type_6m"] = np.isnan(maxi)

    # Virements : nouveaux bénéficiaires
    part = ops["compte_partenaire"].astype("string")
    deja_vu = ops.assign(p=part).duplicated(["compte_id", "p"]).to_numpy()
    nouveau = vir_emis & part.notna().to_numpy() & ~deja_vu
    f["beneficiaire_nouveau"] = nouveau
    f["nb_nouveaux_beneficiaires_24h"] = somme_passee(cle, nouveau.astype(float), JOUR_S, inclure_courant=True)
    dernier_vir = pd.Series(np.where(vir_emis, ops["horodatage"].astype("int64"), np.nan)) \
        .groupby(ops["compte_id"]).transform(lambda s: s.shift().ffill())
    f["jours_depuis_dernier_virement"] = (ops["horodatage"].astype("int64") - dernier_vir) / 1e6 / JOUR_S

    # Retraits : retraits du jour par rapport à l'habitude hebdomadaire
    retraits = np.where(retrait, montant, 0.0)
    f["retraits_24h"] = somme_passee(cle, retraits, JOUR_S, inclure_courant=True)
    f["retrait_hebdo_habituel"] = somme_passee(cle, retraits, 182 * JOUR_S) / 26
    f["ratio_retraits_24h_vs_semaine"] = f["retraits_24h"] / np.maximum(f["retrait_hebdo_habituel"], 1)

    # Solde
    solde_avant = ops["solde_avant"].to_numpy()
    f["part_du_solde"] = np.where(sens_debit, montant / np.maximum(solde_avant, 1), 0.0)
    f["compte_vide"] = sens_debit & (ops["solde_apres"].to_numpy() <= 0.05 * np.maximum(solde_avant, 0))

    # Heure
    heure = (ops["horodatage"].dt.hour + ops["horodatage"].dt.minute / 60).to_numpy()
    f["heure"] = heure
    f["nuit"] = (heure >= NUIT[0]) & (heure < NUIT[1])
    h_libre = pd.Series(np.where(libre, heure, np.nan))
    heure_hab = h_libre.groupby(ops["compte_id"]).transform(
        lambda s: s.shift().rolling(30, min_periods=5).median().ffill())
    f["heure_habituelle"] = heure_hab.to_numpy()
    f["ecart_heure_habituelle"] = _ecart_circulaire(heure, heure_hab.to_numpy())
    nuit_libre = pd.Series(np.where(libre, f["nuit"].astype(float), np.nan))
    f["part_nuit_passee"] = nuit_libre.groupby(ops["compte_id"]).transform(
        lambda s: s.shift().expanding().mean().ffill()).fillna(0).to_numpy()

    # Inactivité
    t_libre = pd.Series(np.where(libre, ops["horodatage"].astype("int64"), np.nan))
    dernier = t_libre.groupby(ops["compte_id"]).transform(lambda s: s.shift().ffill())
    f["jours_depuis_derniere_op"] = (ops["horodatage"].astype("int64") - dernier) / 1e6 / JOUR_S

    # Côté mule : argent reçu puis ressorti aussitôt
    recu = np.where(vir_recu, montant, 0.0)
    f["recu_2h"] = somme_passee(cle, recu, 2 * HEURE_S)
    f["recu_24h"] = somme_passee(cle, recu, JOUR_S)
    f["sortie_apres_reception"] = sens_debit & ~ops["est_automatique"].to_numpy() & (f["recu_2h"].to_numpy() >= 0.9 * montant)

    # Saison
    f["fin_annee"] = ops["horodatage"].dt.month.isin([12, 1]).to_numpy()

    contexte = ops[["operation_id", "compte_id", "horodatage", "type_operation", "canal", "sens", "montant",
                    "solde_avant", "est_automatique", "est_recurrent", "est_fraude", "scenario", "attaque_id"]]
    return contexte.merge(f, on="operation_id")


VARIABLES = [
    "nb_ops_1h", "nb_ops_24h", "nb_ops_7j", "nb_ops_30j", "nb_ops_jour", "nb_ops_mois",
    "habitude_ops_mois", "habitude_debits_mois", "depasse_limite_mensuelle", "ratio_jour_vs_habitude_mois",
    "debits_24h", "ratio_debits_24h_vs_mois", "ratio_montant_vs_max_6m", "aucun_historique_type_6m",
    "beneficiaire_nouveau", "nb_nouveaux_beneficiaires_24h", "jours_depuis_dernier_virement",
    "retraits_24h", "ratio_retraits_24h_vs_semaine", "part_du_solde", "compte_vide",
    "heure", "nuit", "ecart_heure_habituelle", "part_nuit_passee", "jours_depuis_derniere_op",
    "recu_2h", "recu_24h", "sortie_apres_reception", "fin_annee", "recurrent_detecte",
]
"""Variables utilisables par les modèles (toutes causales).

``anciennete_jours`` et ``historique_jours`` restent disponibles pour les règles (fiabilité des
habitudes) mais ne sont pas données aux modèles : les victimes ont été choisies avec au moins
6 mois d'historique (notebook 04), un modèle apprendrait donc ce choix et non un vrai signal."""
