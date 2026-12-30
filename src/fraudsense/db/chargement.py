"""Chargement des résultats des notebooks dans PostgreSQL.

Usage (à la racine du projet, base Docker démarrée) :
    python -m fraudsense.db.chargement              # crée les tables et charge tout
    python -m fraudsense.db.chargement --reinitialiser   # supprime puis recrée tout

Étapes :
1. tables bancaires (agences, clients, comptes, accès, opérations) ;
2. vérité terrain (évaluation uniquement) ;
3. détection (règles, paramètres, modèle, prédictions) ;
4. application : utilisateurs de démonstration, importation initiale, alertes avec leur historique, analyses,
   notifications, une conversation d'exemple avec l'assistant, journal.

Les grosses tables sont chargées avec ``COPY``, la méthode d'import la plus rapide de PostgreSQL.
"""
import argparse
import json
import time
from datetime import datetime, timedelta

import joblib
import numpy as np
import pandas as pd
from psycopg.types.json import Jsonb
from sqlalchemy import text

from fraudsense import config
from fraudsense.data.noms import noms_fictifs
from fraudsense.db import schema as S
from fraudsense.db.connexion import moteur
from fraudsense.db.decaler_dates import CLE as CLE_DECALAGE, DECALAGE
from fraudsense.db.securite import hacher

MOT_DE_PASSE_DEMO = "demo1234"
JOURS_RECENTS = 30   # les alertes des 30 derniers jours restent « NOUVELLE » ; les plus anciennes sont traitées

UTILISATEURS_DEMO = [
    ("y.alaoui@fraudsense.demo", "Youssef Alaoui", "ADMIN", None),
    ("s.elidrissi@fraudsense.demo", "Salma El Idrissi", "ANALYSTE", None),
    ("o.tazi@fraudsense.demo", "Omar Tazi", "ANALYSTE", None),
    ("s.bennani@fraudsense.demo", "Sara Bennani", "RESPONSABLE", "AG01"),
    ("k.amrani@fraudsense.demo", "Karim Amrani", "RESPONSABLE", "AG70"),
    ("n.berrada@fraudsense.demo", "Nadia Berrada", "RESPONSABLE", "AG74"),
    ("h.chraibi@fraudsense.demo", "Hamza Chraibi", "RESPONSABLE", "AG54"),
]


def copier(conn, table: str, df: pd.DataFrame) -> None:
    """Import rapide d'un DataFrame avec COPY (les colonnes doivent porter les noms de la table)."""
    colonnes = ", ".join(df.columns)
    lignes = ((Jsonb(v) if isinstance(v, (dict, list)) else v for v in ligne)
              for ligne in df.astype(object).where(df.notna(), None).itertuples(index=False, name=None))
    with conn.connection.cursor() as cur:
        with cur.copy(f"COPY {table} ({colonnes}) FROM STDIN") as copie:
            for ligne in lignes:
                copie.write_row(ligne)


def _lire(nom: str) -> pd.DataFrame:
    return pd.read_parquet(config.PROCESSED / f"{nom}.parquet")


