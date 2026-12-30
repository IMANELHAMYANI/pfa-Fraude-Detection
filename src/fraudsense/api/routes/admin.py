"""Administration : utilisateurs, journal d'activité, modèle, règles et seuils, importations."""
import io
from datetime import datetime
from typing import Literal

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from fraudsense import config
from fraudsense.api.dependances import base, json_ok, lignes, page
from fraudsense.api.securite import ADMIN, vue_utilisateur
from fraudsense.api.services.commun import TYPES_OPERATION
from fraudsense.api.services import import_operations as imp
from fraudsense.api.services.journal import journaliser
from fraudsense.db import schema as S
from fraudsense.db.securite import hacher

routeur = APIRouter(prefix="/api/admin", tags=["Administration"])
ROLES_BASE = {"admin": "ADMIN", "analyste": "ANALYSTE", "responsable": "RESPONSABLE"}


# --- Utilisateurs ----------------------------------------------------------------------------------

class NouvelUtilisateur(BaseModel):
    nom: str = Field(min_length=2, max_length=80)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    role: Literal["admin", "analyste", "responsable"]
    agence: str | None = None
    motDePasse: str = Field(min_length=8)


class MajUtilisateur(BaseModel):
    nom: str | None = None
    role: Literal["admin", "analyste", "responsable"] | None = None
    agence: str | None = None
    actif: bool | None = None
    motDePasse: str | None = Field(None, min_length=8)


def _verifier_agence(db: Session, role: str, agence: str | None):
    if role == "responsable" and (not agence or not db.get(S.Agence, agence)):
        raise HTTPException(422, "Un responsable d'agence doit être rattaché à une agence existante")


@routeur.get("/utilisateurs")
def utilisateurs(u: S.Utilisateur = Depends(ADMIN), db: Session = Depends(base)):
    return [vue_utilisateur(x) for x in db.query(S.Utilisateur).order_by(S.Utilisateur.utilisateur_id)]


@routeur.post("/utilisateurs", status_code=201)
def creer_utilisateur(corps: NouvelUtilisateur, u: S.Utilisateur = Depends(ADMIN), db: Session = Depends(base)):
    if db.query(S.Utilisateur).filter(func.lower(S.Utilisateur.email) == corps.email.lower()).first():
        raise HTTPException(409, "Un utilisateur utilise déjà cet e-mail")
    _verifier_agence(db, corps.role, corps.agence)
    x = S.Utilisateur(nom=corps.nom, email=corps.email, role=ROLES_BASE[corps.role],
                      agence_id=corps.agence if corps.role == "responsable" else None,
                      mot_de_passe_hash=hacher(corps.motDePasse), actif=True)
    db.add(x)
    db.flush()
    journaliser(db, u.utilisateur_id, "CREATION_UTILISATEUR", corps.email, {"role": corps.role})
    db.commit()
    return vue_utilisateur(x)


@routeur.patch("/utilisateurs/{uid}")
def modifier_utilisateur(uid: int, corps: MajUtilisateur, u: S.Utilisateur = Depends(ADMIN), db: Session = Depends(base)):
    x = db.get(S.Utilisateur, uid)
    if not x:
        raise HTTPException(404, "Utilisateur introuvable")
    if uid == u.utilisateur_id and (corps.actif is False or (corps.role and corps.role != "admin")):
        raise HTTPException(422, "Un administrateur ne peut pas se désactiver ni retirer son propre rôle")
    role = corps.role or {v: k for k, v in ROLES_BASE.items()}[x.role]
    _verifier_agence(db, role, corps.agence if corps.agence is not None else x.agence_id)
    if corps.nom:
        x.nom = corps.nom
    if corps.role:
        x.role = ROLES_BASE[corps.role]
    if corps.agence is not None or corps.role:
        x.agence_id = (corps.agence if corps.agence is not None else x.agence_id) if role == "responsable" else None
    if corps.actif is not None:
        x.actif = corps.actif
    if corps.motDePasse:
        x.mot_de_passe_hash = hacher(corps.motDePasse)
    journaliser(db, u.utilisateur_id, "MODIFICATION_UTILISATEUR", x.email,
                corps.model_dump(exclude_none=True, exclude={"motDePasse"}) | ({"motDePasse": "modifié"} if corps.motDePasse else {}))
    db.commit()
    return vue_utilisateur(x)


