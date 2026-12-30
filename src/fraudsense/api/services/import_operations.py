"""Import d'un fichier d'opérations : de la ligne CSV au dossier d'alerte.

Pour chaque opération acceptée, la plateforme refait exactement ce que font les notebooks :
1. **contrôle** : compte connu, date lisible et postérieure à la dernière opération du compte, montant positif,
   type connu ; un débit sur un compte **bloqué** est refusé ;
2. **enregistrement** : sens, canal, soldes avant et après calculés à partir du dernier solde connu ; un virement
   vers un autre compte de la banque crée aussi l'opération reçue chez le bénéficiaire ;
3. **variables** temporelles et de graphe, calculées sur l'historique des comptes concernés (le passé seul) ;
4. **score** du modèle en service, **règles** actives et **niveau** d'alerte avec les seuils de l'administrateur ;
5. **explication** SHAP des opérations en alerte ;
6. **dossiers** : une opération en alerte rejoint le dossier ouvert du même compte (moins de 24 h), sinon un
   nouveau dossier est créé, avec son historique et la notification prévue pour le client (aucun SMS n'est
   envoyé automatiquement : c'est l'analyste qui décide).
"""
import io
from datetime import datetime, timedelta

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

from fraudsense import config
from fraudsense.api.services.commun import TYPES_OPERATION, date_reference
from fraudsense.api.services.service_notification import ServiceNotification
from fraudsense.db import schema as S
from fraudsense.features import graphe as G, temporel as T
from fraudsense.models import entrainement as E
from fraudsense.scoring import alertes as A
from fraudsense.scoring.explication import expliquer

COLONNES_REQUISES = ["compte", "horodatage", "type_operation", "montant"]
DEBITS = {"RETRAIT_ESPECES", "VIREMENT_EMIS", "RETRAIT_CARTE", "FRAIS_BANCAIRES"}
CANAUX = {"RETRAIT_ESPECES": "GUICHET", "DEPOT_ESPECES": "GUICHET", "VIREMENT_EMIS": "VIREMENT",
          "VIREMENT_RECU": "VIREMENT", "RETRAIT_CARTE": "CARTE", "INTERETS": "AUTOMATIQUE",
          "FRAIS_BANCAIRES": "AUTOMATIQUE", "REMBOURSEMENT": "AUTOMATIQUE"}
AUTOMATIQUES = {"INTERETS", "FRAIS_BANCAIRES", "REMBOURSEMENT"}
GRAVITE = {n: i for i, n in enumerate(A.NIVEAUX)}
_ARTEFACT = {}


def _artefact() -> dict:
    if "m" not in _ARTEFACT:
        _ARTEFACT["m"] = joblib.load(config.MODELS / "modele_lightgbm.joblib")
    return _ARTEFACT["m"]


def lire_csv(contenu: bytes) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(contenu), sep=None, engine="python", nrows=200_000, dtype=str)
    df.columns = [c.strip().lower() for c in df.columns]
    return df


