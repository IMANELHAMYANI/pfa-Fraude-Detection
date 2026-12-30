"""Tests de l'API sur la base PostgreSQL chargée (``python -m fraudsense.db.chargement``).

Lancer :  pytest tests -q
Les tests qui modifient la base (traitement d'une alerte, création d'utilisateur…) remettent ou isolent ce qu'ils
touchent : on peut les relancer autant de fois que l'on veut.
"""
import io
import json
import os
from datetime import timedelta
import re
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from fraudsense.api.main import app
from fraudsense.db.connexion import moteur

# la suite enchaîne des centaines de requêtes en quelques secondes : pas de limite globale pendant les tests
os.environ.setdefault("LIMITE_REQUETES_MINUTE", "100000")
client = TestClient(app)
MDP = "demo1234"


def jeton(email: str) -> dict:
    r = client.post("/api/auth/connexion", json={"email": email, "motDePasse": MDP})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['jeton']}"}


@pytest.fixture(scope="module")
def analyste():
    return jeton("s.elidrissi@fraudsense.demo")


@pytest.fixture(scope="module")
def admin():
    return jeton("y.alaoui@fraudsense.demo")


@pytest.fixture(scope="module")
def responsable():
    return jeton("s.bennani@fraudsense.demo")


def test_sante():
    r = client.get("/api/sante").json()
    assert r["statut"] == "ok" and r["operations"] > 1_000_000 and r["dateReference"] >= "2026-12-26" and r["seuilModele"] > 0


def test_connexion_refusee_et_jeton_falsifie():
    assert client.post("/api/auth/connexion", json={"email": "s.elidrissi@fraudsense.demo", "motDePasse": "faux"}).status_code == 401
    assert client.get("/api/auth/moi", headers={"Authorization": "Bearer abc.def"}).status_code == 401
    assert client.get("/api/alertes").status_code == 401


def test_moi(analyste):
    u = client.get("/api/auth/moi", headers=analyste).json()
    assert u["role"] == "analyste" and u["email"] == "s.elidrissi@fraudsense.demo"


def test_controle_acces(responsable, analyste):
    assert client.get("/api/transactions", headers=responsable).status_code == 403
    assert client.get("/api/admin/utilisateurs", headers=analyste).status_code == 403
    with moteur().connect() as c:
        refus = c.execute(text("SELECT count(*) FROM journaux WHERE action = 'ACCES_REFUSE'")).scalar()
    assert refus >= 2


def test_tableau_de_bord(analyste, responsable):
    tout = client.get("/api/tableau-de-bord", headers=analyste).json()
    agence = client.get("/api/tableau-de-bord", headers=responsable).json()
    assert tout["kpi"]["operations"] > agence["kpi"]["operations"] > 0
    assert set(tout["alertesParNiveau"]) <= {"Urgente", "Suspecte", "Investigation"}
    assert tout["serieAlertes"] and tout["reglesDeclenchees"]


def test_perimetre_responsable(responsable):
    r = client.get("/api/alertes", params={"taille": 200}, headers=responsable).json()
    assert r["total"] > 0 and {a["agence"] for a in r["items"]} == {"AG01"}
    with moteur().connect() as c:
        autre = c.execute(text("SELECT a.alerte_id FROM alertes a JOIN comptes c USING (compte_id) "
                               "WHERE c.agence_id <> 'AG01' LIMIT 1")).scalar()
    assert client.get(f"/api/alertes/{autre}", headers=responsable).status_code == 404


def test_transactions_filtres_et_detail(analyste):
    r = client.get("/api/transactions", params={"niveau": "Urgente", "tri": "score", "taille": 5}, headers=analyste).json()
    assert r["total"] > 0 and all(t["niveau"] == "Urgente" for t in r["items"])
    d = client.get(f"/api/transactions/{r['items'][0]['id']}", headers=analyste).json()
    assert d["explication"]["contributions"] and d["regles"]
    assert "est_fraude" not in d and "scenario" not in d          # la vérité terrain n'est jamais exposée


