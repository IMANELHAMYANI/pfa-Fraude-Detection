"""Connexion, profil de l'utilisateur connecté, déconnexion."""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from fraudsense.api.dependances import base
from fraudsense.api.securite import creer_jeton, utilisateur_courant, vue_utilisateur
from fraudsense.api.services.journal import journaliser
from fraudsense.db import schema as S
from fraudsense.db.securite import verifier

routeur = APIRouter(prefix="/api/auth", tags=["Authentification"])


ESSAIS_MAX = 5          # échecs tolérés…
FENETRE_MIN = 15       # …sur cette durée avant de bloquer temporairement l'adresse e-mail


class Connexion(BaseModel):
    email: str
    motDePasse: str


class DemandeReinitialisation(BaseModel):
    email: str


def _echecs_recents(db: Session, email: str) -> tuple[int, datetime | None]:
    """Nombre d'échecs de connexion récents pour cet e-mail (depuis la dernière connexion réussie)."""
    depuis = datetime.now() - timedelta(minutes=FENETRE_MIN)
    q = db.query(S.Journal).filter(S.Journal.action == "ECHEC_CONNEXION", S.Journal.ressource == email,
                                   S.Journal.horodatage >= depuis)
    u = db.query(S.Utilisateur).filter(func.lower(S.Utilisateur.email) == email).first()
    if u and u.derniere_connexion:
        q = q.filter(S.Journal.horodatage > u.derniere_connexion)
    premier = q.order_by(S.Journal.horodatage).first()
    return q.count(), (premier.horodatage if premier else None)


@routeur.post("/connexion")
def connexion(corps: Connexion, requete: Request, db: Session = Depends(base)):
    email = corps.email.strip().lower()
    ip = requete.client.host if requete.client else None
    n, premier = _echecs_recents(db, email)
    if n >= ESSAIS_MAX:
        reste = max(1, int((premier + timedelta(minutes=FENETRE_MIN) - datetime.now()).total_seconds() // 60) + 1)
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            f"Trop de tentatives. Réessayez dans {reste} min ou demandez une réinitialisation.")
    u = db.query(S.Utilisateur).filter(func.lower(S.Utilisateur.email) == email).first()
    if not u or not u.actif or not verifier(corps.motDePasse, u.mot_de_passe_hash):
        journaliser(db, u.utilisateur_id if u else None, "ECHEC_CONNEXION", email, None, ip)
        db.commit()
        restants = ESSAIS_MAX - n - 1
        if u and not u.actif:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Ce compte est désactivé. Contactez l'administrateur.")
        msg = "E-mail ou mot de passe incorrect."
        if restants == 0:
            msg += f" Connexion bloquée pendant {FENETRE_MIN} min."
        elif restants <= 2:
            msg += f" Encore {restants} essai(s) avant un blocage de {FENETRE_MIN} min."
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, msg)
    u.derniere_connexion = datetime.now()
    journaliser(db, u.utilisateur_id, "CONNEXION", None, None, ip)
    db.commit()
    return {"jeton": creer_jeton(u.utilisateur_id), "utilisateur": vue_utilisateur(u)}


@routeur.get("/moi")
def moi(u: S.Utilisateur = Depends(utilisateur_courant)):
    return vue_utilisateur(u)


@routeur.post("/deconnexion")
def deconnexion(u: S.Utilisateur = Depends(utilisateur_courant), db: Session = Depends(base)):
    journaliser(db, u.utilisateur_id, "DECONNEXION")
    db.commit()
    return {"ok": True}


@routeur.post("/mot-de-passe-oublie")
def mot_de_passe_oublie(corps: DemandeReinitialisation, requete: Request, db: Session = Depends(base)):
    """Enregistre une demande de réinitialisation, visible par l'administrateur dans le journal.

    La réponse est la même que le compte existe ou non : on ne révèle pas quelles adresses sont inscrites.
    """
    email = corps.email.strip().lower()
    u = db.query(S.Utilisateur).filter(func.lower(S.Utilisateur.email) == email).first()
    if u:
        journaliser(db, u.utilisateur_id, "DEMANDE_REINITIALISATION", email, None,
                    requete.client.host if requete.client else None)
        db.commit()
    return {"message": "Si cette adresse correspond à un compte, l'administrateur a reçu votre demande "
                       "et vous communiquera un nouveau mot de passe."}
