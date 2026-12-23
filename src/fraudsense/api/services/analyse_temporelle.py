"""Analyse temporelle d'un compte pour l'analyste : ses habitudes et leur évolution (notebook 05, appliqué à un compte).

Les variables sont recalculées à la demande à partir des opérations du compte, avec le même module que
le notebook 05 : l'analyste voit exactement ce que le moteur a utilisé.
"""
import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

from fraudsense.api.dependances import json_ok
from fraudsense.features import temporel as T

REQUETE = """
SELECT o.*, COALESCE(p.niveau, 'Normale') AS niveau, p.score
FROM operations o LEFT JOIN predictions p ON p.operation_id = o.operation_id
WHERE o.compte_id = :c ORDER BY o.horodatage
"""


def analyser_compte(db: Session, compte_id: int, fin: pd.Timestamp, mois: int = 12, jours: int = 90) -> dict | None:
    r = db.execute(text(REQUETE), {"c": compte_id})
    ops = pd.DataFrame(r.fetchall(), columns=list(r.keys()))
    if ops.empty:
        return None
    for col in ("montant", "solde_avant", "solde_apres"):
        ops[col] = ops[col].astype(float)
    ops = ops[ops["horodatage"] <= fin]
    if ops.empty:
        return None
    ops["montant_signe"] = np.where(ops["sens"] == "CREDIT", ops["montant"], -ops["montant"])
    ops = ops.assign(est_fraude=0, scenario="", attaque_id=None)       # aucune vérité terrain ici
    compte = db.execute(text("SELECT compte_id, date_ouverture FROM comptes WHERE compte_id = :c"), {"c": compte_id})
    comptes = pd.DataFrame(compte.fetchall(), columns=["compte_id", "date_ouverture"])
    comptes["date_ouverture"] = pd.to_datetime(comptes["date_ouverture"])

    f = T.variables_temporelles(ops, comptes).merge(ops[["operation_id", "niveau"]], on="operation_id")
    libre = ~f["est_automatique"] & ~f["recurrent_detecte"]
    derniere = f.iloc[-1]

    # Série mensuelle : opérations libres, habitude et limite personnalisée
    f["mois"] = f["horodatage"].dt.to_period("M")
    m = f.groupby("mois").agg(habitude=("habitude_ops_mois", "last"), limite=("limite_mensuelle", "last"),
                              alertes=("niveau", lambda s: int(s.isin(["Urgente", "Suspecte", "Investigation"]).sum())))
    m["operations_libres"] = f[libre].groupby("mois").size()
    m["debits_libres"] = f[libre & f["sens"].eq("DEBIT")].groupby("mois")["montant"].sum()
    m = m.fillna(0).tail(mois)
    serie_mensuelle = [{"mois": str(k), "operationsLibres": int(v.operations_libres), "habitude": float(v.habitude),
                        "limite": float(v.limite), "depasse": bool(v.operations_libres > v.limite),
                        "debitsLibres": round(float(v.debits_libres), 2), "alertes": int(v.alertes)}
                       for k, v in m.iterrows()]

    # Série journalière sur les derniers jours
    debut = fin - pd.Timedelta(days=jours)
    j = f[f["horodatage"] > debut]
    gravite = {"Urgente": 3, "Investigation": 2, "Suspecte": 1, "Normale": 0}
    jour = j["horodatage"].dt.normalize()
    serie_jour = (pd.DataFrame({
        "operations": j[libre[j.index]].groupby(jour[libre[j.index]]).size(),
        "debits": j[j["sens"].eq("DEBIT")].groupby(jour[j["sens"].eq("DEBIT")])["montant"].sum(),
        "credits": j[j["sens"].eq("CREDIT")].groupby(jour[j["sens"].eq("CREDIT")])["montant"].sum(),
        "gravite": j["niveau"].map(gravite).groupby(jour).max(),
    }).reindex(pd.date_range(debut.normalize(), fin.normalize(), freq="D")).fillna(0))
    niveaux = {v: k for k, v in gravite.items()}
    serie_journaliere = [{"jour": d.date().isoformat(), "operations": int(v.operations), "debits": round(float(v.debits), 2),
                          "credits": round(float(v.credits), 2), "niveauMax": niveaux[int(v.gravite)]}
                         for d, v in serie_jour.iterrows()]

    # Heures habituelles et paiements récurrents
    heures = f.loc[libre, "horodatage"].dt.hour.value_counts().reindex(range(24), fill_value=0)
    rec = f[f["recurrent_detecte"]]
    recurrents = (ops.loc[ops["operation_id"].isin(rec["operation_id"])]
                  .groupby(["compte_partenaire", "type_operation"], dropna=False)["montant"]
                  .agg(["size", "mean"]).reset_index().sort_values("size", ascending=False).head(10))

    return json_ok({
        "habitudes": {
            "operationsLibresParMois": derniere["habitude_ops_mois"], "limiteMensuelle": derniere["limite_mensuelle"],
            "debitsMensuels": derniere["habitude_debits_mois"], "heureHabituelle": derniere["heure_habituelle"],
            "partOperationsDeNuit": derniere["part_nuit_passee"], "retraitHebdomadaire": derniere["retrait_hebdo_habituel"],
            "historiqueJours": int(derniere["historique_jours"]), "soldeActuel": float(ops["solde_apres"].iloc[-1]),
            "beneficiairesDistincts": int(ops.loc[ops["type_operation"].eq("VIREMENT_EMIS"), "compte_partenaire"].nunique()),
        },
        "serieMensuelle": serie_mensuelle,
        "serieJournaliere": serie_journaliere,
        "heures": [{"heure": h, "operations": int(n)} for h, n in heures.items()],
        "paiementsRecurrents": [{"partenaire": r.compte_partenaire, "type": r.type_operation, "occurrences": int(r.size),
                                 "montantMoyen": round(float(r.mean), 2)} for r in recurrents.itertuples()],
    })
