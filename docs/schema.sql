-- Schéma de la base FraudDetection (généré depuis src/fraudsense/db/schema.py)

CREATE TABLE agences (
	agence_id VARCHAR(8) NOT NULL, 
	district_id INTEGER NOT NULL, 
	nom VARCHAR(80) NOT NULL, 
	region VARCHAR(60) NOT NULL, 
	habitants INTEGER, 
	salaire_moyen_dh NUMERIC(14, 2), 
	chomage_pct FLOAT, 
	PRIMARY KEY (agence_id)
);


CREATE TABLE modeles (
	version VARCHAR(20) NOT NULL, 
	algorithme VARCHAR(30) NOT NULL, 
	ensemble VARCHAR(60) NOT NULL, 
	seuil FLOAT NOT NULL, 
	metriques JSONB NOT NULL, 
	variables JSONB NOT NULL, 
	fichier VARCHAR(120) NOT NULL, 
	entraine_le TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	actif BOOLEAN NOT NULL, 
	PRIMARY KEY (version)
);


CREATE TABLE regles (
	code VARCHAR(4) NOT NULL, 
	famille VARCHAR(1) NOT NULL, 
	libelle TEXT NOT NULL, 
	active BOOLEAN NOT NULL, 
	PRIMARY KEY (code)
);


CREATE TABLE clients (
	client_id SERIAL NOT NULL, 
	nom_affiche VARCHAR(40) NOT NULL, 
	agence_id VARCHAR(8) NOT NULL, 
	date_naissance DATE, 
	sexe VARCHAR(1), 
	telephone VARCHAR(20), 
	PRIMARY KEY (client_id), 
	FOREIGN KEY(agence_id) REFERENCES agences (agence_id)
);


CREATE TABLE utilisateurs (
	utilisateur_id SERIAL NOT NULL, 
	email VARCHAR(120) NOT NULL, 
	nom VARCHAR(80) NOT NULL, 
	role VARCHAR(12) NOT NULL, 
	agence_id VARCHAR(8), 
	mot_de_passe_hash VARCHAR(200) NOT NULL, 
	actif BOOLEAN NOT NULL, 
	cree_le TIMESTAMP WITHOUT TIME ZONE DEFAULT now() NOT NULL, 
	derniere_connexion TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (utilisateur_id), 
	UNIQUE (email), 
	FOREIGN KEY(agence_id) REFERENCES agences (agence_id)
);


CREATE TABLE comptes (
	compte_id SERIAL NOT NULL, 
	numero VARCHAR(12) NOT NULL, 
	agence_id VARCHAR(8) NOT NULL, 
	titulaire_id INTEGER NOT NULL, 
	date_ouverture DATE NOT NULL, 
	frequence_releve VARCHAR(30), 
	type_carte VARCHAR(10), 
	date_carte DATE, 
	a_credit BOOLEAN NOT NULL, 
	statut_credit VARCHAR(30), 
	bloque BOOLEAN DEFAULT 'false' NOT NULL, 
	bloque_le TIMESTAMP WITHOUT TIME ZONE, 
	bloque_par INTEGER, 
	motif_blocage VARCHAR(200), 
	PRIMARY KEY (compte_id), 
	UNIQUE (numero), 
	FOREIGN KEY(agence_id) REFERENCES agences (agence_id), 
	FOREIGN KEY(titulaire_id) REFERENCES clients (client_id), 
	FOREIGN KEY(bloque_par) REFERENCES utilisateurs (utilisateur_id)
);

CREATE INDEX ix_comptes_agence_id ON comptes (agence_id);

CREATE TABLE conversations (
	conversation_id SERIAL NOT NULL, 
	utilisateur_id INTEGER NOT NULL, 
	titre VARCHAR(120) NOT NULL, 
	creee_le TIMESTAMP WITHOUT TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (conversation_id), 
	FOREIGN KEY(utilisateur_id) REFERENCES utilisateurs (utilisateur_id)
);

CREATE INDEX ix_conversations_utilisateur_id ON conversations (utilisateur_id);

CREATE TABLE importations_transactions (
	importation_id SERIAL NOT NULL, 
	utilisateur_id INTEGER, 
	nom_fichier VARCHAR(200) NOT NULL, 
	importee_le TIMESTAMP WITHOUT TIME ZONE DEFAULT now() NOT NULL, 
	nb_lignes INTEGER NOT NULL, 
	nb_acceptees INTEGER NOT NULL, 
	nb_rejetees INTEGER NOT NULL, 
	statut VARCHAR(12) NOT NULL, 
	rapport JSONB, 
	PRIMARY KEY (importation_id), 
	FOREIGN KEY(utilisateur_id) REFERENCES utilisateurs (utilisateur_id)
);