def test_traitement_alerte(analyste):
    with moteur().connect() as c:
        aid = c.execute(text("SELECT alerte_id FROM alertes WHERE statut = 'NOUVELLE' AND niveau = 'Urgente' "
                             "ORDER BY debut LIMIT 1")).scalar()
    try:
        r = client.patch(f"/api/alertes/{aid}", json={"statut": "EN_COURS", "commentaire": "Prise en charge"}, headers=analyste)
        assert r.status_code == 200 and r.json()["statut"] == "EN_COURS"
        r = client.patch(f"/api/alertes/{aid}", json={"statut": "CONFIRMEE", "commentaire": "Fraude avérée"}, headers=analyste).json()
        assert r["statut"] == "CONFIRMEE" and r["analyses"][-1]["decision"] == "FRAUDE_CONFIRMEE"
        assert [h["statutApres"] for h in r["historique"]][-2:] == ["EN_COURS", "CONFIRMEE"]
        assert any(n["type"] == "INFORMATION_DECISION" for n in r["notifications"])
        assert client.patch(f"/api/alertes/{aid}", json={"statut": "REJETEE"}, headers=analyste).status_code == 409
    finally:  # remise dans l'état initial
        with moteur().begin() as c:
            c.execute(text("DELETE FROM historique_alertes WHERE alerte_id = :a AND origine = 'ANALYSTE'"), {"a": aid})
            c.execute(text("DELETE FROM analyses_fraude WHERE alerte_id = :a"), {"a": aid})
            c.execute(text("DELETE FROM notifications WHERE alerte_id = :a AND type = 'INFORMATION_DECISION'"), {"a": aid})
            c.execute(text("UPDATE alertes SET statut = 'NOUVELLE', analyste_id = NULL, traitee_le = NULL "
                           "WHERE alerte_id = :a"), {"a": aid})


def test_reponse_client_par_le_lien():
    """Le client répond lui-même depuis le lien signé de son SMS (plus de réponse simulée par l'analyste)."""
    from fraudsense.api.services.liens_client import creer_jeton
    with moteur().connect() as c:
        nid, aid, statut = c.execute(text(
            "SELECT n.notification_id, n.alerte_id, a.statut FROM notifications n JOIN alertes a USING (alerte_id) "
            "WHERE n.type = 'DEMANDE_CONFIRMATION' AND n.reponse IS NULL AND a.statut = 'NOUVELLE' LIMIT 1")).one()
    try:
        assert client.post(f"/api/notifications/{nid}/reponse", json={"reponse": "CONTESTE"}).status_code in (404, 405)
        lien = creer_jeton(nid)
        assert client.post(f"/api/public/reponse/{lien}", json={"reponse": "CONTESTE"}).json()["statutAlerte"] == "EN_COURS"
        assert client.post(f"/api/public/reponse/{lien}", json={"reponse": "CONFIRME"}).status_code == 409
    finally:
        with moteur().begin() as c:
            c.execute(text("UPDATE notifications SET reponse = NULL, repondue_le = NULL WHERE notification_id = :n"), {"n": nid})
            c.execute(text("DELETE FROM historique_alertes WHERE alerte_id = :a AND origine = 'CLIENT'"), {"a": aid})
            c.execute(text("UPDATE alertes SET statut = :s WHERE alerte_id = :a"), {"s": statut, "a": aid})


def test_graphe_et_temporel(analyste):
    with moteur().connect() as c:
        victime = c.execute(text("SELECT victime_id FROM attaques ORDER BY horodatage DESC LIMIT 1")).scalar()
    numero = f"MA{victime:08d}"
    g = client.get(f"/api/comptes/{numero}/graphe", headers=analyste).json()
    assert g["centre"] == numero and g["aretes"] and any(a["signalee"] for a in g["aretes"])
    filtre = client.get(f"/api/comptes/{numero}/graphe", params={"montantMin": 1_000_000}, headers=analyste).json()
    assert len(filtre["aretes"]) < len(g["aretes"])
    t = client.get(f"/api/comptes/{numero}/temporel", headers=analyste).json()
    assert len(t["serieMensuelle"]) == 12 and len(t["heures"]) == 24 and t["habitudes"]["limiteMensuelle"] >= 4
    assert client.get("/api/comptes/MA99999999/graphe", headers=analyste).status_code == 404


