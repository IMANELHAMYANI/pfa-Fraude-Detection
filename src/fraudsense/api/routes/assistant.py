"""Assistant conversationnel : conversations et messages de l'utilisateur connecté."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from fraudsense.api.dependances import base, json_ok
from fraudsense.api.securite import TOUS
from fraudsense.api.services.assistant_conversationnel import AIDE
from fraudsense.api.services.assistant_llm import assistant_pour, configuration
from fraudsense.db import schema as S

routeur = APIRouter(prefix="/api/assistant", tags=["Assistant conversationnel"])


def _vue_message(m: S.Message) -> dict:
    return json_ok({"id": m.message_id, "auteur": m.auteur, "contenu": m.contenu, "donnees": m.donnees,
                    "date": m.cree_le})


def _conversation(db: Session, u: S.Utilisateur, cid: int) -> S.Conversation:
    c = db.get(S.Conversation, cid)
    if not c or c.utilisateur_id != u.utilisateur_id:
        raise HTTPException(404, "Conversation introuvable")
    return c


@routeur.get("/statut")
def statut(u: S.Utilisateur = Depends(TOUS)):
    """Mode de l'assistant : LLM Groq (si une clé est configurée) ou règles. La clé n'est jamais renvoyée."""
    c = configuration()
    return {"mode": "llm" if c["actif"] else "regles", "fournisseur": "Groq" if c["actif"] else None,
            "modele": c["modele"] if c["actif"] else None}


@routeur.get("/conversations")
def conversations(u: S.Utilisateur = Depends(TOUS), db: Session = Depends(base)):
    cs = (db.query(S.Conversation).filter_by(utilisateur_id=u.utilisateur_id)
          .order_by(S.Conversation.creee_le.desc()).all())
    return [json_ok({"id": c.conversation_id, "titre": c.titre, "date": c.creee_le}) for c in cs]


class NouvelleConversation(BaseModel):
    titre: str = Field("Nouvelle conversation", max_length=120)


@routeur.post("/conversations", status_code=201)
def creer(corps: NouvelleConversation, u: S.Utilisateur = Depends(TOUS), db: Session = Depends(base)):
    c = S.Conversation(utilisateur_id=u.utilisateur_id, titre=corps.titre)
    db.add(c)
    db.flush()
    accueil = ("Bonjour ! Posez-moi vos questions en français sur les alertes, les comptes, les opérations, "
               "les règles ou le modèle. Je consulte la base avec vos droits." if configuration()["actif"]
               else "Bonjour ! " + AIDE)
    db.add(S.Message(conversation_id=c.conversation_id, auteur="ASSISTANT", contenu=accueil))
    db.commit()
    return {"id": c.conversation_id, "titre": c.titre}


@routeur.get("/conversations/{cid}/messages")
def messages(cid: int, u: S.Utilisateur = Depends(TOUS), db: Session = Depends(base)):
    _conversation(db, u, cid)
    ms = db.query(S.Message).filter_by(conversation_id=cid).order_by(S.Message.message_id).all()
    return [_vue_message(m) for m in ms]


class Question(BaseModel):
    contenu: str = Field(min_length=1, max_length=1000)


@routeur.post("/conversations/{cid}/messages")
def poser(cid: int, corps: Question, u: S.Utilisateur = Depends(TOUS), db: Session = Depends(base)):
    c = _conversation(db, u, cid)
    reponse = assistant_pour(db, u).repondre(c, corps.contenu.strip())
    db.commit()
    return _vue_message(reponse)