CREATE TABLE journaux (
	journal_id BIGSERIAL NOT NULL, 
	horodatage TIMESTAMP WITHOUT TIME ZONE DEFAULT now() NOT NULL, 
	utilisateur_id INTEGER, 
	action VARCHAR(40) NOT NULL, 
	ressource VARCHAR(80), 
	details JSONB, 
	adresse_ip VARCHAR(45), 
	PRIMARY KEY (journal_id), 
	FOREIGN KEY(utilisateur_id) REFERENCES utilisateurs (utilisateur_id)
);

CREATE INDEX ix_journaux_horodatage ON journaux (horodatage);

CREATE TABLE parametres (
	cle VARCHAR(40) NOT NULL, 
	valeur JSONB NOT NULL, 
	modifie_le TIMESTAMP WITHOUT TIME ZONE DEFAULT now() NOT NULL, 
	modifie_par INTEGER, 
	PRIMARY KEY (cle), 
	FOREIGN KEY(modifie_par) REFERENCES utilisateurs (utilisateur_id)
);


CREATE TABLE acces_comptes (
	client_id INTEGER NOT NULL, 
	compte_id INTEGER NOT NULL, 
	role VARCHAR(12) NOT NULL, 
	PRIMARY KEY (client_id, compte_id), 
	FOREIGN KEY(client_id) REFERENCES clients (client_id), 
	FOREIGN KEY(compte_id) REFERENCES comptes (compte_id)
);


CREATE TABLE alertes (
	alerte_id VARCHAR(12) NOT NULL, 
	compte_id INTEGER NOT NULL, 
	niveau VARCHAR(14) NOT NULL, 
	statut VARCHAR(12) NOT NULL, 
	debut TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	fin TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	nb_operations INTEGER NOT NULL, 
	montant_total NUMERIC(14, 2) NOT NULL, 
	score_max FLOAT NOT NULL, 
	motifs VARCHAR(60) NOT NULL, 
	analyste_id INTEGER, 
	traitee_le TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (alerte_id), 
	FOREIGN KEY(compte_id) REFERENCES comptes (compte_id), 
	FOREIGN KEY(analyste_id) REFERENCES utilisateurs (utilisateur_id)
);

CREATE INDEX ix_alertes_debut ON alertes (debut);
CREATE INDEX ix_alertes_compte_id ON alertes (compte_id);
CREATE INDEX ix_alertes_niveau ON alertes (niveau);
CREATE INDEX ix_alertes_statut ON alertes (statut);

CREATE TABLE attaques (
	attaque_id VARCHAR(8) NOT NULL, 
	victime_id INTEGER NOT NULL, 
	mule_id INTEGER NOT NULL, 
	horodatage TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	montant_total NUMERIC(14, 2) NOT NULL, 
	ratio_vidage FLOAT NOT NULL, 
	nb_virements INTEGER NOT NULL, 
	mule_nouvelle BOOLEAN NOT NULL, 
	PRIMARY KEY (attaque_id), 
	FOREIGN KEY(victime_id) REFERENCES comptes (compte_id), 
	FOREIGN KEY(mule_id) REFERENCES comptes (compte_id)
);


CREATE TABLE messages (
	message_id BIGSERIAL NOT NULL, 
	conversation_id INTEGER NOT NULL, 
	auteur VARCHAR(12) NOT NULL, 
	contenu TEXT NOT NULL, 
	donnees JSONB, 
	cree_le TIMESTAMP WITHOUT TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (message_id), 
	FOREIGN KEY(conversation_id) REFERENCES conversations (conversation_id)
);

CREATE INDEX ix_messages_conversation_id ON messages (conversation_id);

CREATE TABLE operations (
	operation_id VARCHAR(10) NOT NULL, 
	compte_id INTEGER NOT NULL, 
	horodatage TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	type_operation VARCHAR(20) NOT NULL, 
	canal VARCHAR(12) NOT NULL, 
	sens VARCHAR(6) NOT NULL, 
	montant NUMERIC(14, 2) NOT NULL, 
	solde_avant NUMERIC(14, 2) NOT NULL, 
	solde_apres NUMERIC(14, 2) NOT NULL, 
	motif VARCHAR(20), 
	compte_partenaire VARCHAR(30), 
	est_automatique BOOLEAN NOT NULL, 
	est_recurrent BOOLEAN NOT NULL, 
	source VARCHAR(20) NOT NULL, 
	PRIMARY KEY (operation_id), 
	FOREIGN KEY(compte_id) REFERENCES comptes (compte_id)
);