def test_assistant(analyste, responsable, monkeypatch):
    # Ce test vérifie l'assistant à base de règles : on retire la clé Groq pour ne pas appeler le vrai LLM
    # (réponses non déterministes, quota consommé). Le mode LLM est testé plus bas avec un faux LLM.
    monkeypatch.setenv("GROQ_API_KEY", "")
    c = client.post("/api/assistant/conversations", json={"titre": "Test"}, headers=analyste).json()
    r = client.post(f"/api/assistant/conversations/{c['id']}/messages",
                    json={"contenu": "Combien d'alertes urgentes nouvelles ?"}, headers=analyste).json()
    assert r["auteur"] == "ASSISTANT" and "alerte" in r["contenu"]
    r = client.post(f"/api/assistant/conversations/{c['id']}/messages",
                    json={"contenu": "performances du modèle"}, headers=analyste).json()
    assert "PR-AUC" in r["contenu"]
    assert client.get(f"/api/assistant/conversations/{c['id']}/messages", headers=responsable).status_code == 404


def test_admin_utilisateurs_et_simulation(admin):
    email = f"test.{uuid.uuid4().hex[:6]}@fraudsense.demo"
    r = client.post("/api/admin/utilisateurs", json={"nom": "Test Analyste", "email": email, "role": "analyste",
                                                     "motDePasse": "motdepasse1"}, headers=admin)
    assert r.status_code == 201
    uid = r.json()["id"]
    assert client.post("/api/admin/utilisateurs", json={"nom": "Doublon", "email": email, "role": "analyste",
                                                        "motDePasse": "motdepasse1"}, headers=admin).status_code == 409
    assert client.patch(f"/api/admin/utilisateurs/{uid}", json={"actif": False}, headers=admin).json()["actif"] is False
    s = client.post("/api/admin/detection/simulation", json={"alerte": 0.122, "urgent": 0.9, "investigation": 0.02,
                                                            "nb_regles_s": 2, "confirmation": 0.0}, headers=admin).json()
    assert s["simule"]["Urgente"] > 0 and abs(s["simule"]["Urgente"] - s["actuel"]["Urgente"]) <= 5
    with moteur().begin() as c:
        c.execute(text("DELETE FROM journaux WHERE utilisateur_id = :u"), {"u": uid})
        c.execute(text("DELETE FROM utilisateurs WHERE utilisateur_id = :u"), {"u": uid})


def test_verification_import(admin):
    with moteur().connect() as c:
        avant = c.execute(text("SELECT coalesce(max(importation_id), 0) FROM importations_transactions")).scalar()
    csv = "compte,horodatage,type_operation,montant\nMA00000001,2026-12-30 10:00,VIREMENT_EMIS,500\n" \
          "MA99999999,2026-12-30 11:00,VIREMENT_EMIS,-3\n"
    r = client.post("/api/admin/importations/verifier", files={"fichier": ("ops.csv", io.BytesIO(csv.encode()), "text/csv")},
                    headers=admin).json()
    assert r["valide"] and r["lignes"] == 2 and r["rejetees"] == 1
    mauvais = client.post("/api/admin/importations/verifier", files={"fichier": ("ops.txt", io.BytesIO(b"x"), "text/plain")},
                          headers=admin).json()
    assert not mauvais["valide"]
    with moteur().begin() as c:     # la vérification de test ne reste pas dans l'historique des importations
        c.execute(text("DELETE FROM importations_transactions WHERE importation_id > :i"), {"i": avant})


