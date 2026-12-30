# Base de données FraudDetection (PostgreSQL 16)

La base est lancée avec Docker (`docker-compose.yml`) et remplie à partir des résultats des notebooks
par `python -m fraudsense.db.chargement`. Le schéma est défini dans `src/fraudsense/db/schema.py`.
Le script SQL équivalent est dans `docs/schema.sql`.

## Mise en route

```powershell
copy .env.example .env                                # une seule fois
docker compose up -d                                  # démarre PostgreSQL (port 5433) et Adminer (port 8080)
python -m fraudsense.db.chargement --reinitialiser    # crée les tables et charge les données (≈ 3 min)
```

Pour consulter la base dans le navigateur : http://localhost:8080. Choisir **PostgreSQL**, serveur
`postgres`, utilisateur `fraudsense`, mot de passe `fraudsense`, base `fraudsense`.

## Correspondance avec le diagramme de classes

| Classe du diagramme | Table | Remarque |
|---|---|---|
| Utilisateur, Administrateur, Analyste, ResponsableAgence | `utilisateurs` | héritage en une seule table : la colonne `role` indique la sous-classe ; `agence_id` n'est rempli que pour un responsable d'agence |
| ClientBancaire | `clients` | + `acces_comptes` (titulaire ou mandataire d'un compte) ; noms fictifs (Berka est anonyme) ; `telephone` pour les SMS |
| CompteBancaire | `comptes` | + `agences` ; `bloque`, `bloque_le`, `bloque_par`, `motif_blocage` : blocage décidé par un analyste |
| ImportationTransaction | `importations_transactions` | chaque import de fichier ; les opérations elles-mêmes sont dans `operations` |
| ModeleIA | `modeles` | version, algorithme, seuil, métriques, variables |
| Prediction | `predictions` | score, niveau et règles déclenchées pour chaque opération scorée |
| Alerte | `alertes` | un dossier ; ses opérations dans `alerte_operations` |
| HistoriqueAlerte | `historique_alertes` | chaque changement de statut : qui, quand, pourquoi |
| AnalyseFraude | `analyses_fraude` | décision et justification de l'analyste |
| Notification | `notifications` | message au client et sa réponse |
| EnvoiMessage | `envois_messages` | chaque envoi réel d'une notification par SMS : destinataire masqué, texte, résultat du fournisseur |
| Conversation, Message | `conversations`, `messages` | échanges avec l'assistant |
| AssistantConversationnel, AssistantLLM, GrapheTransactionnel, ServiceNotification, CanalEnvoi (SmsInfobip) | — | **services** de l'API (classes Python) : ils agissent sur les tables ci-dessus et n'ont pas de données propres |

Tables ajoutées pour le fonctionnement : `agences`, `acces_comptes`, `alerte_operations`, `regles`, `parametres`,
`journaux`, et pour l'évaluation uniquement `verite_terrain` et `attaques`.

## Les tables

22 tables. Au démarrage, l'API ajoute ce qui manquerait à une base chargée plus tôt (table `envois_messages`,
colonne `clients.telephone`) sans toucher aux données. Pour donner des noms fictifs aux clients d'une base déjà
chargée : `python -m fraudsense.db.noms_clients`.

