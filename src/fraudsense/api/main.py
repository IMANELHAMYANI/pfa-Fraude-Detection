"""API FraudSense (FastAPI + PostgreSQL).

Lancement, à la racine du projet (base Docker démarrée et chargée) :
    uvicorn fraudsense.api.main:app --reload --port 8000
Documentation interactive : http://localhost:8000/docs

Comptes de démonstration (mot de passe « demo1234 ») : y.alaoui@fraudsense.demo (administrateur),
s.elidrissi@fraudsense.demo (analyste), s.bennani@fraudsense.demo (responsable de l'agence AG01).
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from fraudsense.api.routes import (admin, alertes, assistant, auth, comptes, notifications, public, referentiel,
                                   tableau_de_bord, transactions)
from fraudsense.db import schema as S
from fraudsense.db.connexion import moteur

app = FastAPI(
    title="FraudSense API", version="2.0.0",
    description="Plateforme intelligente de détection des fraudes bancaires : opérations Berka réelles, fraudes "
                "PaySim rejouées, étude temporelle, graphe transactionnel, moteur d'alertes hybride.")

app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])

for module in (auth, referentiel, tableau_de_bord, transactions, alertes, comptes, notifications, assistant, admin,
               public):
    app.include_router(module.routeur)


# Crée les tables ajoutées depuis le chargement de la base (ex. ``envois_messages``) sans toucher aux données
S.Base.metadata.create_all(moteur(), checkfirst=True)