# --- Journal d'activité ------------------------------------------------------------------------------

@routeur.get("/journaux")
def journaux(action: str | None = None, utilisateur: int | None = None,
             numero: int = Query(1, alias="page", ge=1), taille: int = Query(50, ge=1, le=500),
             u: S.Utilisateur = Depends(ADMIN), db: Session = Depends(base)):
    conditions, p = ["1=1"], {}
    if action:
        conditions.append("j.action = :action")
        p["action"] = action
    if utilisateur:
        conditions.append("j.utilisateur_id = :uid")
        p["uid"] = utilisateur
    where = "WHERE " + " AND ".join(conditions)
    total = db.execute(text(f"SELECT count(*) FROM journaux j {where}"), p).scalar()
    items = lignes(db.execute(text(f"""
        SELECT j.journal_id AS id, j.horodatage AS date, j.action, j.ressource, j.details, j.adresse_ip AS ip,
               u.nom AS utilisateur, u.role
        FROM journaux j LEFT JOIN utilisateurs u USING (utilisateur_id) {where}
        ORDER BY j.horodatage DESC, j.journal_id DESC LIMIT :l OFFSET :d"""), p | {"l": taille, "d": (numero - 1) * taille}))
    return page(total, numero, taille, items)


# --- Modèle, règles et seuils -----------------------------------------------------------------------------

@routeur.get("/modele")
def modele(u: S.Utilisateur = Depends(ADMIN), db: Session = Depends(base)):
    versions = lignes(db.execute(text("SELECT * FROM modeles ORDER BY entraine_le DESC")))
    seuils = db.get(S.Parametre, "seuils_moteur")
    regles = lignes(db.execute(text("SELECT code, famille, libelle, active FROM regles ORDER BY code")))
    repartition = {r[0]: r[1] for r in db.execute(text("SELECT niveau, count(*) FROM predictions GROUP BY 1"))}
    return json_ok({"versions": versions, "seuils": seuils.valeur if seuils else None, "regles": regles,
                    "predictionsParNiveau": repartition, "evaluation": _evaluation(versions)})


FRAUDES_TEST = 792      # opérations frauduleuses de l'année de test (notebook 07), aucune lecture de la vérité terrain


def _evaluation(versions: list[dict]) -> dict | None:
    """Résultats du notebook 07 utiles à l'administrateur : fraudes détectées sur l'année de test et apport de
    l'étude temporelle (même modèle sans les variables d'habitudes)."""
    actif = next((v for v in versions if v.get("actif")), None)
    if not actif:
        return None
    sortie = {"fraudesTest": FRAUDES_TEST, "fraudesDetectees": round(actif["metriques"]["rappel"] * FRAUDES_TEST)}
    try:
        abl = pd.read_csv(config.METRICS / "ablation_variables.csv", index_col=0)
        sortie["sansEtudeTemporelle"] = float(abl.loc[abl.index.str.startswith("D."), "PR-AUC"].iloc[0])
        sortie["temporelPur"] = float(abl.loc[abl.index.str.startswith("E."), "PR-AUC"].iloc[0])
    except (OSError, IndexError, KeyError):
        pass
    return sortie


class MajRegle(BaseModel):
    active: bool


@routeur.patch("/regles/{code}")
def activer_regle(code: str, corps: MajRegle, u: S.Utilisateur = Depends(ADMIN), db: Session = Depends(base)):
    r = db.get(S.Regle, code)
    if not r:
        raise HTTPException(404, "Règle introuvable")
    r.active = corps.active
    journaliser(db, u.utilisateur_id, "MODIFICATION_REGLE", code, {"active": corps.active})
    db.commit()
    return {"code": code, "active": r.active}