| Groupe | Table | Contenu | Lignes |
|---|---|---|---|
| Banque | `agences` | 77 agences (une par district Berka) | 77 |
| | `clients` | clients Berka et titulaires des comptes mules (noms fictifs, téléphone facultatif) | 5 679 |
| | `comptes` | comptes, agence, titulaire, carte, crédit, blocage | 4 810 |
| | `acces_comptes` | qui peut agir sur quel compte (titulaire, mandataire) | 5 679 |
| | `operations` | toutes les opérations (données brutes) | 1 058 975 |
| | `importations_transactions` | imports de fichiers d'opérations | 1 |
| Détection | `modeles` | versions du modèle, métriques, variables | 1 |
| | `predictions` | score, niveau et motifs des opérations des clients ; explication SHAP pour les 6 443 opérations en alerte | 537 469 |
| | `alertes` | dossiers d'alerte (niveau, statut, analyste assigné) | 5 547 |
| | `alerte_operations` | opérations de chaque dossier | 6 443 |
| | `historique_alertes` | changements de statut des alertes | 12 401 |
| | `analyses_fraude` | décisions des analystes | 1 356 |
| | `notifications` | messages au titulaire et réponses « Est-ce bien vous ? » | 4 669 |
| | `envois_messages` | envois réels par SMS (Infobip) et leur résultat | — |
| | `regles` | les 9 règles métier (U1-U2, S1-S5, I1-I2), activables | 9 |
| | `parametres` | seuils du moteur | 2 |
| Application | `utilisateurs` | administrateur, analystes, responsables d'agence | 7 |
| | `conversations`, `messages` | échanges avec l'assistant (un exemple chargé) | 1 / 2 |
| | `journaux` | journal d'activité (connexions, décisions, accès refusés) | — |
| Évaluation | `verite_terrain` | fraude ou non pour chaque opération (jamais exposé par l'API) | 1 058 975 |
| | `attaques` | les 500 attaques injectées | 500 |

## Diagramme entité-association

```mermaid
erDiagram
    AGENCES ||--o{ COMPTES : "gère"
    AGENCES ||--o{ CLIENTS : "rattache"
    AGENCES ||--o{ UTILISATEURS : "responsable de"
    CLIENTS ||--o{ COMPTES : "titulaire de"
    CLIENTS ||--o{ ACCES_COMPTES : "a accès"
    COMPTES ||--o{ ACCES_COMPTES : "accessible par"
    COMPTES ||--o{ OPERATIONS : "enregistre"
    UTILISATEURS ||--o{ IMPORTATIONS_TRANSACTIONS : "importe"
    OPERATIONS ||--o| PREDICTIONS : "évaluée par"
    MODELES ||--o{ PREDICTIONS : "produit"
    COMPTES ||--o{ ALERTES : "concerne"
    ALERTES ||--|{ ALERTE_OPERATIONS : "regroupe"
    OPERATIONS ||--o{ ALERTE_OPERATIONS : "figure dans"
    ALERTES ||--|{ HISTORIQUE_ALERTES : "trace"
    ALERTES ||--o{ ANALYSES_FRAUDE : "analysée dans"
    UTILISATEURS ||--o{ ANALYSES_FRAUDE : "rédige"
    ALERTES ||--o{ NOTIFICATIONS : "déclenche"
    NOTIFICATIONS ||--o{ ENVOIS_MESSAGES : "envoyée par"
    CLIENTS ||--o{ NOTIFICATIONS : "reçoit"
    UTILISATEURS ||--o{ CONVERSATIONS : "ouvre"
    CONVERSATIONS ||--|{ MESSAGES : "contient"
    UTILISATEURS ||--o{ JOURNAUX : "génère"

    OPERATIONS {
        string operation_id PK
        int compte_id FK
        datetime horodatage
        string type_operation
        decimal montant
        decimal solde_avant
        decimal solde_apres
    }
    PREDICTIONS {
        bigint prediction_id PK
        string operation_id FK
        string modele_version FK
        float score
        string niveau
        string motifs
    }
    ALERTES {
        string alerte_id PK
        int compte_id FK
        string niveau
        string statut
        datetime debut
        decimal montant_total
        float score_max
        int analyste_id FK
    }
    HISTORIQUE_ALERTES {
        bigint historique_id PK
        string alerte_id FK
        string statut_avant
        string statut_apres
        string origine
        datetime horodatage
    }
    ANALYSES_FRAUDE {
        int analyse_id PK
        string alerte_id FK
        int analyste_id FK
        string decision
        string commentaire
    }
    UTILISATEURS {
        int utilisateur_id PK
        string email
        string role
        string agence_id FK
    }
```

## Choix de conception

- **Vérité terrain isolée.** Savoir quelles opérations sont des fraudes injectées sert uniquement à évaluer
  le système. Cette information est rangée dans `verite_terrain` et `attaques`, et l'API ne la lit jamais.
- **Les prédictions sont séparées des opérations.** Une opération est une donnée bancaire brute ; sa
  prédiction dépend d'une version du modèle (`modele_version`). Un nouveau modèle peut ainsi produire de
  nouvelles prédictions sans toucher aux opérations.
- **Traçabilité complète des alertes.** Chaque changement de statut est enregistré dans `historique_alertes`
  avec son origine (système, analyste ou client), et chaque décision d'analyste dans `analyses_fraude`.
- **Une alerte est un dossier.** Les opérations en alerte d'un même compte sur 24 h sont regroupées
  (`alerte_operations`), et l'analyste prend une seule décision pour tout le dossier.
- **Pas de notification pour une Investigation.** Prévenir le titulaire d'un compte relais pourrait alerter
  un complice : seules les alertes Urgente et Suspecte créent une notification.
- **Historique de démonstration.** Les alertes de plus de 30 jours avant la fin des données (31/12/2022) sont
  marquées comme traitées : confirmées si elles contiennent une fraude, rejetées sinon. Leur historique et
  l'analyse correspondante sont créés, et la demande « Est-ce bien vous ? » reçoit une réponse. Les alertes des 30 derniers jours restent « NOUVELLE », pour que
  les analystes aient des dossiers à traiter dans l'application.
- **Mots de passe** hachés en PBKDF2-SHA256 (200 000 itérations), jamais stockés en clair.
