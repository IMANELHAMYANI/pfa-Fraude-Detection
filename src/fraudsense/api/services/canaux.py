"""Canaux d'envoi des notifications (patron « Stratégie »).

``CanalEnvoi`` définit une seule opération, ``envoyer(numero, texte)``. Deux implémentations :
- ``SmsInfobip`` : vrai SMS via l'API Infobip (compte d'essai : uniquement vers le numéro vérifié) ;
- ``SmsSimule`` : rien ne part, l'envoi est seulement enregistré (comportement par défaut).

En production, la banque brancherait ici son propre fournisseur SMS : seule une classe change.

Configuration (fichier ``.env``, jamais sur GitHub) :
    INFOBIP_API_KEY=...            clé API Infobip
    INFOBIP_BASE_URL=xxxxx.api.infobip.com
    INFOBIP_EXPEDITEUR=            (facultatif) nom d'expéditeur ; vide = expéditeur de test d'Infobip
    SMS_NUMERO_DEMO=06 12 34 56 78 numéro qui reçoit les SMS du compte de démonstration (le vôtre)
    SMS_MAX_PAR_JOUR=10            garde-fou : l'essai Infobip ne compte que quelques SMS gratuits
    APP_URL_PUBLIQUE=              (facultatif) adresse de l'interface vue depuis le téléphone
"""
import os
import re
import socket
import unicodedata
from dataclasses import dataclass

import httpx


@dataclass
class ResultatEnvoi:
    statut: str               # ACCEPTE, ECHEC, SIMULE
    fournisseur: str
    reference: str | None = None
    erreur: str | None = None


class CanalEnvoi:
    fournisseur = "?"

    def envoyer(self, numero: str, texte: str) -> ResultatEnvoi:
        raise NotImplementedError


class SmsSimule(CanalEnvoi):
    fournisseur = "SIMULATION"

    def envoyer(self, numero: str, texte: str) -> ResultatEnvoi:
        return ResultatEnvoi("SIMULE", self.fournisseur)


class SmsInfobip(CanalEnvoi):
    fournisseur = "INFOBIP"

    def __init__(self, cle: str, base_url: str, expediteur: str | None = None):
        self.cle, self.expediteur = cle, expediteur
        base = base_url.strip().rstrip("/")
        self.url = (base if re.match(r"^https?://", base) else "https://" + base) + "/sms/2/text/advanced"

    def envoyer(self, numero: str, texte: str) -> ResultatEnvoi:
        message = {"destinations": [{"to": numero}], "text": texte}
        if self.expediteur:
            message["from"] = self.expediteur
        try:
            r = httpx.post(self.url, json={"messages": [message]}, timeout=20,
                           headers={"Authorization": f"App {self.cle}", "Accept": "application/json"})
        except httpx.HTTPError:
            return ResultatEnvoi("ECHEC", self.fournisseur, erreur="Infobip injoignable (connexion Internet ?)")
        if r.status_code >= 400:
            detail = r.text[:200]
            if r.status_code == 401:
                detail = "clé Infobip refusée (vérifiez INFOBIP_API_KEY et INFOBIP_BASE_URL)"
            return ResultatEnvoi("ECHEC", self.fournisseur, erreur=f"{r.status_code} : {detail}")
        m = (r.json().get("messages") or [{}])[0]
        groupe = (m.get("status") or {}).get("groupName", "")
        if groupe == "REJECTED":
            return ResultatEnvoi("ECHEC", self.fournisseur, m.get("messageId"),
                                 (m.get("status") or {}).get("description", "message refusé par Infobip"))
        return ResultatEnvoi("ACCEPTE", self.fournisseur, m.get("messageId"))


# --- Configuration -----------------------------------------------------------------------------------------
def normaliser_numero(numero: str | None) -> str | None:
    """« 06 12 34 56 78 », « +212 612 345 678 » → « 212612345678 » (format international attendu)."""
    chiffres = re.sub(r"\D", "", numero or "")
    if not chiffres:
        return None
    if chiffres.startswith("00"):
        chiffres = chiffres[2:]
    if chiffres.startswith("0"):
        chiffres = "212" + chiffres[1:]
    return chiffres if 10 <= len(chiffres) <= 15 else None


def masquer(numero: str | None) -> str:
    if not numero:
        return "—"
    return f"+{numero[:3]} {numero[3]}•• ••• •{numero[-2:]}"


def ip_locale() -> str:
    """Adresse de l'ordinateur sur le Wi-Fi (pour que le téléphone ouvre le lien de réponse)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))       # aucun paquet n'est envoyé : sert seulement à choisir l'interface
            return s.getsockname()[0]
    except OSError:
        return "localhost"


def configuration() -> dict:
    cle, base = os.getenv("INFOBIP_API_KEY", "").strip(), os.getenv("INFOBIP_BASE_URL", "").strip()
    numero = normaliser_numero(os.getenv("SMS_NUMERO_DEMO"))
    return {
        "infobip": bool(cle and base), "cle": cle, "base": base,
        "expediteur": os.getenv("INFOBIP_EXPEDITEUR", "").strip() or None,
        "numero": numero, "numeroMasque": masquer(numero),
        "maxParJour": int(os.getenv("SMS_MAX_PAR_JOUR", "10") or 10),
        "urlPublique": (os.getenv("APP_URL_PUBLIQUE", "").strip() or f"http://{ip_locale()}:5173").rstrip("/"),
    }


def canal_sms(config: dict | None = None) -> CanalEnvoi:
    c = config or configuration()
    return SmsInfobip(c["cle"], c["base"], c["expediteur"]) if c["infobip"] and c["numero"] else SmsSimule()


GSM_GARDES = set("éèùìòàÉÇüöäñÑÜÖÄ")


def texte_gsm(texte: str) -> str:
    """Garde le SMS dans l'alphabet GSM (160 caractères par SMS au lieu de 70) : retire les autres accents."""
    sortie = []
    for c in texte:
        if ord(c) < 128 or c in GSM_GARDES:
            sortie.append(c)
        else:
            base = unicodedata.normalize("NFD", c)[0]
            sortie.append(base if ord(base) < 128 else "")
    return re.sub(r"[  ]", " ", "".join(sortie))
