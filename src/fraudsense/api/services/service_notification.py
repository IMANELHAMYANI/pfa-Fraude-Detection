"""ServiceNotification (diagramme de classes) : informer le client et enregistrer sa réponse.

- Alerte **Urgente** : SMS immédiat au titulaire.
- Alerte **Suspecte** : demande « Est-ce bien vous ? » dans l'application ; la réponse du client fait avancer
  le dossier (confirmation -> fausse alerte ; contestation -> traitement prioritaire par un analyste).
- Alerte **Investigation** : aucune notification, pour ne pas alerter un éventuel complice.
"""
from datetime import datetime

from sqlalchemy.orm import Session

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
            message=(f"FraudSense : opération inhabituelle de {montant} DH sur votre compte. Si vous n'êtes pas à "
                     "l'origine de cette opération, contactez immédiatement votre agence.") if urgente else
                    f"FraudSense : nous avons remarqué une opération inhabituelle de {montant} DH. Est-ce bien vous ?",
            envoyee_le=datetime.now())
        self.db.add(n)
        return n

    def informer_decision(self, alerte: S.Alerte) -> S.Notification | None:
        """Après confirmation d'une fraude sur une alerte notifiée au client, on l'informe de la suite."""
        if alerte.niveau == "Investigation" or alerte.statut != "CONFIRMEE":
            return None
        n = S.Notification(alerte_id=alerte.alerte_id, client_id=self._titulaire(alerte.compte_id),
                           type="INFORMATION_DECISION", canal="SMS", envoyee_le=datetime.now(),
                           message="FraudSense : la fraude signalée sur votre compte est confirmée. Votre compte est "
                                   "sécurisé et votre agence vous contactera pour le remboursement.")
        self.db.add(n)
        return n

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
