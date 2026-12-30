"""API FraudDetection (FastAPI + PostgreSQL).

Lancement, à la racine du projet (base Docker démarrée et chargée) :
    uvicorn fraudsense.api.main:app --reload --port 8000
Documentation interactive : http://localhost:8000/docs

Comptes de démonstration (mot de passe « demo1234 ») : y.alaoui@fraudsense.demo (administrateur),
s.elidrissi@fraudsense.demo (analyste), s.bennani@fraudsense.demo (responsable de l'agence AG01).
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from fraudsense.api.protection import EnTetesSecurite, LimiteRequetes
from fraudsense.api.routes import (admin, alertes, assistant, auth, comptes, notifications, public, referentiel,
                                   tableau_de_bord, transactions)
from sqlalchemy import text

from fraudsense.db import decaler_dates, schema as S
from fraudsense.db.connexion import moteur

app = FastAPI(
    title="FraudDetection API", version="2.0.0",
    description="Plateforme intelligente de détection des fraudes bancaires : opérations Berka réelles, fraudes "
                "PaySim rejouées, étude temporelle, graphe transactionnel, moteur d'alertes hybride.")

app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"])
app.add_middleware(LimiteRequetes)      # 429 au-delà du nombre de requêtes autorisé par minute
app.add_middleware(EnTetesSecurite)     # en-têtes de sécurité sur chaque réponse

for module in (auth, referentiel, tableau_de_bord, transactions, alertes, comptes, notifications, assistant, admin,
               public):
    app.include_router(module.routeur)


# Ajoute ce qui est apparu depuis le chargement de la base, sans toucher aux données :
# tables nouvelles (ex. ``envois_messages``), colonnes ``clients.telephone`` et blocage des comptes,
# puis dates de démonstration récentes (une seule fois, voir ``fraudsense.db.decaler_dates``)
S.Base.metadata.create_all(moteur(), checkfirst=True)
with moteur().begin() as _c:
    _c.execute(text("ALTER TABLE clients ADD COLUMN IF NOT EXISTS telephone varchar(20)"))
    _c.execute(text("ALTER TABLE comptes ADD COLUMN IF NOT EXISTS bloque boolean NOT NULL DEFAULT false"))
    _c.execute(text("ALTER TABLE comptes ADD COLUMN IF NOT EXISTS bloque_le timestamp"))
    _c.execute(text("ALTER TABLE comptes ADD COLUMN IF NOT EXISTS bloque_par integer "
                    "REFERENCES utilisateurs (utilisateur_id)"))
    _c.execute(text("ALTER TABLE comptes ADD COLUMN IF NOT EXISTS motif_blocage varchar(200)"))
    # Nom de l'application : FraudDetection (les messages déjà enregistrés reprennent le nouveau nom)
    _c.execute(text("UPDATE notifications SET message = replace(message, 'FraudSense', 'FraudDetection') "
                    "WHERE message LIKE 'FraudSense%'"))
decaler_dates.decaler()
