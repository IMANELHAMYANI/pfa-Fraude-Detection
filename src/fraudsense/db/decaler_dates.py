"""Dates de démonstration récentes.

Les opérations Berka décalées de 24 ans couvrent 2017-2022 (notebook 03). Pour la démonstration, l'application
les présente comme récentes : toutes les dates des données sont avancées de **208 semaines** (1 456 jours), ce qui
fait finir les opérations le 26/12/2026. Un nombre entier de semaines conserve le jour de la semaine de chaque
opération, et les écarts entre opérations sont inchangés : les variables, les scores et les alertes restent
identiques. Les notebooks et le rapport gardent la chronologie 2017-2022 (apprentissage, validation 2021, test 2022).

Usage, une seule fois sur une base déjà chargée (le chargement applique lui-même ce décalage) :
    python -m fraudsense.db.decaler_dates

Seules les dates issues des données sont décalées (avant 2023) ; les actions réelles faites dans l'application
(décisions, SMS, réponses des clients, journal) gardent leur date.
"""
from datetime import timedelta

from sqlalchemy import text

from fraudsense.db import schema as S
from fraudsense.db.connexion import moteur

DECALAGE = timedelta(weeks=208)
CLE = "decalage_dates_jours"
LIMITE = "2023-06-01"     # dates antérieures : issues des données ; postérieures : actions réelles

# (table, colonne, toutes les lignes ?) : True pour les colonnes qui ne contiennent que des dates des données
COLONNES = [
    ("operations", "horodatage", True), ("attaques", "horodatage", True),
    ("comptes", "date_ouverture", True), ("comptes", "date_carte", True),
    ("alertes", "debut", True), ("alertes", "fin", True), ("alertes", "traitee_le", False),
    ("historique_alertes", "horodatage", False), ("analyses_fraude", "commencee_le", False),
    ("analyses_fraude", "terminee_le", False), ("notifications", "envoyee_le", False),
    ("notifications", "repondue_le", False),
]


def decaler() -> int:
    """Décale les dates une seule fois ; renvoie le nombre de jours appliqué (0 si c'était déjà fait)."""
    with moteur().begin() as c:
        if c.execute(text("SELECT 1 FROM parametres WHERE cle = :c"), {"c": CLE}).scalar():
            return 0
        if c.execute(text("SELECT max(horodatage) FROM operations WHERE source <> 'IMPORT'")).scalar().year >= 2026:
            return 0     # base chargée avec une version qui applique déjà le décalage
        jours = DECALAGE.days
        for table, colonne, toutes in COLONNES:
            condition = "" if toutes else f" WHERE {colonne} < '{LIMITE}'"
            c.execute(text(f"UPDATE {table} SET {colonne} = {colonne} + interval '{jours} days'{condition}"))
        c.execute(S.Parametre.__table__.insert(), [{"cle": CLE, "valeur": {"jours": jours}}])
        return jours


if __name__ == "__main__":
    n = decaler()
    print(f"Dates avancées de {n} jours." if n else "Les dates étaient déjà à jour : rien à faire.")
