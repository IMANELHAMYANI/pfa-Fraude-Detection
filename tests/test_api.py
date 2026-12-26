"""Tests de l'API sur la base PostgreSQL chargée (``python -m fraudsense.db.chargement``).

Lancer :  pytest tests -q
Les tests qui modifient la base (traitement d'une alerte, création d'utilisateur…) remettent ou isolent ce qu'ils
touchent : on peut les relancer autant de fois que l'on veut.
"""
import io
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