class Seuils(BaseModel):
    alerte: float = Field(ge=0, le=1)
    urgent: float = Field(ge=0, le=1)
    investigation: float = Field(ge=0, le=1)
    nb_regles_s: int = Field(ge=1, le=5)
    confirmation: float = Field(ge=0, le=1)


def _simuler(db: Session, s: Seuils, actives: set[str]) -> dict:
    """Recalcule le niveau de chaque opération déjà scorée avec d'autres seuils ou d'autres règles actives
    (même logique que ``fraudsense.scoring.alertes.classer``), sans rien modifier en base."""
    r = db.execute(text("SELECT p.score, p.motifs, p.niveau, o.sens FROM predictions p JOIN operations o USING (operation_id)"))
    d = pd.DataFrame(r.fetchall(), columns=["score", "motifs", "niveau", "sens"])
    codes = d["motifs"].fillna("").str.split(",")
    famille = lambda f: codes.apply(lambda cs: sum(1 for c in cs if c.startswith(f) and c in actives))
    nb_u, nb_s, nb_i = famille("U"), famille("S"), famille("I")
    debit, modele = d["sens"].eq("DEBIT"), d["score"] >= s.alerte
    relais = ((nb_i > 0) & (d["score"] >= s.investigation)) | (modele & ~debit)
    urgente = debit & ~relais & ((modele & (nb_u > 0)) | (d["score"] >= s.urgent))
    suspecte = ~urgente & ~relais & (modele | ((nb_s >= s.nb_regles_s) & (d["score"] >= s.confirmation)))
    niveau = np.select([relais, urgente, suspecte], ["Investigation", "Urgente", "Suspecte"], "Normale")
    return {"actuel": d["niveau"].value_counts().to_dict(), "simule": pd.Series(niveau).value_counts().to_dict()}


class Simulation(Seuils):
    regles: list[str] | None = None      # règles actives à tester ; par défaut celles actives en base


@routeur.post("/detection/simulation")
def simulation(corps: Simulation, u: S.Utilisateur = Depends(ADMIN), db: Session = Depends(base)):
    """« Et si ? » : combien d'opérations passeraient à chaque niveau avec ces seuils et ces règles actives."""
    actives = set(corps.regles) if corps.regles is not None else {r.code for r in db.query(S.Regle).filter_by(active=True)}
    return _simuler(db, corps, actives)


@routeur.put("/parametres/seuils")
def enregistrer_seuils(corps: Seuils, u: S.Utilisateur = Depends(ADMIN), db: Session = Depends(base)):
    """Enregistre de nouveaux seuils : ils s'appliqueront à la prochaine exécution du moteur de détection."""
    p = db.get(S.Parametre, "seuils_moteur")
    avant = p.valeur
    p.valeur, p.modifie_le, p.modifie_par = corps.model_dump(), datetime.now(), u.utilisateur_id
    journaliser(db, u.utilisateur_id, "MODIFICATION_SEUILS", "seuils_moteur", {"avant": avant, "apres": p.valeur})
    db.commit()
    return p.valeur


# --- Importations ----------------------------------------------------------------------------------------

@routeur.get("/importations")
def importations(u: S.Utilisateur = Depends(ADMIN), db: Session = Depends(base)):
    return lignes(db.execute(text("""
        SELECT i.importation_id AS id, i.nom_fichier AS fichier, i.importee_le AS date, i.nb_lignes AS lignes,
               i.nb_acceptees AS acceptees, i.nb_rejetees AS rejetees, i.statut, i.rapport, u.nom AS utilisateur
        FROM importations_transactions i LEFT JOIN utilisateurs u USING (utilisateur_id)
        ORDER BY i.importee_le DESC""")))


async def _lire_et_controler(fichier: UploadFile, db: Session):
    """Lecture du CSV et contrôle qualité commun à la vérification et à l'import."""
    if not fichier.filename.lower().endswith(".csv"):
        return None, 0, ["Format incompatible : seuls les fichiers CSV sont acceptés."], []
    try:
        df = imp.lire_csv(await fichier.read())
    except Exception as e:  # fichier illisible
        return None, 0, [f"Fichier illisible : {e}"], []
    valides, erreurs, avertissements = imp.controler(db, df)
    return valides, len(df), erreurs, avertissements


