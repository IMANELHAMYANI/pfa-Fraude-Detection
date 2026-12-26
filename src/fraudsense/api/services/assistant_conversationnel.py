"""AssistantConversationnel (diagramme de classes) : répondre en français aux questions des utilisateurs.

L'assistant reconnaît des intentions par mots-clés (alertes, compte, opération, règles, modèle, agences) et
interroge la base. Il respecte le périmètre de l'utilisateur : un responsable d'agence n'obtient que les
données de son agence. Chaque échange est enregistré (tables ``conversations`` et ``messages``).
"""
import re
import unicodedata
from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from fraudsense.api.dependances import json_ok, lignes
from fraudsense.api.services.commun import STATUTS, agence_du_perimetre, date_reference, numero
from fraudsense.db import schema as S

AIDE = ("Je peux répondre à des questions comme :\n"
        "• « Combien d'alertes urgentes sont nouvelles ? »\n"
        "• « Alertes de la semaine » ou « alertes en investigation ce mois-ci »\n"
        "• « Montre-moi le compte MA00001234 » ou « l'alerte AL-000123 » ou « l'opération F0001807 »\n"
        "• « Quelles agences ont le plus d'alertes ouvertes ? »\n"
        "• « Quelles sont les règles ? » ou « Quelles sont les performances du modèle ? »")