def test_blocage_apres_echecs_et_mot_de_passe_oublie():
    email = f"inconnu.{uuid.uuid4().hex[:6]}@fraudsense.demo"
    codes = [client.post("/api/auth/connexion", json={"email": email, "motDePasse": "x"}).status_code for _ in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429          # bloqué après 5 échecs
    r1 = client.post("/api/auth/mot-de-passe-oublie", json={"email": email})
    r2 = client.post("/api/auth/mot-de-passe-oublie", json={"email": "s.elidrissi@fraudsense.demo"})
    assert r1.status_code == r2.status_code == 200
    assert r1.json() == r2.json()                              # on ne révèle pas si le compte existe


def test_deconnexion_revoque_le_jeton():
    h = jeton("s.elidrissi@fraudsense.demo")
    assert client.get("/api/auth/moi", headers=h).status_code == 200
    assert client.post("/api/auth/deconnexion", headers=h).status_code == 200
    assert client.get("/api/auth/moi", headers=h).status_code == 401      # le même jeton est refusé
    assert client.get("/api/auth/moi", headers=jeton("s.elidrissi@fraudsense.demo")).status_code == 200


# --- Assistant LLM (Groq) : testé sans Internet, avec un faux LLM qui appelle des outils ----------------------
def _faux_llm(script):
    """Renvoie une fonction qui remplace l'appel HTTP à Groq : chaque appel consomme une réponse du script."""
    reponses = iter(script)

    def appeler(self, messages):
        etape = next(reponses)
        if isinstance(etape, str):
            return {"choices": [{"message": {"role": "assistant", "content": etape}}]}
        nom, args = etape
        return {"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": [
            {"id": "x1", "type": "function", "function": {"name": nom, "arguments": json.dumps(args)}}]}}]}
    return appeler


def test_assistant_llm_outils_et_perimetre(monkeypatch):
    from fraudsense.api.services import assistant_llm as A
    from fraudsense.db.connexion import session
    from fraudsense.db import schema as S
    with session() as db:
        analyste = db.query(S.Utilisateur).filter_by(email="s.elidrissi@fraudsense.demo").one()
        resp = db.query(S.Utilisateur).filter_by(email="s.bennani@fraudsense.demo").one()
        admin = db.query(S.Utilisateur).filter_by(email="y.alaoui@fraudsense.demo").one()
        cfg = {"actif": True, "cle": "test", "modele": "test"}
        a = A.AssistantLLM(db, analyste, cfg)
        for nom, args in [("rechercher_alertes", {"niveaux": ["Urgente"], "statut": "NOUVELLE"}),
                          ("detail_compte", {"numero": "MA00001598"}), ("operations_compte", {"numero": "MA00001598"}),
                          ("regles_metier", {}), ("performances_modele", {}), ("classement_agences", {}),
                          ("indicateurs", {"mois": 6})]:
            texte, donnees = a.executer(nom, args)
            assert "erreur" not in json.loads(texte), nom
        # l'administrateur n'a pas accès aux comptes ; le responsable ne sort pas de son agence
        assert "non autorisé" in A.AssistantLLM(db, admin, cfg).executer("detail_compte", {"numero": "MA00001598"})[0]
        autre = db.execute(text("SELECT numero FROM comptes WHERE agence_id <> :a LIMIT 1"), {"a": resp.agence_id}).scalar()
        assert "erreur" in json.loads(A.AssistantLLM(db, resp, cfg).executer("detail_compte", {"numero": autre})[0])

        # conversation complète : le LLM appelle un outil puis rédige la réponse
        monkeypatch.setattr(A.AssistantLLM, "_appeler_llm", _faux_llm([
            ("rechercher_alertes", {"niveaux": ["Urgente"], "ouvertes_seulement": True}), "**Il y a** des alertes."]))
        conv = S.Conversation(utilisateur_id=analyste.utilisateur_id, titre="test LLM")
        db.add(conv); db.flush()
        m = a.repondre(conv, "Combien d'alertes urgentes ouvertes ?")
        assert m.contenu == "Il y a des alertes." and m.donnees["mode"] == "llm"
        assert m.donnees["outils"][0]["outil"] == "rechercher_alertes" and m.donnees["type"] == "alertes"
        db.rollback()


