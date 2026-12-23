"""Authentification par jeton signé et contrôle d'accès par rôle.

Le jeton contient l'identifiant de l'utilisateur et une date d'expiration, signés avec la clé secrète
``SECRET_KEY`` (fichier ``.env``) : il ne peut pas être falsifié, et l'API n'a rien à garder en mémoire.
"""
import base64
import hashlib
import hmac
import json
import os
import time

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from fraudsense.api.dependances import base
from fraudsense.api.services.journal import journaliser
from fraudsense.db import schema as S

CLE = os.getenv("SECRET_KEY", "cle-de-developpement-a-changer").encode()
DUREE_S = 8 * 3600
ROLES = {"ADMIN": "admin", "ANALYSTE": "analyste", "RESPONSABLE": "responsable"}
LIBELLES_ROLES = {"admin": "Administrateur", "analyste": "Analyste", "responsable": "Responsable d'agence"}

porteur = HTTPBearer(auto_error=False)


def _b64(octets: bytes) -> str:
    return base64.urlsafe_b64encode(octets).rstrip(b"=").decode()


def creer_jeton(utilisateur_id: int) -> str:
    charge = _b64(json.dumps({"uid": utilisateur_id, "exp": int(time.time()) + DUREE_S}).encode())
    signature = _b64(hmac.new(CLE, charge.encode(), hashlib.sha256).digest())
    return f"{charge}.{signature}"


def lire_jeton(jeton: str) -> int | None:
    try:
        charge, signature = jeton.split(".")
        attendu = _b64(hmac.new(CLE, charge.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, attendu):
            return None
        donnees = json.loads(base64.urlsafe_b64decode(charge + "=" * (-len(charge) % 4)))
        return donnees["uid"] if donnees["exp"] > time.time() else None
    except (ValueError, KeyError, json.JSONDecodeError):
        return None


def vue_utilisateur(u: S.Utilisateur) -> dict:
    role = ROLES[u.role]
    prenom, _, nom = u.nom.partition(" ")
    return {"id": u.utilisateur_id, "prenom": prenom, "nom": nom or prenom, "nomComplet": u.nom, "email": u.email,
            "role": role, "roleLibelle": LIBELLES_ROLES[role], "agence": u.agence_id, "actif": u.actif,
            "derniereConnexion": u.derniere_connexion.isoformat() if u.derniere_connexion else None}


def utilisateur_courant(cred: HTTPAuthorizationCredentials | None = Depends(porteur),
                        db: Session = Depends(base)) -> S.Utilisateur:
    uid = lire_jeton(cred.credentials) if cred else None
    u = db.get(S.Utilisateur, uid) if uid else None
    if not u or not u.actif:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentification requise",
                            headers={"WWW-Authenticate": "Bearer"})
    return u


def exiger(*roles: str):
    """Dépendance : l'utilisateur doit avoir l'un des rôles indiqués ; sinon 403, et la tentative est journalisée."""
    def dependance(requete: Request, u: S.Utilisateur = Depends(utilisateur_courant),
                   db: Session = Depends(base)) -> S.Utilisateur:
        if ROLES[u.role] not in roles:
            journaliser(db, u.utilisateur_id, "ACCES_REFUSE", requete.url.path, {"role": ROLES[u.role]},
                        requete.client.host if requete.client else None)
            db.commit()
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Accès refusé : réservé au profil "
                                + ", ".join(LIBELLES_ROLES[r] for r in roles))
        return u
    return dependance


ANALYSTE = exiger("analyste")
ANALYSTE_OU_RESPONSABLE = exiger("analyste", "responsable")
ADMIN = exiger("admin")
TOUS = exiger("admin", "analyste", "responsable")