def _enregistrer(db, u, fichier, nb, nb_valides, erreurs, rapport, statut):
    db.add(S.ImportationTransaction(utilisateur_id=u.utilisateur_id, nom_fichier=fichier.filename, nb_lignes=nb,
                                    nb_acceptees=0 if erreurs else nb_valides,
                                    nb_rejetees=nb if erreurs else nb - nb_valides, statut=statut, rapport=rapport))


@routeur.post("/importations/verifier")
async def verifier_import(fichier: UploadFile = File(...), u: S.Utilisateur = Depends(ADMIN), db: Session = Depends(base)):
    """Contrôle qualité d'un fichier CSV d'opérations sans rien importer : format, colonnes, montants, dates,
    comptes connus et non bloqués, chronologie, doublons. Enregistré comme une importation VERIFIEE ou REJETEE."""
    valides, nb, erreurs, avertissements = await _lire_et_controler(fichier, db)
    nv = 0 if valides is None else len(valides)
    statut = "REJETEE" if erreurs else "VERIFIEE"
    rapport = {"erreurs": erreurs, "avertissements": avertissements, "colonnesRequises": imp.COLONNES_REQUISES}
    _enregistrer(db, u, fichier, nb, nv, erreurs, rapport, statut)
    journaliser(db, u.utilisateur_id, "VERIFICATION_IMPORT", fichier.filename, {"statut": statut})
    db.commit()
    return {"valide": not erreurs, "statut": statut, "lignes": nb, "acceptees": 0 if erreurs else nv,
            "rejetees": nb if erreurs else nb - nv, **rapport}


@routeur.post("/importations")
async def importer_fichier(fichier: UploadFile = File(...), u: S.Utilisateur = Depends(ADMIN),
                           db: Session = Depends(base)):
    """Importe et analyse les opérations valides : variables, score, règles, niveaux, explications et dossiers
    d'alerte. Les nouvelles alertes apparaissent aussitôt chez les analystes."""
    valides, nb, erreurs, avertissements = await _lire_et_controler(fichier, db)
    nv = 0 if valides is None else len(valides)
    rapport = {"erreurs": erreurs, "avertissements": avertissements, "colonnesRequises": imp.COLONNES_REQUISES}
    if not erreurs:
        try:
            rapport["analyse"] = imp.importer(db, valides, fichier.filename)
        except Exception as e:
            db.rollback()
            erreurs.append(f"Analyse impossible : {e}")
    statut = "REJETEE" if erreurs else "TERMINEE"
    _enregistrer(db, u, fichier, nb, nv, erreurs, rapport, statut)
    journaliser(db, u.utilisateur_id, "IMPORT_OPERATIONS", fichier.filename,
                {"statut": statut, **({"alertes": [a["alerte"] for a in rapport["analyse"]["alertesCreees"]]}
                                      if "analyse" in rapport else {})})
    db.commit()
    return {"valide": not erreurs, "statut": statut, "lignes": nb, "acceptees": 0 if erreurs else nv,
            "rejetees": nb if erreurs else nb - nv, **rapport}


# --- SMS aux clients : configuration, numéros de téléphone, SMS de test --------------------------------
from fraudsense.api.services.canaux import (canal_sms, configuration as config_sms, masquer,  # noqa: E402
                                            normaliser_numero, texte_gsm)
from fraudsense.api.services.commun import compte_id as lire_compte  # noqa: E402
from fraudsense.api.services.service_notification import ServiceNotification  # noqa: E402


