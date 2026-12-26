"""Tests de l'API sur la base PostgreSQL chargée (``python -m fraudsense.db.chargement``).

Lancer :  pytest tests -q
Les tests qui modifient la base (traitement d'une alerte, création d'utilisateur…) remettent ou isolent ce qu'ils
touchent : on peut les relancer autant de fois que l'on veut.
"""
import io
import json
import re
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from fraudsense.api.main import app
from fraudsense.db.connexion import moteur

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
    assert r["statut"] == "ok" and r["operations"] > 1_000_000 and r["dateReference"].startswith("2022-12-31")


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


def test_reponse_client(analyste):
    with moteur().connect() as c:
        nid, aid = c.execute(text("SELECT notification_id, alerte_id FROM notifications WHERE type = 'DEMANDE_CONFIRMATION' "
                                  "AND reponse IS NULL LIMIT 1")).one()
    try:
        r = client.post(f"/api/notifications/{nid}/reponse", json={"reponse": "CONTESTE"}, headers=analyste).json()
        assert r["statutAlerte"] == "EN_COURS"
        assert client.post(f"/api/notifications/{nid}/reponse", json={"reponse": "CONFIRME"}, headers=analyste).status_code == 409
    finally:
        with moteur().begin() as c:
            c.execute(text("UPDATE notifications SET reponse = NULL, repondue_le = NULL WHERE notification_id = :n"), {"n": nid})
            c.execute(text("DELETE FROM historique_alertes WHERE alerte_id = :a AND origine = 'CLIENT'"), {"a": aid})
            c.execute(text("UPDATE alertes SET statut = 'NOUVELLE' WHERE alerte_id = :a"), {"a": aid})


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


def test_assistant(analyste, responsable):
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
    csv = "compte,horodatage,type_operation,montant\nMA00000001,2022-12-30 10:00,VIREMENT_EMIS,500\n" \
          "MA99999999,2022-12-30 11:00,VIREMENT_EMIS,-3\n"
    r = client.post("/api/admin/importations/verifier", files={"fichier": ("ops.csv", io.BytesIO(csv.encode()), "text/csv")},
                    headers=admin).json()
    assert r["valide"] and r["lignes"] == 2 and r["rejetees"] == 1
    mauvais = client.post("/api/admin/importations/verifier", files={"fichier": ("ops.txt", io.BytesIO(b"x"), "text/plain")},
                          headers=admin).json()
    assert not mauvais["valide"]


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


def test_sms_reel_compte_demo_et_reponse_du_client(monkeypatch):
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
                 "SMS_NUMERO_DEMO": "0612345678", "APP_URL_PUBLIQUE": "http://192.168.1.20:5173"}.items():
        monkeypatch.setenv(k, v)

    with moteur().connect() as c:
        alerte, compte, statut = c.execute(text(
            "SELECT a.alerte_id, c.numero, a.statut FROM alertes a JOIN comptes c USING (compte_id) "
            "WHERE a.niveau = 'Suspecte' AND a.statut = 'NOUVELLE' ORDER BY a.alerte_id LIMIT 1")).one()
        autre = c.execute(text("SELECT a.alerte_id FROM alertes a JOIN comptes c USING (compte_id) WHERE a.niveau = "
                               "'Suspecte' AND a.statut = 'NOUVELLE' AND c.numero <> :n LIMIT 1"), {"n": compte}).scalar()
        avant = c.execute(text("SELECT valeur FROM parametres WHERE cle = 'sms_demo'")).scalar()
    adm, ana = jeton("y.alaoui@fraudsense.demo"), jeton("s.elidrissi@fraudsense.demo")
    max_notif = None
    try:
        with moteur().connect() as c:
            max_notif = c.execute(text("SELECT COALESCE(max(notification_id), 0) FROM notifications")).scalar()
        assert client.put("/api/admin/sms/compte-demo", headers=adm, json={"compte": compte}).status_code == 200
        etat = client.get("/api/admin/sms", headers=adm).json()
        assert etat["infobip"] and etat["compteDemo"] == compte and "cle-test" not in str(etat)

        r = client.post(f"/api/alertes/{alerte}/notifier-client", headers=ana).json()
        assert r["statut"] == "ACCEPTE" and r["fournisseur"] == "INFOBIP"
        corps = envoyes[-1]["corps"]["messages"][0]
        assert corps["destinations"][0]["to"] == "212612345678" and envoyes[-1]["auth"] == "App cle-test"
        lien = re.search(r"/#/r/(\S+)", corps["text"]).group(1)
        assert len(corps["text"]) <= 160

        # une alerte d'un autre compte : rien ne part vraiment
        assert client.post(f"/api/alertes/{autre}/notifier-client", headers=ana).json()["statut"] == "SIMULE"
        assert len(envoyes) == 1

        # le client ouvre le lien et conteste
        assert client.get("/api/public/reponse/1.faux").status_code == 404
        vue = client.get(f"/api/public/reponse/{lien}").json()
        assert vue["reponse"] is None and "score" not in vue
        assert client.post(f"/api/public/reponse/{lien}", json={"reponse": "CONTESTE"}).json()["statutAlerte"] == "EN_COURS"
        assert client.post(f"/api/public/reponse/{lien}", json={"reponse": "CONFIRME"}).status_code == 409
        dossier = client.get(f"/api/alertes/{alerte}", headers=ana).json()
        assert any(n["reponse"] == "CONTESTE" and n["envois"] for n in dossier["notifications"])
    finally:   # remise en état des données de démonstration
        with moteur().begin() as c:
            c.execute(text("DELETE FROM envois_messages WHERE notification_id > :m"), {"m": max_notif or 0})
            c.execute(text("DELETE FROM historique_alertes WHERE alerte_id IN (:a, :b) AND origine = 'CLIENT'"),
                      {"a": alerte, "b": autre})
            c.execute(text("DELETE FROM notifications WHERE notification_id > :m"), {"m": max_notif or 0})
            c.execute(text("UPDATE alertes SET statut = :s, traitee_le = NULL WHERE alerte_id = :a"), {"s": statut, "a": alerte})
            if avant is None:
                c.execute(text("DELETE FROM parametres WHERE cle = 'sms_demo'"))
            else:
                c.execute(text("UPDATE parametres SET valeur = CAST(:v AS jsonb) WHERE cle = 'sms_demo'"),
                          {"v": json.dumps(avant)})