def _valeur(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    return round(float(v), 4)


def explications(scores: pd.DataFrame, nb_contributions: int = 8) -> pd.Series:
    """Explication de chaque opération en alerte : les variables qui ont le plus poussé le score (SHAP)
    et la comparaison aux habitudes du client. Calculée une fois ici, puis lue par l'API."""
    import shap
    from fraudsense.models import entrainement as E
    from fraudsense.models.libelles import CONTEXTE, LIBELLES

    artefact = joblib.load(config.MODELS / "modele_lightgbm.joblib")
    df = E.preparer(_lire("variables_temporelles"), _lire("variables_graphe"))
    cibles = set(scores.loc[scores["niveau"] != "Normale", "operation_id"])
    sel = df[df["operation_id"].isin(cibles)].reset_index(drop=True)
    variables = artefact["variables"]
    x = E.matrice(sel, variables)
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
    return pd.Series(sortie, dtype=object)


def charger(reinitialiser: bool = False) -> dict:
    t0 = time.time()
    eng = moteur()
    if reinitialiser:
        S.Base.metadata.drop_all(eng)
    S.Base.metadata.create_all(eng)

    agences, clients, comptes = _lire("agences"), _lire("clients"), _lire("comptes")
    ops, scores, alertes, attaques = _lire("operations"), _lire("scores"), _lire("alertes"), _lire("attaques")
    # Dates de démonstration récentes (voir decaler_dates) : 2017-2022 devient fin 2020 - décembre 2026
    ops["horodatage"] += DECALAGE
    attaques["horodatage"] += DECALAGE
    alertes[["debut", "fin"]] += DECALAGE
    comptes[["date_ouverture", "date_carte"]] += DECALAGE
    rng = np.random.default_rng(config.GRAINE)
    compte_par_clients = {}

    with eng.begin() as conn:
        if conn.execute(text("SELECT count(*) FROM operations")).scalar():
            raise RuntimeError("La base contient déjà des données : relancer avec --reinitialiser.")

        # 1. Données bancaires --------------------------------------------------------------
        copier(conn, "agences", agences[["agence_id", "district_id", "nom", "region", "habitants",
                                         "salaire_moyen_dh", "chomage_pct"]])
        cl = clients.drop_duplicates("client_id")
        cl = cl.assign(nom_affiche=noms_fictifs(cl))       # Berka est anonyme : noms fictifs lisibles
        copier(conn, "clients", cl[["client_id", "nom_affiche", "agence_id", "date_naissance", "sexe"]]
               .assign(date_naissance=lambda d: d["date_naissance"].dt.date))
        copier(conn, "comptes", comptes[["compte_id", "numero", "agence_id", "titulaire_id", "date_ouverture",
                                         "frequence_releve", "type_carte", "date_carte", "a_credit", "statut_credit"]]
               .assign(date_ouverture=lambda d: d["date_ouverture"].dt.date,
                       date_carte=lambda d: d["date_carte"].dt.date,
                       titulaire_id=lambda d: d["titulaire_id"].astype(int)))
        copier(conn, "acces_comptes", clients[["client_id", "compte_id", "role"]].dropna()
               .astype({"compte_id": int}))

        o = ops.copy()
        for col in ("type_operation", "canal", "sens", "motif"):
            o[col] = o[col].astype(str)
        copier(conn, "operations", o[["operation_id", "compte_id", "horodatage", "type_operation", "canal", "sens",
                                      "montant", "solde_avant", "solde_apres", "motif", "compte_partenaire",
                                      "est_automatique", "est_recurrent", "source"]])

        # 2. Vérité terrain ----------------------------------------------------------------------
        copier(conn, "verite_terrain", o[["operation_id", "est_fraude", "scenario", "attaque_id"]]
               .assign(est_fraude=lambda d: d["est_fraude"].astype(bool)))
        copier(conn, "attaques", attaques[["attaque_id", "victime_id", "mule_id", "horodatage", "montant_total",
                                           "ratio_vidage", "nb_virements", "mule_nouvelle"]])

        # 3. Détection ----------------------------------------------------------------------------
        moteur_cfg = json.loads((config.MODELS / "moteur_alertes.json").read_text(encoding="utf-8"))
        modele_cfg = json.loads((config.METRICS / "modele_retenu.json").read_text(encoding="utf-8"))
        copier(conn, "regles", pd.DataFrame(moteur_cfg["regles"]).assign(active=True))
        conn.execute(S.Parametre.__table__.insert(), [
            {"cle": "seuils_moteur", "valeur": moteur_cfg["seuils"]},
            {"cle": "fenetre_regroupement_h", "valeur": {"heures": 24}},
            {"cle": CLE_DECALAGE, "valeur": {"jours": DECALAGE.days}},
        ])
        conn.execute(S.ModeleVersion.__table__.insert(), [{
            "version": "v1", "algorithme": "LightGBM", "ensemble": modele_cfg["ensemble"],
            "seuil": modele_cfg["seuil"], "metriques": modele_cfg["test_2022"],
            "variables": modele_cfg["variables"], "fichier": "models/modele_lightgbm.joblib",
            "entraine_le": datetime.now(), "actif": True,
        }])
        expl = explications(scores)
        copier(conn, "predictions", scores[["operation_id", "score", "niveau", "motifs"]]
               .assign(modele_version="v1", motifs=lambda d: d["motifs"].replace("", None),
                       explication=lambda d: d["operation_id"].map(expl)))

        # 4. Application : utilisateurs de démonstration ------------------------------------------
        conn.execute(S.Utilisateur.__table__.insert(), [
            {"email": e, "nom": n, "role": r, "agence_id": a, "mot_de_passe_hash": hacher(MOT_DE_PASSE_DEMO), "actif": True}
            for e, n, r, a in UTILISATEURS_DEMO])
        analystes = [i for (i,) in conn.execute(text("SELECT utilisateur_id FROM utilisateurs WHERE role = 'ANALYSTE'"))]

        # Alertes, avec un historique de traitement simulé
        fin_donnees = ops["horodatage"].max()
        fraude_op = o.set_index("operation_id")["est_fraude"]
        a = alertes.copy()
        a["contient_fraude"] = a["operations"].apply(lambda l: bool(fraude_op.loc[list(l)].max()))
        ancienne = a["debut"] < fin_donnees - timedelta(days=JOURS_RECENTS)
        a["statut"] = np.where(ancienne, np.where(a["contient_fraude"], "CONFIRMEE", "REJETEE"), "NOUVELLE")
        delai = pd.to_timedelta(rng.integers(30, 48 * 60, len(a)), unit="min")
        a["traitee_le"] = (a["fin"] + delai).where(ancienne)
        a["analyste_id"] = pd.Series(rng.choice(analystes, len(a)), index=a.index).where(
            ancienne & a["niveau"].ne("Suspecte")).astype("Int64")
        commentaire = np.select(
            [~ancienne, a["niveau"].eq("Suspecte") & a["contient_fraude"], a["niveau"].eq("Suspecte"),
             a["contient_fraude"]],
            [None, "Opération contestée par le client : fraude confirmée.", "Opération confirmée par le client.",
             "Fraude confirmée après analyse ; client remboursé."],
            default="Fausse alerte : comportement légitime.")
        a["commentaire"] = pd.Series(commentaire, index=a.index).where(ancienne)
        copier(conn, "alertes", a[["alerte_id", "compte_id", "niveau", "statut", "debut", "fin", "nb_operations",
                                   "montant_total", "score_max", "motifs", "analyste_id", "traitee_le"]])
        liens = a[["alerte_id", "operations"]].explode("operations").rename(columns={"operations": "operation_id"})
        copier(conn, "alerte_operations", liens)

        # Analyses des analystes (dossiers Urgente et Investigation déjà traités)
        par_analyste = a[a["analyste_id"].notna()]
        copier(conn, "analyses_fraude", pd.DataFrame({
            "alerte_id": par_analyste["alerte_id"], "analyste_id": par_analyste["analyste_id"].astype(int),
            "decision": np.where(par_analyste["contient_fraude"], "FRAUDE_CONFIRMEE", "FAUSSE_ALERTE"),
            "commentaire": par_analyste["commentaire"],
            "commencee_le": par_analyste["traitee_le"] - pd.Timedelta(minutes=20),
            "terminee_le": par_analyste["traitee_le"]}))

        # Historique des statuts : création par le système, puis traitement par l'analyste ou réponse du client
        h = [pd.DataFrame({"alerte_id": a["alerte_id"], "statut_avant": None, "statut_apres": "NOUVELLE",
                           "utilisateur_id": pd.NA, "origine": "SYSTEME", "horodatage": a["debut"],
                           "commentaire": "Alerte créée par le moteur de détection."})]
        h.append(pd.DataFrame({"alerte_id": par_analyste["alerte_id"], "statut_avant": "NOUVELLE",
                               "statut_apres": "EN_COURS", "utilisateur_id": par_analyste["analyste_id"],
                               "origine": "ANALYSTE", "horodatage": par_analyste["traitee_le"] - pd.Timedelta(minutes=20),
                               "commentaire": "Prise en charge du dossier."}))
        h.append(pd.DataFrame({"alerte_id": par_analyste["alerte_id"], "statut_avant": "EN_COURS",
                               "statut_apres": par_analyste["statut"], "utilisateur_id": par_analyste["analyste_id"],
                               "origine": "ANALYSTE", "horodatage": par_analyste["traitee_le"],
                               "commentaire": par_analyste["commentaire"]}))
        par_client = a[ancienne & a["niveau"].eq("Suspecte")]
        h.append(pd.DataFrame({"alerte_id": par_client["alerte_id"], "statut_avant": "NOUVELLE",
                               "statut_apres": par_client["statut"], "utilisateur_id": pd.NA, "origine": "CLIENT",
                               "horodatage": par_client["traitee_le"], "commentaire": par_client["commentaire"]}))
        historique = pd.concat(h, ignore_index=True).sort_values(["alerte_id", "horodatage"])
        historique["utilisateur_id"] = historique["utilisateur_id"].astype("Int64")
        copier(conn, "historique_alertes", historique)

        # Notifications au titulaire (jamais pour une Investigation : ne pas alerter un complice)
        titulaire = comptes.set_index("compte_id")["titulaire_id"]
        notif = a[a["niveau"].isin(["Urgente", "Suspecte"])].copy()
        notif["client_id"] = notif["compte_id"].map(titulaire).astype(int)
        urgente = notif["niveau"].eq("Urgente")
        notif["type"] = np.where(urgente, "ALERTE_URGENTE", "DEMANDE_CONFIRMATION")
        notif["canal"] = np.where(urgente, "SMS", "APPLICATION")
        notif["message"] = np.where(
            urgente,
            "FraudDetection : opération inhabituelle de " + notif["montant_total"].map("{:,.2f}".format) +
            " DH sur votre compte. Si vous n'êtes pas à l'origine de cette opération, contactez immédiatement votre agence.",
            "FraudDetection : nous avons remarqué une opération inhabituelle de " + notif["montant_total"].map("{:,.2f}".format) +
            " DH. Est-ce bien vous ?")
        notif["envoyee_le"] = notif["debut"] + pd.Timedelta(seconds=5)
        repondu = ancienne[notif.index] & notif["niveau"].eq("Suspecte")
        notif["reponse"] = pd.Series(np.where(notif["contient_fraude"], "CONTESTE", "CONFIRME"),
                                     index=notif.index).where(repondu)
        notif["repondue_le"] = notif["traitee_le"].where(repondu)   # la réponse du client clôt le dossier
        copier(conn, "notifications", notif[["alerte_id", "client_id", "type", "canal", "message", "envoyee_le",
                                             "reponse", "repondue_le"]])

        # Importation initiale des opérations, une conversation d'exemple avec l'assistant
        admin = conn.execute(text("SELECT utilisateur_id FROM utilisateurs WHERE role = 'ADMIN'")).scalar()
        conn.execute(S.ImportationTransaction.__table__.insert(), [{
            "utilisateur_id": admin, "nom_fichier": "jeu_hybride_berka_paysim.parquet", "nb_lignes": int(len(o)),
            "nb_acceptees": int(len(o)), "nb_rejetees": 0, "statut": "TERMINEE",
            "rapport": {"source": "Berka (opérations réelles) + fraudes PaySim rejouées (notebooks 01-04)",
                        "periode": [str(o["horodatage"].min()), str(o["horodatage"].max())]}}])
        nouvelles_urgentes = int((a["niveau"].eq("Urgente") & a["statut"].eq("NOUVELLE")).sum())
        conv = conn.execute(S.Conversation.__table__.insert().returning(S.Conversation.conversation_id),
                            [{"utilisateur_id": analystes[0], "titre": "Alertes urgentes à traiter"}]).scalar()
        conn.execute(S.Message.__table__.insert(), [
            {"conversation_id": conv, "auteur": "UTILISATEUR", "contenu": "Combien d'alertes urgentes sont à traiter ?"},
            {"conversation_id": conv, "auteur": "ASSISTANT",
             "contenu": f"{nouvelles_urgentes} alertes urgentes ont le statut « NOUVELLE ».",
             "donnees": {"niveau": "Urgente", "statut": "NOUVELLE", "nombre": nouvelles_urgentes}}])

        conn.execute(S.Journal.__table__.insert(), [{
            "action": "CHARGEMENT_BASE", "ressource": "base",
            "details": {"operations": int(len(o)), "alertes": int(len(a)), "duree_s": round(time.time() - t0, 1)}}])

    with eng.connect() as conn:
        bilan = {t: conn.execute(text(f"SELECT count(*) FROM {t}")).scalar() for t in S.Base.metadata.tables}
    bilan["duree_s"] = round(time.time() - t0, 1)
    return bilan


def main():
    p = argparse.ArgumentParser(description="Charge les résultats des notebooks dans PostgreSQL.")
    p.add_argument("--reinitialiser", action="store_true", help="supprime et recrée toutes les tables")
    args = p.parse_args()
    bilan = charger(args.reinitialiser)
    duree = bilan.pop("duree_s")
    print("Chargement terminé en", duree, "s")
    for table, n in bilan.items():
        print(f"  {table:<18} {n:>10,}")
    print(f"Comptes de démonstration (mot de passe « {MOT_DE_PASSE_DEMO} ») :")
    for email, nom, role, agence in UTILISATEURS_DEMO:
        print(f"  {role:<12} {email:<32} {nom}" + (f" ({agence})" if agence else ""))


if __name__ == "__main__":
    main()
