# API FraudSense

FastAPI + PostgreSQL. Code : `src/fraudsense/api/`. Documentation interactive : http://localhost:8000/docs

```powershell
uvicorn fraudsense.api.main:app --reload --port 8000
```

## Organisation

| Dossier | Contenu |
|---|---|
| `main.py` | création de l'application, CORS, inclusion des routes |
| `securite.py` | jeton signé (HMAC-SHA256, valable 8 h), contrôle d'accès par rôle, journalisation des refus |
| `dependances.py` | session de base de données par requête, pagination, conversions JSON |
| `routes/` | une route par domaine (voir ci-dessous) |
| `services/` | les services du diagramme de classes : `GrapheTransactionnel`, `AssistantConversationnel`, `ServiceNotification`, plus l'analyse temporelle d'un compte et le journal |

## Points d'accès

| Méthode et adresse | Rôle | Description |
|---|---|---|
| `POST /api/auth/connexion` | tous | connexion par e-mail et mot de passe → jeton |
| `GET /api/auth/moi` · `POST /api/auth/deconnexion` | tous | profil, déconnexion |
| `GET /api/sante` | public | état de l'API et date de référence (31/12/2022) |
| `GET /api/agences` · `/api/utilisateurs/annuaire` · `/api/regles` · `/api/libelles` | tous | référentiel |
| `GET /api/tableau-de-bord?mois=12` | tous | indicateurs, alertes par niveau, statut, agence et mois, règles déclenchées |
| `GET /api/transactions` | analyste | recherche filtrée (texte, type, canal, niveau, compte, période, montant) et paginée |
| `GET /api/transactions/{id}` | analyste | détail, prédiction, règles déclenchées, explication SHAP |
| `GET /api/alertes` | analyste, responsable | liste filtrée (statut, niveau, agence, période) et paginée |
| `GET /api/alertes/{id}` | analyste, responsable | dossier complet : opérations, explications, historique, analyses, notifications |
| `PATCH /api/alertes/{id}` | analyste | prise en charge, confirmation ou rejet, commentaire |
| `GET /api/comptes/{numero}` | analyste | fiche du compte |
| `GET /api/comptes/{numero}/graphe` | analyste | sous-graphe filtrable (profondeur, période, montant, sans récurrents, sans espèces) |
| `GET /api/comptes/{numero}/temporel` | analyste | habitudes, série mensuelle avec limite personnalisée, série journalière, heures, paiements récurrents |
| `GET /api/comportements` | analyste | comptes ayant déclenché des règles sur la période |
| `GET /api/notifications` | analyste, responsable | notifications envoyées et réponses des clients |
| `POST /api/notifications/{id}/reponse` | analyste | simule la réponse du client à « Est-ce bien vous ? » |
| `GET/POST /api/assistant/conversations` · `GET/POST …/{id}/messages` | tous | assistant conversationnel |
| `GET/POST/PATCH /api/admin/utilisateurs` | administrateur | gestion des utilisateurs |
| `GET /api/admin/journaux` | administrateur | journal d'activité |
| `GET /api/admin/modele` · `PATCH /api/admin/regles/{code}` · `PUT /api/admin/parametres/seuils` | administrateur | modèle, règles, seuils |
| `POST /api/admin/detection/simulation` | administrateur | « et si ? » : répartition des niveaux avec d'autres seuils ou règles |
| `GET /api/admin/importations` · `POST /api/admin/importations/verifier` | administrateur | importations et contrôle qualité d'un CSV |

## Règles de sécurité

- Un **responsable d'agence** ne voit que les alertes, notifications et indicateurs de son agence ; une alerte
  d'une autre agence lui renvoie 404.
- Toute tentative d'accès refusée (403) est enregistrée dans le journal.
- La **vérité terrain** (`verite_terrain`, `attaques`) n'est jamais lue par l'API.
- Chaque décision sur une alerte est tracée dans `historique_alertes`, `analyses_fraude` et `journaux`.

## Tests

```powershell
pytest tests -q        # 13 tests, base chargée nécessaire
```
