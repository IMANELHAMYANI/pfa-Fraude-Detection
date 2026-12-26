"""Lien de réponse envoyé au client dans le SMS « Est-ce bien vous ? ».

Le lien contient le numéro de la notification et une signature HMAC (clé ``SECRET_KEY``) : impossible de le
deviner ou de le modifier pour répondre à la place d'un autre client. Il ne sert qu'une fois (une notification
n'accepte qu'une réponse).
"""
import base64
import hashlib
import hmac

from fraudsense.api.securite import CLE


def _signature(notification_id: int) -> str:
    brut = hmac.new(CLE, f"reponse-client:{notification_id}".encode(), hashlib.sha256).digest()[:12]
    return base64.urlsafe_b64encode(brut).decode().rstrip("=")


def creer_jeton(notification_id: int) -> str:
    return f"{notification_id}.{_signature(notification_id)}"


def lire_jeton(jeton: str) -> int | None:
    try:
        nid, signature = jeton.split(".", 1)
        nid = int(nid)
    except (ValueError, AttributeError):
        return None
    return nid if hmac.compare_digest(signature, _signature(nid)) else None