def test_assistant_bascule_sur_les_regles_si_groq_echoue(monkeypatch):
    from fraudsense.api.services import assistant_llm as A
    from fraudsense.db.connexion import session
    from fraudsense.db import schema as S

    def panne(self, messages):
        raise A.httpx.ConnectError("hors ligne")
    monkeypatch.setattr(A.AssistantLLM, "_appeler_llm", panne)
    with session() as db:
        u = db.query(S.Utilisateur).filter_by(email="s.elidrissi@fraudsense.demo").one()
        conv = S.Conversation(utilisateur_id=u.utilisateur_id, titre="test panne")
        db.add(conv); db.flush()
        m = A.AssistantLLM(db, u, {"actif": True, "cle": "x", "modele": "m"}).repondre(conv, "Quelles sont les règles ?")
        assert m.donnees["mode"] == "regles" and "injoignable" in m.donnees["erreurLLM"]
        db.rollback()


# --- SMS réels : Infobip remplacé par une fausse réponse, données remises en état à la fin ----------------
def test_sms_numero_et_lien_signe():
    from fraudsense.api.services.canaux import normaliser_numero, texte_gsm
    from fraudsense.api.services.liens_client import creer_jeton, lire_jeton
    assert normaliser_numero("06 12 34 56 78") == "212612345678"
    assert normaliser_numero("+212 6-12-34-56-78") == "212612345678"
    assert normaliser_numero("abc") is None
    j = creer_jeton(42)
    assert lire_jeton(j) == 42 and lire_jeton("43" + j[2:]) is None and lire_jeton("n'importe quoi") is None
    assert texte_gsm("bloquée à 3 h, êtes-vous là ? Opération reçue") == "bloquée à 3 h, etes-vous là ? Opération recue"


