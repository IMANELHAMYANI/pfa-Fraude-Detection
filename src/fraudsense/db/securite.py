"""Hachage des mots de passe (PBKDF2-SHA256, bibliothèque standard). Un mot de passe n'est jamais stocké en clair."""
import base64
import hashlib
import hmac
import os

ITERATIONS = 200_000


def hacher(mot_de_passe: str) -> str:
    sel = os.urandom(16)
    empreinte = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode(), sel, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${base64.b64encode(sel).decode()}${base64.b64encode(empreinte).decode()}"


def verifier(mot_de_passe: str, stocke: str) -> bool:
    try:
        _, iterations, sel, empreinte = stocke.split("$")
        calcul = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode(), base64.b64decode(sel), int(iterations))
        return hmac.compare_digest(calcul, base64.b64decode(empreinte))
    except (ValueError, TypeError):
        return False
