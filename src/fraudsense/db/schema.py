"""Schéma de la base PostgreSQL (SQLAlchemy 2.0).

Correspondance avec le diagramme de classes :

| Classe | Table |
|---|---|
| Utilisateur, Administrateur, Analyste, ResponsableAgence | ``utilisateurs`` (héritage en une table, colonne ``role``) |
| ClientBancaire / CompteBancaire | ``clients`` / ``comptes`` (+ ``acces_comptes``, ``agences``) |
| ImportationTransaction | ``importations_transactions`` (les opérations elles-mêmes : ``operations``) |
| ModeleIA / Prediction | ``modeles`` / ``predictions`` |
| Alerte / HistoriqueAlerte / AnalyseFraude | ``alertes`` (+ ``alerte_operations``) / ``historique_alertes`` / ``analyses_fraude`` |
| Notification | ``notifications`` (+ ``envois_messages`` : chaque envoi réel ou simulé par SMS) |
| Conversation / Message | ``conversations`` / ``messages`` |
| AssistantConversationnel, GrapheTransactionnel, ServiceNotification | services de l'API, sans table propre |

La **vérité terrain** (quelles opérations sont des fraudes injectées) est isolée dans ``verite_terrain`` et
``attaques`` : elle sert à évaluer le système et à simuler l'historique de démonstration, jamais à détecter.
L'API ne l'expose pas.
"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, Numeric,
                        String, Text, func)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

Montant = Numeric(14, 2)


class Base(DeclarativeBase):
    pass


# --- Données bancaires ---------------------------------------------------------------------

class Agence(Base):
    __tablename__ = "agences"
    agence_id: Mapped[str] = mapped_column(String(8), primary_key=True)
    district_id: Mapped[int] = mapped_column(Integer)
    nom: Mapped[str] = mapped_column(String(80))
    region: Mapped[str] = mapped_column(String(60))
    habitants: Mapped[int | None] = mapped_column(Integer)
    salaire_moyen_dh: Mapped[Decimal | None] = mapped_column(Montant)
    chomage_pct: Mapped[float | None] = mapped_column(Float)


class Client(Base):
    __tablename__ = "clients"
    client_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nom_affiche: Mapped[str] = mapped_column(String(40))
    agence_id: Mapped[str] = mapped_column(ForeignKey("agences.agence_id"))
    date_naissance: Mapped[date | None] = mapped_column(Date)
    sexe: Mapped[str | None] = mapped_column(String(1))
    telephone: Mapped[str | None] = mapped_column(String(20))   # format international (212…) ; vide = pas de SMS


class Compte(Base):
    __tablename__ = "comptes"
    compte_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    numero: Mapped[str] = mapped_column(String(12), unique=True)
    agence_id: Mapped[str] = mapped_column(ForeignKey("agences.agence_id"), index=True)
    titulaire_id: Mapped[int] = mapped_column(ForeignKey("clients.client_id"))
    date_ouverture: Mapped[date] = mapped_column(Date)
    frequence_releve: Mapped[str | None] = mapped_column(String(30))
    type_carte: Mapped[str | None] = mapped_column(String(10))
    date_carte: Mapped[date | None] = mapped_column(Date)
    a_credit: Mapped[bool] = mapped_column(Boolean, default=False)
    statut_credit: Mapped[str | None] = mapped_column(String(30))
    # Blocage décidé par un analyste sur une alerte : carte et opérations sortantes refusées
    bloque: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    bloque_le: Mapped[datetime | None] = mapped_column(DateTime)
    bloque_par: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.utilisateur_id"))
    motif_blocage: Mapped[str | None] = mapped_column(String(200))


class AccesCompte(Base):
    """Qui peut agir sur quel compte : le titulaire et, parfois, un mandataire."""
    __tablename__ = "acces_comptes"
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.client_id"), primary_key=True)
    compte_id: Mapped[int] = mapped_column(ForeignKey("comptes.compte_id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(12))


class Operation(Base):
    __tablename__ = "operations"
    operation_id: Mapped[str] = mapped_column(String(10), primary_key=True)
    compte_id: Mapped[int] = mapped_column(ForeignKey("comptes.compte_id"))
    horodatage: Mapped[datetime] = mapped_column(DateTime)
    type_operation: Mapped[str] = mapped_column(String(20))
    canal: Mapped[str] = mapped_column(String(12))
    sens: Mapped[str] = mapped_column(String(6))
    montant: Mapped[Decimal] = mapped_column(Montant)
    solde_avant: Mapped[Decimal] = mapped_column(Montant)
    solde_apres: Mapped[Decimal] = mapped_column(Montant)
    motif: Mapped[str | None] = mapped_column(String(20))
    compte_partenaire: Mapped[str | None] = mapped_column(String(30))
    est_automatique: Mapped[bool] = mapped_column(Boolean)
    est_recurrent: Mapped[bool] = mapped_column(Boolean)
    source: Mapped[str] = mapped_column(String(20))

    __table_args__ = (
        Index("ix_operations_compte_horodatage", "compte_id", "horodatage"),
        Index("ix_operations_horodatage", "horodatage"),
        Index("ix_operations_partenaire", "compte_partenaire"),
    )


class ImportationTransaction(Base):
    """Un import de fichier d'opérations par l'administrateur (contrôle, lignes acceptées et rejetées)."""
    __tablename__ = "importations_transactions"
    importation_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    utilisateur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.utilisateur_id"))
    nom_fichier: Mapped[str] = mapped_column(String(200))
    importee_le: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    nb_lignes: Mapped[int] = mapped_column(Integer)
    nb_acceptees: Mapped[int] = mapped_column(Integer)
    nb_rejetees: Mapped[int] = mapped_column(Integer)
    statut: Mapped[str] = mapped_column(String(12))                      # TERMINEE, ECHEC
    rapport: Mapped[dict | None] = mapped_column(JSONB)


# --- Vérité terrain (évaluation uniquement) --------------------------------------------------

class VeriteTerrain(Base):
    __tablename__ = "verite_terrain"
    operation_id: Mapped[str] = mapped_column(ForeignKey("operations.operation_id"), primary_key=True)
    est_fraude: Mapped[bool] = mapped_column(Boolean)
    scenario: Mapped[str] = mapped_column(String(30))
    attaque_id: Mapped[str | None] = mapped_column(String(8))


class Attaque(Base):
    __tablename__ = "attaques"
    attaque_id: Mapped[str] = mapped_column(String(8), primary_key=True)
    victime_id: Mapped[int] = mapped_column(ForeignKey("comptes.compte_id"))
    mule_id: Mapped[int] = mapped_column(ForeignKey("comptes.compte_id"))
    horodatage: Mapped[datetime] = mapped_column(DateTime)
    montant_total: Mapped[Decimal] = mapped_column(Montant)
    ratio_vidage: Mapped[float] = mapped_column(Float)
    nb_virements: Mapped[int] = mapped_column(Integer)
    mule_nouvelle: Mapped[bool] = mapped_column(Boolean)


# --- Détection ---------------------------------------------------------------------------------

class Prediction(Base):
    """Résultat du moteur pour une opération : score du modèle, niveau d'alerte et règles déclenchées.
    Les opérations automatiques (intérêts, frais, ordres permanents…) ne sont pas scorées."""
    __tablename__ = "predictions"
    prediction_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    operation_id: Mapped[str] = mapped_column(ForeignKey("operations.operation_id"), index=True)
    modele_version: Mapped[str] = mapped_column(ForeignKey("modeles.version"))
    score: Mapped[float] = mapped_column(Float)
    niveau: Mapped[str] = mapped_column(String(14), index=True)
    motifs: Mapped[str | None] = mapped_column(String(40))
    # Pour les opérations en alerte : contributions SHAP et comparaison aux habitudes du client
    explication: Mapped[dict | None] = mapped_column(JSONB)
    calculee_le: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

class Alerte(Base):
    """Un dossier d'alerte : les opérations en alerte d'un même compte sur 24 h."""
    __tablename__ = "alertes"
    alerte_id: Mapped[str] = mapped_column(String(12), primary_key=True)
    compte_id: Mapped[int] = mapped_column(ForeignKey("comptes.compte_id"), index=True)
    niveau: Mapped[str] = mapped_column(String(14), index=True)          # Urgente, Suspecte, Investigation
    statut: Mapped[str] = mapped_column(String(12), index=True)          # NOUVELLE, EN_COURS, CONFIRMEE, REJETEE
    debut: Mapped[datetime] = mapped_column(DateTime, index=True)
    fin: Mapped[datetime] = mapped_column(DateTime)
    nb_operations: Mapped[int] = mapped_column(Integer)
    montant_total: Mapped[Decimal] = mapped_column(Montant)
    score_max: Mapped[float] = mapped_column(Float)
    motifs: Mapped[str] = mapped_column(String(60))
    analyste_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.utilisateur_id"))  # analyste assigné
    traitee_le: Mapped[datetime | None] = mapped_column(DateTime)


class AnalyseFraude(Base):
    """Analyse d'un dossier par un analyste : sa décision et sa justification."""
    __tablename__ = "analyses_fraude"
    analyse_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alerte_id: Mapped[str] = mapped_column(ForeignKey("alertes.alerte_id"), index=True)
    analyste_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.utilisateur_id"))
    decision: Mapped[str] = mapped_column(String(20))                    # FRAUDE_CONFIRMEE, FAUSSE_ALERTE
    commentaire: Mapped[str | None] = mapped_column(Text)
    commencee_le: Mapped[datetime] = mapped_column(DateTime)
    terminee_le: Mapped[datetime | None] = mapped_column(DateTime)