@routeur.get("/sms")
def etat_sms(u: S.Utilisateur = Depends(ADMIN), db: Session = Depends(base)):
    """État du service SMS (sans jamais renvoyer la clé), clients joignables par SMS, derniers envois."""
    c = config_sms()
    clients = lignes(db.execute(text("""
        SELECT cl.client_id AS id, cl.nom_affiche AS nom, cl.telephone, min(c.numero) AS compte, cl.agence_id AS agence,
               count(a.alerte_id) FILTER (WHERE a.statut IN ('NOUVELLE', 'EN_COURS') AND a.niveau <> 'Investigation')
                 AS "alertesOuvertes"
        FROM clients cl JOIN comptes c ON c.titulaire_id = cl.client_id LEFT JOIN alertes a ON a.compte_id = c.compte_id
        WHERE cl.telephone IS NOT NULL GROUP BY cl.client_id ORDER BY cl.nom_affiche""")))
    for x in clients:
        x["telephone"] = masquer(x["telephone"])
    envois = lignes(db.execute(text("""
        SELECT e.envoye_le AS date, n.alerte_id AS alerte, e.fournisseur, e.destinataire, e.statut, e.erreur, e.texte,
               u.nom AS par
        FROM envois_messages e LEFT JOIN notifications n USING (notification_id)
        LEFT JOIN utilisateurs u ON u.utilisateur_id = e.envoye_par ORDER BY e.envoye_le DESC LIMIT 15""")))
    return {"infobip": c["infobip"], "expediteur": c["expediteur"], "urlPublique": c["urlPublique"],
            "maxParJour": c["maxParJour"], "envoyesAujourdhui": ServiceNotification(db).envois_du_jour(),
            "clients": clients, "envois": envois}


class TelephoneClient(BaseModel):
    compte: str = Field(max_length=12)
    telephone: str | None = Field(None, max_length=25)


@routeur.put("/clients/telephone")
def telephone_client(corps: TelephoneClient, u: S.Utilisateur = Depends(ADMIN), db: Session = Depends(base)):
    """Enregistre (ou retire) le numéro de téléphone du titulaire d'un compte."""
    cid = lire_compte(corps.compte)
    compte = db.get(S.Compte, cid) if cid is not None else None
    if not compte:
        raise HTTPException(404, "Compte introuvable")
    numero = None
    if corps.telephone:
        numero = normaliser_numero(corps.telephone)
        if not numero:
            raise HTTPException(422, "Numéro de téléphone invalide (ex. 06 12 34 56 78 ou +212 6 12 34 56 78)")
    client = db.get(S.Client, compte.titulaire_id)
    client.telephone = numero
    journaliser(db, u.utilisateur_id, "TELEPHONE_CLIENT", compte.numero, {"telephone": masquer(numero) if numero else None})
    db.commit()
    return {"client": client.nom_affiche, "compte": compte.numero, "telephone": masquer(numero) if numero else None}


class SmsTest(BaseModel):
    telephone: str = Field(max_length=25)


@routeur.post("/sms/test")
def sms_test(corps: SmsTest, u: S.Utilisateur = Depends(ADMIN), db: Session = Depends(base)):
    """Envoie un SMS de test, pour vérifier le service avant une démonstration."""
    c = config_sms()
    if not c["infobip"]:
        raise HTTPException(409, "Service SMS non configuré : ajoutez INFOBIP_API_KEY et INFOBIP_BASE_URL dans le "
                                 "fichier .env, puis relancez l'API.")
    numero = normaliser_numero(corps.telephone)
    if not numero:
        raise HTTPException(422, "Numéro de téléphone invalide")
    if ServiceNotification(db).envois_du_jour() >= c["maxParJour"]:
        raise HTTPException(429, f"Quota de {c['maxParJour']} SMS par jour atteint.")
    texte = texte_gsm("FraudDetection : message de test. Le service SMS fonctionne.")
    r = canal_sms(c).envoyer(numero, texte)
    db.add(S.EnvoiMessage(canal="SMS", fournisseur=r.fournisseur, destinataire=masquer(numero), texte=texte,
                          statut=r.statut, reference=r.reference, erreur=r.erreur, envoye_le=datetime.now(),
                          envoye_par=u.utilisateur_id))
    journaliser(db, u.utilisateur_id, "SMS_TEST", None, {"statut": r.statut, "erreur": r.erreur})
    db.commit()
    return {"statut": r.statut, "erreur": r.erreur, "destinataire": masquer(numero)}
