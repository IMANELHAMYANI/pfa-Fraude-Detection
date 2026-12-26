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
from datetime import datetime

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.orm import Session

from fraudsense.api.dependances import base
from fraudsense.api.services.journal import journaliser
from fraudsense.db import schema as S

CLES_D_EXEMPLE = {"change-moi-par-une-longue-chaine-aleatoire", "cle-de-developpement-a-changer"}


def verifier_cle(cle: str | None) -> bytes:
    """La clé qui signe les jetons doit être secrète et longue : sinon n'importe qui pourrait fabriquer un jeton.

    L'API refuse de démarrer avec une clé absente, trop courte (< 32 caractères) ou laissée à sa valeur d'exemple.
    """
    cle = (cle or "").strip()
    if not cle or cle in CLES_D_EXEMPLE or len(cle) < 32:
        raise RuntimeError(
            "SECRET_KEY absente ou trop faible dans le fichier .env. Générez-en une avec :\n"
            "    python -c \"import secrets; print(secrets.token_urlsafe(48))\"\n"
            "puis mettez la ligne SECRET_KEY=<la valeur> dans .env et relancez l'API.")
    return cle.encode()


CLE = verifier_cle(os.getenv("SECRET_KEY"))
DUREE_S = 8 * 3600
ROLES = {"ADMIN": "admin", "ANALYSTE": "analyste", "RESPONSABLE": "responsable"}
LIBELLES_ROLES = {"admin": "Administrateur", "analyste": "Analyste", "responsable": "Responsable d'agence"}

porteur = HTTPBearer(auto_error=False)


def _b64(octets: bytes) -> str:
    return base64.urlsafe_b64encode(octets).rstrip(b"=").decode()


def creer_jeton(utilisateur_id: int) -> str:
    maintenant = time.time()
    charge = _b64(json.dumps({"uid": utilisateur_id, "iat": round(maintenant, 3),
                              "exp": int(maintenant) + DUREE_S}).encode())
    signature = _b64(hmac.new(CLE, charge.encode(), hashlib.sha256).digest())
    return f"{charge}.{signature}"


def lire_jeton(jeton: str) -> tuple[int, float] | None:
    """Renvoie (identifiant, date d'émission) si le jeton est authentique et non expiré."""
    try:
        charge, signature = jeton.split(".")
        attendu = _b64(hmac.new(CLE, charge.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, attendu):
            return None
        donnees = json.loads(base64.urlsafe_b64decode(charge + "=" * (-len(charge) % 4)))
        return (donnees["uid"], float(donnees.get("iat", 0))) if donnees["exp"] > time.time() else None
    except (ValueError, KeyError, json.JSONDecodeError):
        return None


def vue_utilisateur(u: S.Utilisateur) -> dict:
    role = ROLES[u.role]
    prenom, _, nom = u.nom.partition(" ")
    return {"id": u.utilisateur_id, "prenom": prenom, "nom": nom or prenom, "nomComplet": u.nom, "email": u.email,
            "role": role, "roleLibelle": LIBELLES_ROLES[role], "agence": u.agence_id, "actif": u.actif,
            "derniereConnexion": u.derniere_connexion.isoformat() if u.derniere_connexion else None}


def _revoque(db: Session, uid: int, emis_le: float) -> bool:
    """Un jeton émis avant la dernière déconnexion de l'utilisateur n'est plus valable (déconnexion réelle)."""
    derniere = db.execute(text("SELECT max(horodatage) FROM journaux WHERE utilisateur_id = :u AND action = 'DECONNEXION'"),
                          {"u": uid}).scalar()
    return derniere is not None and datetime.fromtimestamp(emis_le) <= derniere


def utilisateur_courant(cred: HTTPAuthorizationCredentials | None = Depends(porteur),
                        db: Session = Depends(base)) -> S.Utilisateur:
    lu = lire_jeton(cred.credentials) if cred else None
    u = db.get(S.Utilisateur, lu[0]) if lu else None
    if u and _revoque(db, u.utilisateur_id, lu[1]):
        u = None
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