def test_sms_vers_le_numero_du_client_et_reponse(monkeypatch):
    from fraudsense.api.services import canaux
    envoyes = []

    class FausseReponse:
        status_code, text = 200, ""
        def json(self):
            return {"messages": [{"messageId": "faux-123", "status": {"groupName": "PENDING"}}]}

    def faux_post(url, json=None, headers=None, timeout=None):
        envoyes.append({"url": url, "corps": json, "auth": headers["Authorization"]})
        return FausseReponse()
    monkeypatch.setattr(canaux.httpx, "post", faux_post)
    for k, v in {"INFOBIP_API_KEY": "cle-test", "INFOBIP_BASE_URL": "test.api.infobip.com",
                 "APP_URL_PUBLIQUE": "http://192.168.1.20:5173"}.items():
        monkeypatch.setenv(k, v)

    with moteur().connect() as c:
        alerte, compte, statut, client_id = c.execute(text(
            "SELECT a.alerte_id, c.numero, a.statut, c.titulaire_id FROM alertes a JOIN comptes c USING (compte_id) "
            "WHERE a.niveau = 'Suspecte' AND a.statut = 'NOUVELLE' ORDER BY a.alerte_id LIMIT 1")).one()
        autre = c.execute(text("SELECT a.alerte_id FROM alertes a JOIN comptes c USING (compte_id) "
                               "JOIN clients cl ON cl.client_id = c.titulaire_id WHERE a.niveau = 'Suspecte' "
                               "AND a.statut = 'NOUVELLE' AND cl.telephone IS NULL AND c.numero <> :n LIMIT 1"),
                          {"n": compte}).scalar()
        max_notif = c.execute(text("SELECT COALESCE(max(notification_id), 0) FROM notifications")).scalar()
        tel_avant = c.execute(text("SELECT telephone FROM clients WHERE client_id = :c"), {"c": client_id}).scalar()
    adm, ana = jeton("y.alaoui@fraudsense.demo"), jeton("s.elidrissi@fraudsense.demo")
    try:
        assert client.put("/api/admin/clients/telephone", headers=adm,
                          json={"compte": compte, "telephone": "abc"}).status_code == 422
        r = client.put("/api/admin/clients/telephone", headers=adm, json={"compte": compte, "telephone": "06 12 34 56 78"})
        assert r.json()["telephone"].startswith("+212 6")
        etat = client.get("/api/admin/sms", headers=adm).json()
        assert etat["infobip"] and any(x["compte"] == compte for x in etat["clients"]) and "cle-test" not in str(etat)

        dossier = client.get(f"/api/alertes/{alerte}", headers=ana).json()
        assert dossier["sms"]["possible"] and dossier["sms"]["telephone"].startswith("+212")
        r = client.post(f"/api/alertes/{alerte}/notifier-client", headers=ana).json()
        assert r["statut"] == "ACCEPTE" and r["fournisseur"] == "INFOBIP"
        corps = envoyes[-1]["corps"]["messages"][0]
        assert corps["destinations"][0]["to"] == "212612345678" and envoyes[-1]["auth"] == "App cle-test"
        assert len(corps["text"]) <= 160
        lien = re.search(r"/#/r/(\S+)", corps["text"]).group(1)

        # un client sans numéro : rien ne part, et l'analyste sait pourquoi
        r = client.post(f"/api/alertes/{autre}/notifier-client", headers=ana)
        assert r.status_code == 409 and "numéro" in r.json()["detail"] and len(envoyes) == 1

        # le client ouvre le lien et conteste ; l'analyste le voit dans le dossier
        assert client.get("/api/public/reponse/1.faux").status_code == 404
        vue = client.get(f"/api/public/reponse/{lien}").json()
        assert vue["reponse"] is None and "score" not in vue
        assert client.post(f"/api/public/reponse/{lien}", json={"reponse": "CONTESTE"}).json()["statutAlerte"] == "EN_COURS"
        assert client.post(f"/api/public/reponse/{lien}", json={"reponse": "CONFIRME"}).status_code == 409
        dossier = client.get(f"/api/alertes/{alerte}", headers=ana).json()
        assert any(n["reponse"] == "CONTESTE" and n["envois"] for n in dossier["notifications"])

        # l'analyste confirme la fraude : le client reçoit automatiquement le SMS d'information
        dossier = client.patch(f"/api/alertes/{alerte}", headers=ana, json={"statut": "CONFIRMEE"}).json()
        info = [n for n in dossier["notifications"] if n["type"] == "INFORMATION_DECISION"]
        assert info and info[0]["envois"][0]["statut"] == "ACCEPTE" and len(envoyes) == 2
    finally:   # remise en état des données de démonstration
        with moteur().begin() as c:
            c.execute(text("DELETE FROM envois_messages WHERE notification_id IN (SELECT notification_id FROM "
                           "notifications WHERE alerte_id = :a)"), {"a": alerte})
            c.execute(text("DELETE FROM historique_alertes WHERE alerte_id = :a AND origine IN ('CLIENT', 'ANALYSTE')"),
                      {"a": alerte})
            c.execute(text("DELETE FROM analyses_fraude WHERE alerte_id = :a"), {"a": alerte})
            c.execute(text("DELETE FROM notifications WHERE notification_id > :m"), {"m": max_notif})
            c.execute(text("UPDATE notifications SET reponse = NULL, repondue_le = NULL WHERE alerte_id = :a"), {"a": alerte})
            c.execute(text("UPDATE alertes SET statut = :s, traitee_le = NULL, analyste_id = NULL WHERE alerte_id = :a"),
                      {"s": statut, "a": alerte})
            c.execute(text("UPDATE clients SET telephone = :t WHERE client_id = :c"), {"t": tel_avant, "c": client_id})


# --- Protections HTTP ------------------------------------------------------------------------------------
def test_cle_secrete_faible_refusee():
    from fraudsense.api.securite import verifier_cle
    for faible in (None, "", "court", "change-moi-par-une-longue-chaine-aleatoire", "cle-de-developpement-a-changer"):
        with pytest.raises(RuntimeError):
            verifier_cle(faible)
    assert verifier_cle("x" * 40) == b"x" * 40


