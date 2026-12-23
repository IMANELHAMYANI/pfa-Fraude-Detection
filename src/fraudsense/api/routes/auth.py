"""Connexion, profil de l'utilisateur connecté, déconnexion."""
from datetime import datetime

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


class Connexion(BaseModel):
    email: str
    motDePasse: str


@routeur.post("/connexion")
def connexion(corps: Connexion, requete: Request, db: Session = Depends(base)):
    u = db.query(S.Utilisateur).filter(func.lower(S.Utilisateur.email) == corps.email.strip().lower()).first()
    ip = requete.client.host if requete.client else None
    if not u or not u.actif or not verifier(corps.motDePasse, u.mot_de_passe_hash):
        journaliser(db, u.utilisateur_id if u else None, "ECHEC_CONNEXION", corps.email, None, ip)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Identifiants incorrects ou compte désactivé")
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
