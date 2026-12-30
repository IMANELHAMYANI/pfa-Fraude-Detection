# API FraudDetection

FastAPI + PostgreSQL. Code : `src/fraudsense/api/`. Documentation interactive : http://localhost:8000/docs

```powershell
uvicorn fraudsense.api.main:app --reload --port 8000
```

Au démarrage, l'API ajoute les colonnes manquantes (téléphone des clients, blocage des comptes) et avance une seule fois
les dates des données de 208 semaines (`fraudsense.db.decaler_dates`).

## Organisation

| Dossier | Contenu |
|---|---|
| `main.py` | création de l'application, CORS, protections HTTP, inclusion des routes, ajout des tables et colonnes manquantes au démarrage |
| `protection.py` | limitation du nombre de requêtes (429) et en-têtes de sécurité |
| `securite.py` | jeton signé (HMAC-SHA256, valable 8 h, révoqué à la déconnexion), clé `SECRET_KEY` obligatoire, contrôle d'accès par rôle, journalisation des refus |
| `dependances.py` | session de base de données par requête, pagination, conversions JSON |
| `routes/` | une route par domaine (voir ci-dessous) |
| `services/` | les services du diagramme de classes : `GrapheTransactionnel`, `AssistantConversationnel` (règles), `AssistantLLM` (Groq + outils), `ServiceNotification`, canaux d'envoi `CanalEnvoi` / `SmsInfobip`, liens signés de réponse du client, analyse temporelle d'un compte, journal |

## Points d'accès