def test_en_tetes_de_securite():
    r = client.get("/api/sante")
    assert r.headers["X-Content-Type-Options"] == "nosniff" and r.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'none'" in r.headers["Content-Security-Policy"] and r.headers["Cache-Control"] == "no-store"
    assert "Content-Security-Policy" not in client.get("/docs").headers     # la documentation reste utilisable


def test_limitation_des_requetes(monkeypatch):
    from fraudsense.api import protection
    monkeypatch.setenv("LIMITE_PUBLIC_MINUTE", "3")
    # nouvelle application de test pour repartir de compteurs vides
    from fastapi import FastAPI
    app2 = FastAPI()
    app2.add_middleware(protection.LimiteRequetes)

    @app2.get("/api/public/ping")
    def ping():
        return {"ok": True}
    c2 = TestClient(app2)
    codes = [c2.get("/api/public/ping").status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    r = c2.get("/api/public/ping")
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


def _nettoyer_import(avant_alerte: str, avant_op: str | None, importation_min: int):
    """Supprime tout ce qu'un test d'import a créé : la base de démonstration reste intacte."""
    from fraudsense.api.services.commun import date_reference
    with moteur().begin() as c:
        p = {"a": avant_alerte, "o": avant_op or "I0000000", "i": importation_min}
        c.execute(text("DELETE FROM alerte_operations WHERE operation_id > :o AND operation_id LIKE 'I%'"), p)
        for t in ("historique_alertes", "notifications", "analyses_fraude"):
            c.execute(text(f"DELETE FROM {t} WHERE alerte_id > :a"), p)
        c.execute(text("DELETE FROM alertes WHERE alerte_id > :a"), p)
        c.execute(text("DELETE FROM predictions WHERE operation_id > :o AND operation_id LIKE 'I%'"), p)
        c.execute(text("DELETE FROM operations WHERE operation_id > :o AND operation_id LIKE 'I%'"), p)
        c.execute(text("DELETE FROM importations_transactions WHERE importation_id > :i"), p)
    date_reference.cache_clear()


def test_import_analyse_et_cree_des_alertes():
    """Un fichier importé est réellement analysé : l'attaque produit un dossier Urgente chez l'analyste,
    les opérations normales restent normales, et un débit sur un compte bloqué est refusé."""
    admin, analyste = jeton("y.alaoui@fraudsense.demo"), jeton("s.elidrissi@fraudsense.demo")   # jetons neufs
    with moteur().connect() as c:
        avant_alerte = c.execute(text("SELECT max(alerte_id) FROM alertes")).scalar()
        avant_op = c.execute(text("SELECT max(operation_id) FROM operations WHERE operation_id LIKE 'I%'")).scalar()
        avant_imp = c.execute(text("SELECT coalesce(max(importation_id), 0) FROM importations_transactions")).scalar()
        derniere = c.execute(text("SELECT max(horodatage) FROM operations")).scalar()
        # le compte de la victime a peut-être été bloqué pendant une démonstration : état sauvegardé puis restauré
        etat = c.execute(text("SELECT bloque, bloque_le, bloque_par, motif_blocage FROM comptes "
                              "WHERE numero = 'MA00000033'")).mappings().one()
    with moteur().begin() as c:
        c.execute(text("UPDATE comptes SET bloque = false WHERE numero = 'MA00000033'"))
    jour = (derniere + timedelta(days=2)).strftime("%Y-%m-%d")   # > 24 h : toujours un nouveau dossier
    csv = ("compte,horodatage,type_operation,montant,compte_partenaire\n"
           f"MA00002598,{jour} 09:12,DEPOT_ESPECES,3200,\n"
           f"MA00000033,{jour} 14:02,VIREMENT_EMIS,36000,MA00011691\n"
           f"MA00000033,{jour} 14:09,VIREMENT_EMIS,12000,MA00011691\n")
    fichier = lambda: {"fichier": ("demo.csv", io.BytesIO(csv.encode()), "text/csv")}
    try:
        r = client.post("/api/admin/importations", files=fichier(), headers=admin).json()
        assert r["valide"] and r["statut"] == "TERMINEE" and r["acceptees"] == 3
        a = r["analyse"]
        assert a["virementsRecusCrees"] == 2 and a["niveaux"].get("Normale", 0) >= 1
        urgentes = [x for x in a["alertesCreees"] if x["compte"] == "MA00000033"]
        assert urgentes and urgentes[0]["niveau"] == "Urgente"
        rep = client.get(f"/api/alertes/{urgentes[0]['alerte']}", headers=analyste)
        assert rep.status_code == 200, rep.text
        dossier = rep.json()
        assert dossier["statut"] == "NOUVELLE" and dossier["operations"][0]["explication"]["contributions"]
        assert any("import" in (h["commentaire"] or "") for h in dossier["historique"])
        assert client.get("/api/sante").json()["dateReference"].startswith(jour)

        # Blocage du compte depuis le dossier, puis débit refusé à l'import suivant
        b = client.post(f"/api/alertes/{urgentes[0]['alerte']}/bloquer", json={"motif": "Test"}, headers=analyste)
        assert b.status_code == 200 and b.json()["bloque"]
        assert client.post(f"/api/alertes/{urgentes[0]['alerte']}/bloquer", json={}, headers=analyste).status_code == 409
        dossier = client.get(f"/api/alertes/{urgentes[0]['alerte']}", headers=analyste).json()
        assert dossier["blocage"]["bloque"] and any("bloquées" in (h["commentaire"] or "") for h in dossier["historique"])
        csv = ("compte,horodatage,type_operation,montant\n"
               f"MA00000033,{jour} 18:00,RETRAIT_ESPECES,300\nMA00000033,{jour} 18:05,DEPOT_ESPECES,100\n")
        v = client.post("/api/admin/importations/verifier", files=fichier(), headers=admin).json()
        assert v["acceptees"] == 1 and any("bloqué" in x for x in v["avertissements"])
        assert client.post(f"/api/alertes/{urgentes[0]['alerte']}/debloquer", json={}, headers=analyste).json()["bloque"] is False
        assert client.post(f"/api/alertes/{urgentes[0]['alerte']}/bloquer", json={}, headers=admin).status_code == 403
    finally:
        with moteur().begin() as c:
            c.execute(text("UPDATE comptes SET bloque = :bloque, bloque_le = :bloque_le, bloque_par = :bloque_par, "
                           "motif_blocage = :motif_blocage WHERE numero = 'MA00000033'"), dict(etat))
            c.execute(text("DELETE FROM journaux WHERE action IN ('BLOCAGE_COMPTE', 'DEBLOCAGE_COMPTE') "
                           "AND details->>'alerte' > :a"), {"a": avant_alerte})
        _nettoyer_import(avant_alerte, avant_op, avant_imp)


def test_a_suivre_et_filtres_de_liste():
    """Cartes « à suivre » du tableau de bord et filtres de liste correspondants."""
    analyste, responsable = jeton("s.elidrissi@fraudsense.demo"), jeton("s.bennani@fraudsense.demo")
    r = client.get("/api/tableau-de-bord/a-suivre", headers=analyste)
    assert r.status_code == 200
    s = r.json()
    assert set(s) == {"reponses", "mesDossiers", "comptesBloques"}
    assert s["mesDossiers"]["total"] == client.get("/api/alertes", params={"mes": True, "statut": "EN_COURS"},
                                                   headers=analyste).json()["total"]
    assert all(x["statut"] == "EN_COURS" for x in s["mesDossiers"]["items"])
    assert client.get("/api/alertes", params={"reponse": "CONTESTE"}, headers=analyste).status_code == 200
    assert client.get("/api/alertes", params={"bloque": True}, headers=analyste).status_code == 200
    # le responsable ne voit que son agence et n'a pas de dossiers à lui
    assert client.get("/api/tableau-de-bord/a-suivre", headers=responsable).json()["mesDossiers"]["total"] == 0