class HistoriqueAlerte(Base):
    """Chaque changement de statut d'une alerte : qui, quand, pourquoi (traçabilité complète)."""
    __tablename__ = "historique_alertes"
    historique_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    alerte_id: Mapped[str] = mapped_column(ForeignKey("alertes.alerte_id"), index=True)
    statut_avant: Mapped[str | None] = mapped_column(String(12))
    statut_apres: Mapped[str] = mapped_column(String(12))
    utilisateur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.utilisateur_id"))  # vide = système ou client
    origine: Mapped[str] = mapped_column(String(12))                     # SYSTEME, ANALYSTE, CLIENT
    horodatage: Mapped[datetime] = mapped_column(DateTime)
    commentaire: Mapped[str | None] = mapped_column(Text)


class AlerteOperation(Base):
    __tablename__ = "alerte_operations"
    alerte_id: Mapped[str] = mapped_column(ForeignKey("alertes.alerte_id"), primary_key=True)
    operation_id: Mapped[str] = mapped_column(ForeignKey("operations.operation_id"), primary_key=True)


class Notification(Base):
    """Message envoyé au titulaire : alerte urgente, ou demande « Est-ce bien vous ? »."""
    __tablename__ = "notifications"
    notification_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alerte_id: Mapped[str] = mapped_column(ForeignKey("alertes.alerte_id"), index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.client_id"), index=True)
    type: Mapped[str] = mapped_column(String(24))                        # ALERTE_URGENTE, DEMANDE_CONFIRMATION
    canal: Mapped[str] = mapped_column(String(12))                       # SMS, APPLICATION
    message: Mapped[str] = mapped_column(Text)
    envoyee_le: Mapped[datetime] = mapped_column(DateTime)
    reponse: Mapped[str | None] = mapped_column(String(10))              # CONFIRME, CONTESTE
    repondue_le: Mapped[datetime | None] = mapped_column(DateTime)


class EnvoiMessage(Base):
    """Un envoi d'une notification par un canal (SMS Infobip, ou simulé) : preuve de l'envoi et de son résultat."""
    __tablename__ = "envois_messages"
    envoi_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    notification_id: Mapped[int | None] = mapped_column(ForeignKey("notifications.notification_id"), index=True)
    canal: Mapped[str] = mapped_column(String(12))                       # SMS
    fournisseur: Mapped[str] = mapped_column(String(20))                 # INFOBIP, SIMULATION
    destinataire: Mapped[str] = mapped_column(String(20))                # numéro masqué (+212 6•• ••• •78)
    texte: Mapped[str] = mapped_column(Text)
    statut: Mapped[str] = mapped_column(String(12))                      # ACCEPTE, ECHEC, SIMULE
    reference: Mapped[str | None] = mapped_column(String(80))            # identifiant du message chez le fournisseur
    erreur: Mapped[str | None] = mapped_column(Text)
    envoye_le: Mapped[datetime] = mapped_column(DateTime)
    envoye_par: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.utilisateur_id"))


class Regle(Base):
    __tablename__ = "regles"
    code: Mapped[str] = mapped_column(String(4), primary_key=True)
    famille: Mapped[str] = mapped_column(String(1))
    libelle: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Parametre(Base):
    __tablename__ = "parametres"
    cle: Mapped[str] = mapped_column(String(40), primary_key=True)
    valeur: Mapped[dict] = mapped_column(JSONB)
    modifie_le: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    modifie_par: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.utilisateur_id"))


class ModeleVersion(Base):
    __tablename__ = "modeles"
    version: Mapped[str] = mapped_column(String(20), primary_key=True)
    algorithme: Mapped[str] = mapped_column(String(30))
    ensemble: Mapped[str] = mapped_column(String(60))
    seuil: Mapped[float] = mapped_column(Float)
    metriques: Mapped[dict] = mapped_column(JSONB)
    variables: Mapped[list] = mapped_column(JSONB)
    fichier: Mapped[str] = mapped_column(String(120))
    entraine_le: Mapped[datetime] = mapped_column(DateTime)
    actif: Mapped[bool] = mapped_column(Boolean, default=True)


# --- Application --------------------------------------------------------------------------------

class Utilisateur(Base):
    __tablename__ = "utilisateurs"
    utilisateur_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(120), unique=True)
    nom: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(12))                        # ADMIN, ANALYSTE, RESPONSABLE
    agence_id: Mapped[str | None] = mapped_column(ForeignKey("agences.agence_id"))
    mot_de_passe_hash: Mapped[str] = mapped_column(String(200))
    actif: Mapped[bool] = mapped_column(Boolean, default=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    derniere_connexion: Mapped[datetime | None] = mapped_column(DateTime)


class Conversation(Base):
    """Conversation d'un utilisateur avec l'assistant conversationnel."""
    __tablename__ = "conversations"
    conversation_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.utilisateur_id"), index=True)
    titre: Mapped[str] = mapped_column(String(120))
    creee_le: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Message(Base):
    __tablename__ = "messages"
    message_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.conversation_id"), index=True)
    auteur: Mapped[str] = mapped_column(String(12))                      # UTILISATEUR, ASSISTANT
    contenu: Mapped[str] = mapped_column(Text)
    donnees: Mapped[dict | None] = mapped_column(JSONB)                  # résultats joints (tableau, graphe…)
    cree_le: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Journal(Base):
    """Journal d'activité : connexions, consultations, décisions, accès refusés."""
    __tablename__ = "journaux"
    journal_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    horodatage: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)
    utilisateur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.utilisateur_id"))
    action: Mapped[str] = mapped_column(String(40))
    ressource: Mapped[str | None] = mapped_column(String(80))
    details: Mapped[dict | None] = mapped_column(JSONB)
    adresse_ip: Mapped[str | None] = mapped_column(String(45))
