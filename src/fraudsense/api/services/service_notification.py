"""ServiceNotification (diagramme de classes) : informer le client et enregistrer sa réponse.

- Alerte **Urgente** : SMS immédiat au titulaire.
- Alerte **Suspecte** : demande « Est-ce bien vous ? » dans l'application ; la réponse du client fait avancer
  le dossier (confirmation -> fausse alerte ; contestation -> traitement prioritaire par un analyste).
- Alerte **Investigation** : aucune notification, pour ne pas alerter un éventuel complice.

Envoi réel : le SMS part vers le numéro de téléphone du titulaire enregistré dans ``clients.telephone``. Un client
sans numéro ne peut pas être prévenu par SMS (l'analyste le voit dans le dossier). Chaque envoi est enregistré
dans ``envois_messages`` avec la réponse du fournisseur.
"""
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from fraudsense.api.services.canaux import canal_sms, configuration, masquer, texte_gsm
from fraudsense.api.services.liens_client import creer_jeton
from fraudsense.db import schema as S


class ServiceNotification:
    def __init__(self, db: Session):
        self.db = db

    def _titulaire(self, compte_id: int) -> int:
        return self.db.get(S.Compte, compte_id).titulaire_id

    def notifier_alerte(self, alerte: S.Alerte) -> S.Notification | None:
        if alerte.niveau == "Investigation":
            return None
        montant = f"{float(alerte.montant_total):,.2f}".replace(",", " ")
        urgente = alerte.niveau == "Urgente"
        n = S.Notification(
            alerte_id=alerte.alerte_id, client_id=self._titulaire(alerte.compte_id),
            type="ALERTE_URGENTE" if urgente else "DEMANDE_CONFIRMATION", canal="SMS" if urgente else "APPLICATION",
            message=(f"FraudDetection : opération inhabituelle de {montant} DH sur votre compte. Si vous n'êtes pas à "
                     "l'origine de cette opération, contactez immédiatement votre agence.") if urgente else
                    f"FraudDetection : nous avons remarqué une opération inhabituelle de {montant} DH. Est-ce bien vous ?",
            envoyee_le=datetime.now())
        self.db.add(n)
        return n

    def informer_decision(self, alerte: S.Alerte) -> S.Notification | None:
        """Après confirmation d'une fraude sur une alerte notifiée au client, on l'informe de la suite."""
        if alerte.niveau == "Investigation" or alerte.statut != "CONFIRMEE":
            return None
        n = S.Notification(alerte_id=alerte.alerte_id, client_id=self._titulaire(alerte.compte_id),
                           type="INFORMATION_DECISION", canal="SMS", envoyee_le=datetime.now(),
                           message="FraudDetection : la fraude signalée sur votre compte est confirmée. Votre compte est "
                                   "sécurisé et votre agence vous contactera pour le remboursement.")
        self.db.add(n)
        self.db.flush()
        self._envoyer_si_possible(n, alerte)
        return n

    def _envoyer_si_possible(self, n: S.Notification, alerte: S.Alerte, utilisateur_id: int | None = None):
        """Envoi automatique (ex. fraude confirmée) : seulement si le client a un numéro et le service est prêt."""
        c, telephone = configuration(), self.telephone(alerte)
        if not (c["infobip"] and telephone) or self.envois_du_jour() >= c["maxParJour"]:
            return None
        texte = texte_gsm(n.message)
        r = canal_sms(c).envoyer(telephone, texte)
        e = S.EnvoiMessage(notification_id=n.notification_id, canal="SMS", fournisseur=r.fournisseur,
                           destinataire=masquer(telephone), texte=texte, statut=r.statut, reference=r.reference,
                           erreur=r.erreur, envoye_le=datetime.now(), envoye_par=utilisateur_id)
        self.db.add(e)
        return e

    def enregistrer_reponse(self, notification: S.Notification, reponse: str) -> S.Alerte:
        """Réponse du client à « Est-ce bien vous ? » : CONFIRME (c'est bien moi) ou CONTESTE."""
        if notification.type != "DEMANDE_CONFIRMATION":
            raise ValueError("Seule une demande de confirmation attend une réponse du client.")
        if notification.reponse:
            raise ValueError("Le client a déjà répondu à cette demande.")
        maintenant = datetime.now()
        notification.reponse, notification.repondue_le = reponse, maintenant
        alerte = self.db.get(S.Alerte, notification.alerte_id)
        avant = alerte.statut
        if reponse == "CONFIRME":
            alerte.statut, alerte.traitee_le = "REJETEE", maintenant
            commentaire = "Opération confirmée par le client."
        else:
            alerte.statut = "EN_COURS"
            commentaire = "Le client conteste l'opération : dossier à traiter en priorité."
        self.db.add(S.HistoriqueAlerte(alerte_id=alerte.alerte_id, statut_avant=avant, statut_apres=alerte.statut,
                                       origine="CLIENT", horodatage=maintenant, commentaire=commentaire))
        return alerte

    # --- Envoi réel par SMS ---------------------------------------------------------------------------------
    def telephone(self, alerte: S.Alerte) -> str | None:
        return self.db.get(S.Client, self._titulaire(alerte.compte_id)).telephone

    def envois_du_jour(self) -> int:
        return self.db.query(func.count(S.EnvoiMessage.envoi_id)).filter(
            S.EnvoiMessage.statut != "SIMULE",
            S.EnvoiMessage.envoye_le >= datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)).scalar()

    def sms_possible(self, alerte: S.Alerte) -> tuple[bool, str]:
        """Peut-on envoyer le SMS de cette alerte au titulaire ? (et sinon, pourquoi)"""
        c = configuration()
        if alerte.niveau == "Investigation":
            return False, "Pas de SMS pendant une investigation : le titulaire n'est pas prévenu."
        if alerte.statut in ("CONFIRMEE", "REJETEE"):
            return False, "Le dossier est clôturé."
        if not c["infobip"]:
            return False, "Le service SMS n'est pas configuré (clé Infobip absente du fichier .env)."
        if not self.telephone(alerte):
            return False, "Aucun numéro de téléphone enregistré pour ce client."
        if self.envois_du_jour() >= c["maxParJour"]:
            return False, f"Quota de {c['maxParJour']} SMS par jour atteint."
        return True, ""

    def texte_sms(self, n: S.Notification, alerte: S.Alerte) -> str:
        montant = f"{float(alerte.montant_total):,.0f}".replace(",", " ")
        quand = f"le {alerte.debut:%d/%m} a {alerte.debut:%H:%M}"
        if n.type == "DEMANDE_CONFIRMATION":
            lien = f"{configuration()['urlPublique']}/#/r/{creer_jeton(n.notification_id)}"
            texte = f"FraudDetection : operation de {montant} DH {quand}. Est-ce bien vous ? Repondez ici : {lien}"
        elif n.type == "ALERTE_URGENTE":
            texte = (f"FraudDetection : operation inhabituelle de {montant} DH {quand}, bloquee par securite. "
                     "Si ce n'est pas vous, appelez votre agence.")
        else:
            texte = n.message
        return texte_gsm(texte)

    def notifier_client(self, alerte: S.Alerte, utilisateur_id: int | None = None) -> tuple[S.Notification, S.EnvoiMessage]:
        """Envoie (ou renvoie) au titulaire, sur son numéro, le SMS correspondant au niveau de l'alerte."""
        possible, raison = self.sms_possible(alerte)
        if not possible:
            raise ValueError(raison)
        type_ = "ALERTE_URGENTE" if alerte.niveau == "Urgente" else "DEMANDE_CONFIRMATION"
        n = (self.db.query(S.Notification).filter_by(alerte_id=alerte.alerte_id, type=type_, reponse=None)
             .order_by(S.Notification.notification_id.desc()).first())
        if n is None:
            n = self.notifier_alerte(alerte)
            self.db.flush()
        telephone, texte = self.telephone(alerte), self.texte_sms(n, alerte)
        r = canal_sms().envoyer(telephone, texte)
        e = S.EnvoiMessage(notification_id=n.notification_id, canal="SMS", fournisseur=r.fournisseur,
                           destinataire=masquer(telephone), texte=texte, statut=r.statut, reference=r.reference,
                           erreur=r.erreur, envoye_le=datetime.now(), envoye_par=utilisateur_id)
        self.db.add(e)
        n.canal, n.envoyee_le, n.message = "SMS", datetime.now(), texte
        return n, e