def controler(db: Session, df: pd.DataFrame) -> tuple[pd.DataFrame, list[str], list[str]]:
    """Contrôle qualité. Renvoie les lignes valides (préparées), les erreurs bloquantes et les avertissements."""
    erreurs, avertissements = [], []
    manquantes = [c for c in COLONNES_REQUISES if c not in df.columns]
    if manquantes:
        return df.iloc[0:0], ["Colonnes manquantes : " + ", ".join(manquantes)], []
    d = df.copy()
    d["numero"] = d["compte"].astype(str).str.strip().str.upper()
    d["montant"] = pd.to_numeric(d["montant"].astype(str).str.replace(",", "."), errors="coerce")
    d["horodatage"] = pd.to_datetime(d["horodatage"], errors="coerce")
    d["type_operation"] = d["type_operation"].astype(str).str.strip().str.upper()
    d["compte_partenaire"] = (d["compte_partenaire"].astype("string").str.strip().str.upper().replace("", pd.NA)
                              if "compte_partenaire" in d.columns else pd.NA)
    comptes = pd.DataFrame(db.execute(text(
        "SELECT c.numero, c.compte_id, c.bloque, max(o.horodatage) AS derniere FROM comptes c "
        "LEFT JOIN operations o USING (compte_id) WHERE c.numero = ANY(:n) GROUP BY c.numero, c.compte_id, c.bloque"),
        {"n": list(d["numero"].dropna().unique())}).fetchall(), columns=["numero", "compte_id", "bloque", "derniere"])
    d = d.merge(comptes, on="numero", how="left")
    problemes = {
        "montant absent, non numérique ou négatif": d["montant"].isna() | (d["montant"] <= 0),
        "date illisible": d["horodatage"].isna(),
        "type d'opération inconnu": ~d["type_operation"].isin(TYPES_OPERATION),
        "compte inconnu": d["compte_id"].isna(),
        "date antérieure à la dernière opération du compte": d["horodatage"] <= d["derniere"],
        "compte bloqué : opération sortante refusée": d["bloque"].fillna(False).astype(bool)
                                                      & d["type_operation"].isin(DEBITS),
    }
    invalide = pd.Series(False, index=d.index)
    for libelle, masque in problemes.items():
        masque = masque.fillna(False) & ~invalide
        if masque.any():
            avertissements.append(f"{int(masque.sum())} ligne(s) : {libelle}")
        invalide |= masque
    doublons = df.duplicated() & ~invalide
    if doublons.any():
        avertissements.append(f"{int(doublons.sum())} doublon(s)")
        invalide |= doublons
    valides = d[~invalide].copy()
    if len(df) and valides.empty:
        erreurs.append("Aucune ligne valide.")
    return valides, erreurs, avertissements


def _nouvelles_operations(db: Session, v: pd.DataFrame) -> pd.DataFrame:
    """Lignes valides -> opérations au schéma commun, avec les virements reçus chez les bénéficiaires internes."""
    v = v.assign(compte_id=v["compte_id"].astype(int))
    internes = {n: int(i) for n, i in db.execute(text(
        "SELECT numero, compte_id FROM comptes WHERE numero = ANY(:n)"),
        {"n": list(v["compte_partenaire"].dropna().unique())})}
    miroir = v[(v["type_operation"] == "VIREMENT_EMIS") & v["compte_partenaire"].isin(internes)]
    miroir = pd.DataFrame({
        "compte_id": miroir["compte_partenaire"].map(internes), "horodatage": miroir["horodatage"] + timedelta(seconds=1),
        "type_operation": "VIREMENT_RECU", "montant": miroir["montant"], "compte_partenaire": miroir["numero"]})
    ops = pd.concat([v[["compte_id", "horodatage", "type_operation", "montant", "compte_partenaire"]], miroir],
                    ignore_index=True).sort_values(["compte_id", "horodatage"], kind="stable", ignore_index=True)
    ops["sens"] = np.where(ops["type_operation"].isin(DEBITS), "DEBIT", "CREDIT")
    ops["canal"] = ops["type_operation"].map(CANAUX)
    ops["est_automatique"] = ops["type_operation"].isin(AUTOMATIQUES)
    ops["est_recurrent"] = False
    ops["motif"] = None
    ops["source"] = "IMPORT"

    # Soldes : on repart du dernier solde connu de chaque compte
    soldes = {int(c): float(s) for c, s in db.execute(text(
        "SELECT DISTINCT ON (compte_id) compte_id, solde_apres FROM operations WHERE compte_id = ANY(:c) "
        "ORDER BY compte_id, horodatage DESC"), {"c": [int(c) for c in ops["compte_id"].unique()]})}
    signe = np.where(ops["sens"] == "DEBIT", -1.0, 1.0) * ops["montant"]
    cumul = signe.groupby(ops["compte_id"]).cumsum()
    depart = ops["compte_id"].map(soldes).fillna(0.0)
    ops["solde_apres"] = (depart + cumul).round(2)
    ops["solde_avant"] = (ops["solde_apres"] - signe).round(2)

    dernier = db.execute(text("SELECT max(operation_id) FROM operations WHERE operation_id LIKE 'I%'")).scalar()
    depart_id = int(dernier[1:]) + 1 if dernier else 1
    ops["operation_id"] = [f"I{depart_id + i:07d}" for i in range(len(ops))]
    return ops


