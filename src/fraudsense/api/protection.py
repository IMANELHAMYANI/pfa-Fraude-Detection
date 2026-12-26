"""Protections HTTP de l'API : limitation du nombre de requêtes et en-têtes de sécurité.

Limitation (fenêtre glissante d'une minute, par adresse IP, en mémoire) :
- toute l'API : ``LIMITE_REQUETES_MINUTE`` (600 par défaut, large pour l'interface qui rafraîchit) ;
- page publique de réponse du client : 30 par minute (lien ouvert depuis un SMS, sans connexion) ;
- questions à l'assistant : 20 par minute (chaque question coûte un appel au LLM).
Au-delà : 429 « Trop de requêtes », avec l'en-tête ``Retry-After``.
En production, derrière plusieurs serveurs, on mettrait ces compteurs dans Redis ou dans le proxy (Nginx).
"""
import os
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

FENETRE_S = 60
DOCUMENTATION = ("/docs", "/redoc", "/openapi.json")


def _limites() -> list[tuple[str, str | None, int]]:
    """(nom, préfixe de chemin ou None pour tout, nombre max par minute) — la plus stricte s'applique en premier."""
    return [
        ("public", "/api/public/", int(os.getenv("LIMITE_PUBLIC_MINUTE", "30"))),
        ("assistant", "/api/assistant/conversations/", int(os.getenv("LIMITE_ASSISTANT_MINUTE", "20"))),
        ("api", None, int(os.getenv("LIMITE_REQUETES_MINUTE", "600"))),
    ]


class LimiteRequetes(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.historique: dict[tuple[str, str], deque] = defaultdict(deque)

    def _depasse(self, cle: tuple[str, str], maximum: int, maintenant: float) -> int | None:
        q = self.historique[cle]
        while q and q[0] <= maintenant - FENETRE_S:
            q.popleft()
        if len(q) >= maximum:
            return int(q[0] + FENETRE_S - maintenant) + 1
        q.append(maintenant)
        return None

    async def dispatch(self, request: Request, call_next):
        chemin = request.url.path
        if not chemin.startswith("/api") or request.method == "OPTIONS":
            return await call_next(request)
        ip = request.client.host if request.client else "inconnue"
        maintenant = time.monotonic()
        for nom, prefixe, maximum in _limites():
            if prefixe and not chemin.startswith(prefixe):
                continue
            # l'assistant ne compte que les questions envoyées, pas la lecture des conversations
            if nom == "assistant" and not (request.method == "POST" and chemin.endswith("/messages")):
                continue
            attente = self._depasse((nom, ip), maximum, maintenant)
            if attente is not None:
                return JSONResponse({"detail": f"Trop de requêtes. Réessayez dans {attente} s."}, status_code=429,
                                    headers={"Retry-After": str(attente)})
        return await call_next(request)


class EnTetesSecurite(BaseHTTPMiddleware):
    """En-têtes ajoutés à chaque réponse de l'API."""

    async def dispatch(self, request: Request, call_next):
        r = await call_next(request)
        r.headers["X-Content-Type-Options"] = "nosniff"          # le navigateur ne devine pas le type du contenu
        r.headers["X-Frame-Options"] = "DENY"                    # pas d'affichage dans un cadre (clickjacking)
        r.headers["Referrer-Policy"] = "no-referrer"             # ne pas transmettre l'adresse d'origine
        r.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if not request.url.path.startswith(DOCUMENTATION):
            # l'API ne renvoie que du JSON : aucune ressource à charger, rien à exécuter
            r.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        if request.url.path.startswith("/api"):
            r.headers["Cache-Control"] = "no-store"              # données bancaires : jamais en cache
        return r