| Méthode et adresse | Rôle | Description |
|---|---|---|
| `POST /api/auth/connexion` | tous | connexion par e-mail et mot de passe → jeton ; blocage 15 min après 5 échecs |
| `GET /api/auth/moi` · `POST /api/auth/deconnexion` | tous | profil ; déconnexion réelle (le jeton est ensuite refusé) |
| `POST /api/auth/mot-de-passe-oublie` | public | demande de réinitialisation, visible par l'administrateur (même réponse que le compte existe ou non) |
| `GET /api/sante` | public | état de l'API et date de référence (31/12/2022) |
| `GET /api/agences` · `/api/utilisateurs/annuaire` · `/api/regles` · `/api/libelles` | tous | référentiel |
| `GET /api/tableau-de-bord/a-suivre` | analyste, responsable | réponses « ce n'est pas moi » sur des dossiers ouverts, dossiers en cours de l'analyste connecté, comptes bloqués |
| `GET /api/tableau-de-bord?mois=12` | tous | indicateurs, alertes par niveau, statut, agence et mois, règles déclenchées |
| `GET /api/transactions` | analyste | recherche filtrée (texte, type, canal, niveau, compte, période, montant) et paginée |
| `GET /api/transactions/{id}` | analyste | détail, prédiction, règles déclenchées, explication SHAP |
| `GET /api/alertes` | analyste, responsable | liste filtrée (statut, niveau, agence, période) et paginée |
| `GET /api/alertes/{id}` | analyste, responsable | dossier complet : opérations, explications, historique, analyses, notifications |
| `PATCH /api/alertes/{id}` | analyste | prise en charge, confirmation ou rejet, commentaire ; si fraude confirmée, SMS automatique au client |
| `POST /api/alertes/{id}/notifier-client` | analyste | envoie (ou renvoie) le SMS de l'alerte au numéro du titulaire |
| `POST /api/alertes/{id}/bloquer` · `POST /api/alertes/{id}/debloquer` | analyste | bloque (ou débloque) la carte et les opérations sortantes du compte ; tracé dans l'historique et le journal ; un débit importé sur un compte bloqué est refusé |
| `GET /api/comptes/{numero}` | analyste | fiche du compte |
| `GET /api/comptes/{numero}/graphe` | analyste | sous-graphe filtrable (profondeur, période, montant, sans récurrents, sans espèces) |
| `GET /api/comptes/{numero}/temporel` | analyste | habitudes, série mensuelle avec limite personnalisée, série journalière, heures, paiements récurrents |
| `GET /api/comportements` | analyste | comptes ayant déclenché des règles sur la période |
| `GET /api/notifications` | analyste, responsable | notifications envoyées et réponses des clients |
| `GET /api/public/reponse/{lien}` · `POST …` | public (lien signé) | page ouverte par le client depuis son SMS : il répond « C'est moi » ou « Ce n'est pas moi » (une seule fois) |
| `GET /api/assistant/statut` | tous | mode de l'assistant : LLM Groq (si une clé est configurée) ou règles |
| `GET/POST /api/assistant/conversations` · `GET/POST …/{id}/messages` | tous | assistant conversationnel (LLM avec appel d'outils, ou règles en secours) |
| `GET/POST/PATCH /api/admin/utilisateurs` | administrateur | gestion des utilisateurs |
| `GET /api/admin/journaux` | administrateur | journal d'activité |
| `GET /api/admin/modele` · `PATCH /api/admin/regles/{code}` · `PUT /api/admin/parametres/seuils` | administrateur | modèle, règles, seuils |
| `POST /api/admin/detection/simulation` | administrateur | « et si ? » : répartition des niveaux avec d'autres seuils ou règles |
| `GET /api/admin/importations` · `POST /api/admin/importations/verifier` | administrateur | historique ; contrôle qualité d'un CSV sans rien importer |
| `POST /api/admin/importations` | administrateur | importe et analyse un CSV : soldes, virements reçus chez les bénéficiaires internes, variables temporelles et de graphe, score, règles actives, niveaux, explication SHAP, dossiers d'alerte (service `import_operations`) |
| `GET /api/admin/sms` · `PUT /api/admin/clients/telephone` · `POST /api/admin/sms/test` | administrateur | service SMS, numéros de téléphone des clients, SMS de test, derniers envois |

## Règles de sécurité

- Un **responsable d'agence** ne voit que les alertes, notifications et indicateurs de son agence ; une alerte
  d'une autre agence lui renvoie 404.
- Toute tentative d'accès refusée (403) est enregistrée dans le journal.
- La **vérité terrain** (`verite_terrain`, `attaques`) n'est jamais lue par l'API.
- Chaque décision sur une alerte est tracée dans `historique_alertes`, `analyses_fraude` et `journaux`.
- **Injections** : toutes les valeurs reçues passent par des paramètres liés SQLAlchemy ; le tri n'accepte qu'une
  liste fermée ; les corps de requête sont validés par Pydantic.
- **Assistant LLM** : le modèle ne fait qu'appeler des outils, exécutés par l'API avec les droits de l'utilisateur ;
  il n'écrit jamais de SQL. Sans clé Groq ou si Groq ne répond pas, l'assistant à base de règles répond.
- **SMS** : envoyés au numéro du titulaire (`clients.telephone`) via Infobip ; lien de réponse signé (HMAC) et à usage
  unique ; quota journalier (`SMS_MAX_PAR_JOUR`) ; aucun SMS pendant une investigation ; chaque envoi dans
  `envois_messages`.
- **Protections HTTP** : limite de requêtes par adresse et par minute (600 pour l'API, 30 pour la page publique,
  20 questions à l'assistant), en-têtes `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`,
  `Content-Security-Policy`, `Cache-Control: no-store`.
- **Clé secrète** : l'API refuse de démarrer si `SECRET_KEY` est absente, trop courte ou laissée à sa valeur d'exemple.

## Configuration (`.env`)

| Variable | Rôle |
|---|---|
| `DATABASE_URL` | adresse PostgreSQL |
| `SECRET_KEY` | clé qui signe les jetons et les liens de réponse (obligatoire, ≥ 32 caractères) |
| `GROQ_API_KEY`, `GROQ_MODELE` | assistant LLM (facultatif) |
| `INFOBIP_API_KEY`, `INFOBIP_BASE_URL`, `SMS_MAX_PAR_JOUR` | SMS aux clients (facultatif) |
| `APP_URL_PUBLIQUE` | adresse de l'interface vue depuis le téléphone du client (par défaut `http://<IP du PC>:5173`) |
| `LIMITE_REQUETES_MINUTE`, `LIMITE_PUBLIC_MINUTE`, `LIMITE_ASSISTANT_MINUTE` | limites de requêtes |

## Tests

```powershell
pytest -q        # 22 tests, base chargée nécessaire ; Groq et Infobip sont remplacés par des faux, sans Internet
```