def _historique(db: Session, ops: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Historique utile au calcul des variables : opérations des comptes concernés et virements déjà reçus par
    les bénéficiaires du fichier (pour savoir si un bénéficiaire a déjà été payé par d'autres comptes)."""
    ids = [int(c) for c in ops["compte_id"].unique()]
    numeros = [G._numero(c) for c in ids] + [p for p in ops["compte_partenaire"].dropna().unique()]
    h = pd.read_sql(text(
        "SELECT operation_id, compte_id, horodatage, type_operation, canal, sens, montant, solde_avant, solde_apres, "
        "motif, compte_partenaire, est_automatique, est_recurrent, source FROM operations "
        "WHERE compte_id = ANY(:c) OR compte_partenaire = ANY(:n)"), db.connection(), params={"c": ids, "n": numeros})
    comptes = pd.read_sql(text("SELECT compte_id, date_ouverture FROM comptes WHERE compte_id = ANY(:c)"),
                          db.connection(), params={"c": list(set(ids) | set(h["compte_id"].astype(int)))})
    comptes["date_ouverture"] = pd.to_datetime(comptes["date_ouverture"])
    return h, comptes


def _variables(h: pd.DataFrame, ops: pd.DataFrame, comptes: pd.DataFrame) -> pd.DataFrame:
    tout = pd.concat([h, ops[h.columns]], ignore_index=True)
    for c in ("montant", "solde_avant", "solde_apres"):
        tout[c] = tout[c].astype(float)
    tout["horodatage"] = pd.to_datetime(tout["horodatage"])
    tout["compte_partenaire"] = tout["compte_partenaire"].astype("string")
    tout = tout.assign(est_fraude=0, scenario="", attaque_id=pd.NA)
    temp = T.variables_temporelles(tout, comptes)
    gr = G.variables_graphe(tout)
    df = E.preparer(temp, gr)
    return df[df["operation_id"].isin(set(ops["operation_id"]))]


def _rattacher(db: Session, a: S.Alerte | None, compte_id: int, groupe: pd.DataFrame, fichier: str,
               maintenant: datetime) -> tuple[S.Alerte, bool]:
    """Ajoute un groupe d'opérations en alerte au dossier ouvert du compte, ou crée un nouveau dossier."""
    motifs = sorted({m for x in groupe["motifs"] for m in str(x).split(",") if m})
    niveau = min(groupe["niveau"], key=GRAVITE.get)
    if a is not None:
        a.fin = max(a.fin, groupe["horodatage"].max())
        a.nb_operations += len(groupe)
        a.montant_total = float(a.montant_total) + float(groupe["montant"].sum())
        a.score_max = max(a.score_max, float(groupe["score"].max()))
        a.niveau = min([a.niveau, niveau], key=GRAVITE.get)
        a.motifs = ",".join(sorted(set(filter(None, a.motifs.split(","))) | set(motifs)))[:60]
        db.add(S.HistoriqueAlerte(alerte_id=a.alerte_id, statut_avant=a.statut, statut_apres=a.statut,
                                  origine="SYSTEME", horodatage=maintenant,
                                  commentaire=f"{len(groupe)} nouvelle(s) opération(s) ajoutée(s) au dossier "
                                              f"(import « {fichier} »)."))
        return a, False
    dernier = db.execute(text("SELECT max(alerte_id) FROM alertes")).scalar()
    a = S.Alerte(alerte_id=f"AL-{int(dernier[3:]) + 1 if dernier else 1:06d}", compte_id=compte_id, niveau=niveau,
                 statut="NOUVELLE", debut=groupe["horodatage"].min(), fin=groupe["horodatage"].max(),
                 nb_operations=len(groupe), montant_total=float(groupe["montant"].sum()),
                 score_max=float(groupe["score"].max()), motifs=",".join(motifs)[:60])
    db.add(a)
    db.flush()
    db.add(S.HistoriqueAlerte(alerte_id=a.alerte_id, statut_avant=None, statut_apres="NOUVELLE", origine="SYSTEME",
                              horodatage=maintenant,
                              commentaire=f"Alerte créée par le moteur de détection (import « {fichier} »)."))
    return a, True


def importer(db: Session, valides: pd.DataFrame, fichier: str) -> dict:
    """Enregistre et analyse les opérations valides. Ne valide pas la transaction : l'appelant fait ``commit``."""
    maintenant = datetime.now()
    ops = _nouvelles_operations(db, valides)
    h, comptes = _historique(db, ops)
    df = _variables(h, ops, comptes)

    modele = db.query(S.ModeleVersion).filter_by(actif=True).one()
    seuils = A.Seuils(**db.get(S.Parametre, "seuils_moteur").valeur)
    actives = {r.code for r in db.query(S.Regle).filter_by(active=True)}
    artefact = _artefact()
    score = A.scorer(df, artefact)
    classes = A.classer(df, score, seuils, actives)
    df = df.join(classes[["score", "niveau", "motifs"]])

    # Opérations et prédictions
    db.execute(S.Operation.__table__.insert(), ops[[
        "operation_id", "compte_id", "horodatage", "type_operation", "canal", "sens", "montant", "solde_avant",
        "solde_apres", "motif", "compte_partenaire", "est_automatique", "est_recurrent", "source"]]
        .astype(object).where(ops.notna(), None).to_dict("records"))
    en_alerte = df[df["niveau"] != "Normale"]
    expl = expliquer(en_alerte, artefact)
    db.execute(S.Prediction.__table__.insert(), [
        {"operation_id": r.operation_id, "modele_version": modele.version, "score": float(r.score),
         "niveau": r.niveau, "motifs": r.motifs or None, "explication": expl.get(r.operation_id)}
        for r in df.itertuples()])

    # Dossiers d'alerte
    crees, completes = [], []
    service = ServiceNotification(db)
    for compte_id, g in en_alerte.sort_values("horodatage").groupby("compte_id"):
        ouverte = db.query(S.Alerte).filter(
            S.Alerte.compte_id == int(compte_id), S.Alerte.statut.in_(["NOUVELLE", "EN_COURS"]),
            S.Alerte.fin >= g["horodatage"].min() - timedelta(hours=24)).order_by(S.Alerte.fin.desc()).first()
        alerte, nouveau = _rattacher(db, ouverte, int(compte_id), g, fichier, maintenant)
        db.execute(S.AlerteOperation.__table__.insert(),
                   [{"alerte_id": alerte.alerte_id, "operation_id": o} for o in g["operation_id"]])
        if nouveau:
            service.notifier_alerte(alerte)
        (crees if nouveau else completes).append({"alerte": alerte.alerte_id, "niveau": alerte.niveau,
                                                  "compte": G._numero(compte_id), "operations": len(g),
                                                  "montant": round(float(g["montant"].sum()), 2),
                                                  "regles": alerte.motifs})
    date_reference.cache_clear()     # « aujourd'hui » avance avec les nouvelles opérations
    niveaux = df["niveau"].value_counts().to_dict()
    return {"operations": int(len(ops)), "virementsRecusCrees": int(len(ops) - len(valides)),
            "scorees": int(len(df)), "niveaux": {k: int(v) for k, v in niveaux.items()},
            "alertesCreees": crees, "alertesCompletees": completes}