def _normaliser(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


class AssistantConversationnel:
    def __init__(self, db: Session, utilisateur: S.Utilisateur):
        self.db, self.u = db, utilisateur
        self.agence = agence_du_perimetre(utilisateur)
        self.fin = date_reference()

    # --- conversation --------------------------------------------------------------------------
    def repondre(self, conversation: S.Conversation, question: str) -> S.Message:
        self.db.add(S.Message(conversation_id=conversation.conversation_id, auteur="UTILISATEUR", contenu=question))
        contenu, donnees = self.analyser(question)
        reponse = S.Message(conversation_id=conversation.conversation_id, auteur="ASSISTANT",
                            contenu=contenu, donnees=json_ok(donnees) if donnees else None)
        self.db.add(reponse)
        return reponse

    def analyser(self, question: str) -> tuple[str, dict | None]:
        q = _normaliser(question)
        if m := re.search(r"al-?\s?(\d{1,6})", q):
            return self._alerte(f"AL-{int(m.group(1)):06d}")
        if m := re.search(r"\b([fb]\d{7})\b", q):
            return self._operation(m.group(1).upper())
        if m := re.search(r"\bma\s?0*(\d{1,8})\b|\bcompte\s+(?:n[o°]?\s*)?0*(\d{1,8})\b", q):
            return self._compte(int(m.group(1) or m.group(2)))
        if "regle" in q:
            return self._regles()
        if any(k in q for k in ("modele", "performance", "precision", "rappel")):
            return self._modele()
        if "agence" in q:
            return self._agences()
        if any(k in q for k in ("alerte", "urgent", "suspect", "investigation", "fraude", "dossier")):
            return self._alertes(q)
        return AIDE, None

    # --- intentions -------------------------------------------------------------------------------
    def _filtre_agence(self, alias: str = "c") -> str:
        return f" AND {alias}.agence_id = :agence" if self.agence else ""

    def _alertes(self, q: str):
        niveaux = [n for k, n in (("urgent", "Urgente"), ("suspect", "Suspecte"), ("investig", "Investigation")) if k in q]
        statut = next((s for k, s in (("nouvel", "NOUVELLE"), ("en cours", "EN_COURS"), ("confirm", "CONFIRMEE"),
                                       ("rejet", "REJETEE")) if k in q), None)
        ouvertes = any(k in q for k in ("ouvert", "a traiter", "en attente"))
        jours = next((j for k, j in (("aujourd", 1), ("semaine", 7), ("mois", 30), ("annee", 365)) if k in q), None)
        return self.alertes_filtrees(niveaux, statut, ouvertes, jours)

    def alertes_filtrees(self, niveaux: list[str] | None = None, statut: str | None = None, ouvertes: bool = False,
                         jours: int | None = None, limite: int = 5):
        """Alertes du périmètre selon des filtres explicites (utilisé aussi par l'assistant LLM)."""
        conditions, params = ["1=1"], {"agence": self.agence, "limite": max(1, min(int(limite), 20))}
        niveaux = [n for n in (niveaux or []) if n in ("Urgente", "Suspecte", "Investigation")]
        if niveaux:
            conditions.append("a.niveau = ANY(:niveaux)")
            params["niveaux"] = niveaux
        if statut in STATUTS:
            conditions.append("a.statut = :statut")
            params["statut"] = statut
        else:
            statut = None
            if ouvertes:
                conditions.append("a.statut IN ('NOUVELLE', 'EN_COURS')")
        if jours:
            conditions.append("a.debut >= :depuis")
            params["depuis"] = self.fin - timedelta(days=int(jours))
        where = " AND ".join(conditions) + self._filtre_agence()
        total = self.db.execute(text(f"SELECT count(*), COALESCE(sum(a.montant_total), 0) FROM alertes a "
                                     f"JOIN comptes c USING (compte_id) WHERE {where}"), params).one()
        recentes = lignes(self.db.execute(text(
            f"SELECT a.alerte_id, a.niveau, a.statut, a.debut, a.montant_total, a.score_max, a.motifs, "
            f"c.numero AS compte, cl.nom_affiche AS titulaire FROM alertes a JOIN comptes c USING (compte_id) "
            f"JOIN clients cl ON cl.client_id = c.titulaire_id WHERE {where} ORDER BY a.debut DESC LIMIT :limite"), params))
        precision = (" " + ", ".join(niveaux).lower()) if niveaux else ""
        statut_txt = f" au statut « {STATUTS[statut]} »" if statut else (" ouvertes" if ouvertes else "")
        periode = {1: " aujourd'hui", 7: " sur les 7 derniers jours", 30: " sur les 30 derniers jours",
                   365: " sur la dernière année"}.get(jours, f" sur les {jours} derniers jours" if jours else "")
        perimetre = f" (agence {self.agence})" if self.agence else ""
        texte = (f"{total[0]} alerte(s){precision}{statut_txt}{periode}{perimetre}, "
                 f"pour un montant total de {float(total[1]):,.2f} DH.".replace(",", " "))
        if recentes:
            texte += " Les plus récentes : " + ", ".join(f"{r['alerte_id']} ({r['niveau']}, {r['compte']})" for r in recentes) + "."
        return texte, {"type": "alertes", "nombre": total[0], "montantTotal": float(total[1]), "lignes": recentes}

    def _alerte(self, alerte_id: str):
        r = self.db.execute(text("SELECT a.*, c.numero, c.agence_id FROM alertes a JOIN comptes c USING (compte_id) "
                                 "WHERE a.alerte_id = :a" + self._filtre_agence()),
                            {"a": alerte_id, "agence": self.agence}).mappings().first()
        if not r:
            return f"Je ne trouve pas l'alerte {alerte_id} dans votre périmètre.", None
        texte = (f"L'alerte {alerte_id} ({r['niveau']}, {STATUTS[r['statut']]}) concerne le compte {r['numero']} "
                 f"de l'agence {r['agence_id']} : {r['nb_operations']} opération(s) pour {float(r['montant_total']):,.2f} DH, "
                 f"score maximal {r['score_max']:.2f}, règles {r['motifs'] or 'aucune'}.").replace(",", " ")
        return texte, {"type": "alerte", "alerte": dict(r)}

    def _compte(self, cid: int):
        r = self.db.execute(text(
            "SELECT c.numero, c.agence_id, c.date_ouverture, cl.nom_affiche, "
            "(SELECT count(*) FROM operations o WHERE o.compte_id = c.compte_id) AS operations, "
            "(SELECT solde_apres FROM operations o WHERE o.compte_id = c.compte_id ORDER BY horodatage DESC LIMIT 1) AS solde, "
            "(SELECT count(*) FROM alertes a WHERE a.compte_id = c.compte_id) AS alertes, "
            "(SELECT count(*) FROM alertes a WHERE a.compte_id = c.compte_id AND a.statut IN ('NOUVELLE','EN_COURS')) AS ouvertes "
            "FROM comptes c JOIN clients cl ON cl.client_id = c.titulaire_id WHERE c.compte_id = :c" + self._filtre_agence()),
            {"c": cid, "agence": self.agence}).mappings().first()
        if not r:
            return f"Je ne trouve pas le compte {numero(cid)} dans votre périmètre.", None
        texte = (f"Le compte {r['numero']} ({r['nom_affiche']}, agence {r['agence_id']}, ouvert le "
                 f"{r['date_ouverture']:%d/%m/%Y}) compte {r['operations']} opérations ; solde actuel "
                 f"{float(r['solde'] or 0):,.2f} DH. Alertes : {r['alertes']} dont {r['ouvertes']} ouverte(s).").replace(",", " ")
        return texte, {"type": "compte", "compte": dict(r)}

    def _operation(self, op_id: str):
        r = self.db.execute(text(
            "SELECT o.operation_id, o.horodatage, o.type_operation, o.montant, c.numero, p.score, p.niveau, p.motifs "
            "FROM operations o JOIN comptes c USING (compte_id) LEFT JOIN predictions p USING (operation_id) "
            "WHERE o.operation_id = :o" + self._filtre_agence()), {"o": op_id, "agence": self.agence}).mappings().first()
        if not r:
            return f"Je ne trouve pas l'opération {op_id} dans votre périmètre.", None
        evaluation = (f"score {r['score']:.3f}, niveau {r['niveau']}" + (f", règles {r['motifs']}" if r["motifs"] else "")
                      if r["score"] is not None else "opération automatique, non évaluée")
        texte = (f"L'opération {op_id} est un(e) {r['type_operation'].replace('_', ' ').lower()} de "
                 f"{float(r['montant']):,.2f} DH sur le compte {r['numero']} le {r['horodatage']:%d/%m/%Y à %H:%M} : "
                 f"{evaluation}.").replace(",", " ")
        return texte, {"type": "operation", "operation": dict(r)}

    def _regles(self):
        regles = lignes(self.db.execute(text("SELECT code, famille, libelle, active FROM regles ORDER BY code")))
        familles = {"U": "urgence", "S": "sortie des habitudes", "I": "investigation"}
        texte = "Les règles du moteur : " + " ; ".join(
            f"{r['code']} ({familles[r['famille']]}) {r['libelle']}" + ("" if r["active"] else " [désactivée]") for r in regles) + "."
        return texte, {"type": "regles", "lignes": regles}

    def _modele(self):
        m = self.db.execute(text("SELECT * FROM modeles WHERE actif")).mappings().first()
        met = m["metriques"]
        texte = (f"Modèle actif : {m['algorithme']} (version {m['version']}, ensemble « {m['ensemble']} », seuil "
                 f"{m['seuil']:.3f}). Sur l'année de test 2022 : PR-AUC {met['PR-AUC']:.3f}, précision "
                 f"{met['précision'] * 100:.1f} %, rappel {met['rappel'] * 100:.1f} %, "
                 f"{met['fausses alertes / 10 000']:.2f} fausses alertes pour 10 000 opérations.")
        return texte, {"type": "modele", "modele": dict(m)}

    def _agences(self):
        rows = lignes(self.db.execute(text(
            "SELECT ag.agence_id, ag.nom, count(*) FILTER (WHERE a.statut IN ('NOUVELLE','EN_COURS')) AS ouvertes, "
            "count(a.alerte_id) AS alertes FROM agences ag JOIN comptes c USING (agence_id) "
            "LEFT JOIN alertes a ON a.compte_id = c.compte_id "
            + ("WHERE ag.agence_id = :agence " if self.agence else "") +
            "GROUP BY ag.agence_id, ag.nom ORDER BY ouvertes DESC, alertes DESC LIMIT 5"), {"agence": self.agence}))
        texte = "Agences avec le plus d'alertes ouvertes : " + ", ".join(
            f"{r['nom']} ({r['ouvertes']} ouvertes sur {r['alertes']})" for r in rows) + "."
        return texte, {"type": "agences", "lignes": rows}
