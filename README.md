# FraudDetection : plateforme intelligente de détection des fraudes bancaires

Projet de fin d'année (PFA), EMSI, 2026-2027, encadré par Prof. Houda Orchi.

FraudDetection compare **chaque opération aux habitudes de son propre client** : montants, heures, bénéficiaires,
rythme du mois. Un moteur hybride (modèle LightGBM + règles métier lisibles) décide de l'action, et l'analyste
voit pourquoi. L'application couvre tout le parcours : détection, dossier d'alerte, SMS au client, réponse du
client depuis son téléphone, décision de l'analyste.

![Dossier d'alerte](docs/captures/03_dossier_alerte.png)

## Résultats

Sur l'année de test 2022, jamais vue pendant l'entraînement (découpage chronologique) :

| Indicateur | Valeur |
|---|---|
| Fraudes détectées | **767 sur 792** (96,8 %) |
| Fausses alertes | **10** sur 160 967 opérations normales |
| PR-AUC | ≈ 0,999 |
| Apport de l'étude temporelle | PR-AUC 0,64 avec les seules informations de l'opération, 0,96 avec les variables temporelles |

## Les données : un jeu hybride Berka + PaySim

- **Comportement normal** : opérations réelles et anonymisées d'une banque tchèque, le jeu
  [Berka (PKDD'99)](https://sorry.vse.cz/~berka/challenge/pkdd1999/berka.htm) : 4 500 comptes,
  1 056 320 opérations de 1993 à 1998. Version utilisée : « The Berka Dataset » sur Kaggle (licence CC0).
- **Fraudes** : scénarios tirés de [PaySim](https://www.kaggle.com/datasets/ealaxi/paysim1)
  (E. A. Lopez-Rojas, A. Elmir, S. Axelsson, 2016), rejoués sur les comptes Berka : 500 attaques
  (virement de la victime vers un compte mule, puis retrait d'espèces), soit 1 845 opérations frauduleuses (0,174 %).
- **Harmonisation** : dates décalées de 24 ans (2017-2022), montants convertis en dirhams (× 0,44), heures
  attribuées selon le profil horaire de PaySim et le créneau habituel de chaque client, ordre des opérations de la
  journée reconstruit à partir des soldes (99,99 % de soldes cohérents), noms de clients fictifs.

La **vérité terrain** sert uniquement à évaluer le système ; l'application ne l'utilise jamais pour détecter.

Les données ne sont pas dans ce dépôt : télécharger Berka et PaySim et placer les fichiers dans
`data/raw/berka/` (`account.csv`, `trans.csv`…) et `data/raw/paysim/`.

## Démarche

| Notebook | Étape |
|---|---|
| `01_exploration_paysim` | profil des fraudes PaySim |
| `02_exploration_berka` | exploration de Berka, ordre des opérations dans la journée |
| `03_harmonisation` | schéma commun, dirhams, dates, heures |
| `04_injection_fraudes` | attaques, comptes mules, recalcul des soldes |
| `05_etude_temporelle` | 31 variables calculées avec le seul passé du client, paiements récurrents, limite mensuelle personnalisée avec saisonnalité |
| `06_graphe_transactionnel` | qui envoie à qui : variables de graphe et outil de visualisation |
| `07_comparaison_modeles` | LightGBM, découpage chronologique, cinq ensembles de variables comparés |
| `08_moteur_alertes` | règles métier + score, niveaux Urgente / Suspecte / Investigation, dossiers par compte |

**Niveaux d'alerte** : *Urgente* (SMS immédiat, opération bloquée), *Suspecte* (le client reçoit « Est-ce bien
vous ? »), *Investigation* (seul l'analyste est prévenu, possible compte relais), *Normale*.

## L'application

| | |
|---|---|
| ![Connexion](docs/captures/01_connexion.png) | ![Tableau de bord](docs/captures/02_tableau_de_bord.png) |
| ![Analyse temporelle](docs/captures/04_analyse_temporelle.png) | ![Graphe transactionnel](docs/captures/05_graphe.png) |
| ![Modèle, règles et seuils](docs/captures/07_admin_detection.png) | <img src="docs/captures/06_reponse_client.png" alt="Réponse du client sur téléphone" width="240"> |

- **Analyste** : alertes, dossier (score, règles, explication SHAP, comparaison aux habitudes), transactions,
  analyse temporelle, graphe transactionnel, envoi du SMS au client, **blocage de la carte et du compte**,
  décision Fraude ou Fausse alerte. Une alerte déclenchée par les règles d'habitude (score du modèle sous son
  seuil) affiche « Règles S1 + S2 » au lieu d'un score trompeur.
- **Administrateur** : utilisateurs, rôles, agences, **import d'un fichier d'opérations réellement analysé**
  (variables, score, règles, dossiers d'alerte transmis aux analystes ; fichier d'exemple fourni), modèle, règles
  et seuils avec simulation
  « et si ? », numéros de téléphone des clients et SMS, journal d'activité.
- **Responsable d'agence** : indicateurs, alertes et notifications de son agence, en lecture seule.
- **Assistant IA** (les trois profils) : un LLM (Groq) répond en français en appelant des outils exécutés avec les
  droits de l'utilisateur ; il n'écrit jamais de SQL. Sans clé Groq, un assistant à base de règles répond.
- **SMS réels** (Infobip) : « Est-ce bien vous ? » avec un lien signé ; le client répond depuis son téléphone et
  le dossier se met à jour en direct ; SMS automatique quand la fraude est confirmée.

## Architecture

```
Interface React (Vite, port 5173)  →  API FastAPI (port 8000)  →  PostgreSQL 16 (Docker, port 5433)
                                          ├── Groq (assistant LLM)
                                          └── Infobip (SMS)
```

Le navigateur ne parle qu'à l'API, en HTTP + JSON ; la base n'est jamais exposée. Détails : [docs/api.md](docs/api.md)
et [docs/base_de_donnees.md](docs/base_de_donnees.md).

## Installation et lancement (Windows, PowerShell)

Prérequis : Python 3.11, Node.js (LTS), Docker Desktop.

```powershell
# 1. Environnement Python
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -e .

# 2. Configuration : copier le modèle, puis remplir .env (jamais envoyé sur GitHub)
copy .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # valeur à mettre dans SECRET_KEY

# 3. Données : exécuter les notebooks 01 à 08 dans l'ordre, puis charger la base
docker compose up -d
python -m fraudsense.db.chargement --reinitialiser

# 4. Interface : une seule fois
cd frontend
npm install
cd ..
```

**Lancement en un clic** : double-cliquer sur `lancer.bat` (Docker, base, API, interface et navigateur), et sur
`arreter.bat` pour tout arrêter. À la main, dans deux terminaux :

```powershell
.venv\Scripts\python.exe -m uvicorn fraudsense.api.main:app --reload --port 8000 --app-dir src
cd frontend; npm run dev
```

Dates de démonstration : les notebooks travaillent sur la chronologie 2017-2022 ; l'application avance ces dates
de 208 semaines (jours de la semaine conservés) pour que les données finissent fin décembre 2026
(`fraudsense.db.decaler_dates`, appliqué une seule fois au démarrage de l'API).

Ouvrir http://localhost:5173. Documentation interactive de l'API : http://localhost:8000/docs.

| Profil | E-mail | Mot de passe |
|---|---|---|
| Analyste | `s.elidrissi@fraudsense.demo` | `demo1234` |
| Administrateur | `y.alaoui@fraudsense.demo` | `demo1234` |
| Responsable d'agence | `s.bennani@fraudsense.demo` | `demo1234` |

Comptes de démonstration uniquement, créés par le chargement de la base.

## Sécurité

Mots de passe hachés (PBKDF2), jetons signés et révoqués à la déconnexion, blocage après 5 échecs de connexion,
contrôle d'accès par rôle dans l'API, journal d'activité, requêtes SQL paramétrées, validation des entrées,
limitation du nombre de requêtes, en-têtes de sécurité (CSP, anti-clickjacking), secrets uniquement dans `.env`.

## Tests

```powershell
pytest -q
```

22 tests sur l'API (base chargée nécessaire). Groq et Infobip y sont remplacés par des faux : aucun appel réel,
aucun SMS envoyé.

## Technologies

Python, pandas, NumPy, LightGBM, scikit-learn, SHAP, NetworkX · PostgreSQL, Docker, SQLAlchemy · FastAPI, Pydantic,
pytest · React, Vite, React Router, Recharts · Groq (LLM) · Infobip (SMS).

## Organisation du dépôt

| Dossier | Contenu |
|---|---|
| `notebooks/` | une étape par notebook (01 → 08) |
| `src/fraudsense/` | code réutilisé par les notebooks et l'API : `data/`, `features/`, `models/`, `scoring/`, `db/`, `api/` |
| `frontend/` | interface React |
| `tests/` | tests de l'API |
| `docs/` | API, base de données, schéma SQL, captures d'écran |
| `reports/` | figures et métriques des notebooks |
| `data/`, `models/` | données et modèles entraînés (non versionnés) |