CREATE INDEX ix_operations_compte_horodatage ON operations (compte_id, horodatage);
CREATE INDEX ix_operations_partenaire ON operations (compte_partenaire);
CREATE INDEX ix_operations_horodatage ON operations (horodatage);

CREATE TABLE alerte_operations (
	alerte_id VARCHAR(12) NOT NULL, 
	operation_id VARCHAR(10) NOT NULL, 
	PRIMARY KEY (alerte_id, operation_id), 
	FOREIGN KEY(alerte_id) REFERENCES alertes (alerte_id), 
	FOREIGN KEY(operation_id) REFERENCES operations (operation_id)
);


CREATE TABLE analyses_fraude (
	analyse_id SERIAL NOT NULL, 
	alerte_id VARCHAR(12) NOT NULL, 
	analyste_id INTEGER NOT NULL, 
	decision VARCHAR(20) NOT NULL, 
	commentaire TEXT, 
	commencee_le TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	terminee_le TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (analyse_id), 
	FOREIGN KEY(alerte_id) REFERENCES alertes (alerte_id), 
	FOREIGN KEY(analyste_id) REFERENCES utilisateurs (utilisateur_id)
);

CREATE INDEX ix_analyses_fraude_alerte_id ON analyses_fraude (alerte_id);

CREATE TABLE historique_alertes (
	historique_id BIGSERIAL NOT NULL, 
	alerte_id VARCHAR(12) NOT NULL, 
	statut_avant VARCHAR(12), 
	statut_apres VARCHAR(12) NOT NULL, 
	utilisateur_id INTEGER, 
	origine VARCHAR(12) NOT NULL, 
	horodatage TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	commentaire TEXT, 
	PRIMARY KEY (historique_id), 
	FOREIGN KEY(alerte_id) REFERENCES alertes (alerte_id), 
	FOREIGN KEY(utilisateur_id) REFERENCES utilisateurs (utilisateur_id)
);

CREATE INDEX ix_historique_alertes_alerte_id ON historique_alertes (alerte_id);

CREATE TABLE notifications (
	notification_id SERIAL NOT NULL, 
	alerte_id VARCHAR(12) NOT NULL, 
	client_id INTEGER NOT NULL, 
	type VARCHAR(24) NOT NULL, 
	canal VARCHAR(12) NOT NULL, 
	message TEXT NOT NULL, 
	envoyee_le TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	reponse VARCHAR(10), 
	repondue_le TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (notification_id), 
	FOREIGN KEY(alerte_id) REFERENCES alertes (alerte_id), 
	FOREIGN KEY(client_id) REFERENCES clients (client_id)
);

CREATE INDEX ix_notifications_client_id ON notifications (client_id);
CREATE INDEX ix_notifications_alerte_id ON notifications (alerte_id);

CREATE TABLE predictions (
	prediction_id BIGSERIAL NOT NULL, 
	operation_id VARCHAR(10) NOT NULL, 
	modele_version VARCHAR(20) NOT NULL, 
	score FLOAT NOT NULL, 
	niveau VARCHAR(14) NOT NULL, 
	motifs VARCHAR(40), 
	explication JSONB, 
	calculee_le TIMESTAMP WITHOUT TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (prediction_id), 
	FOREIGN KEY(operation_id) REFERENCES operations (operation_id), 
	FOREIGN KEY(modele_version) REFERENCES modeles (version)
);

CREATE INDEX ix_predictions_operation_id ON predictions (operation_id);
CREATE INDEX ix_predictions_niveau ON predictions (niveau);

CREATE TABLE verite_terrain (
	operation_id VARCHAR(10) NOT NULL, 
	est_fraude BOOLEAN NOT NULL, 
	scenario VARCHAR(30) NOT NULL, 
	attaque_id VARCHAR(8), 
	PRIMARY KEY (operation_id), 
	FOREIGN KEY(operation_id) REFERENCES operations (operation_id)
);


CREATE TABLE envois_messages (
	envoi_id SERIAL NOT NULL, 
	notification_id INTEGER, 
	canal VARCHAR(12) NOT NULL, 
	fournisseur VARCHAR(20) NOT NULL, 
	destinataire VARCHAR(20) NOT NULL, 
	texte TEXT NOT NULL, 
	statut VARCHAR(12) NOT NULL, 
	reference VARCHAR(80), 
	erreur TEXT, 
	envoye_le TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	envoye_par INTEGER, 
	PRIMARY KEY (envoi_id), 
	FOREIGN KEY(notification_id) REFERENCES notifications (notification_id), 
	FOREIGN KEY(envoye_par) REFERENCES utilisateurs (utilisateur_id)
);

CREATE INDEX ix_envois_messages_notification_id ON envois_messages (notification_id);
