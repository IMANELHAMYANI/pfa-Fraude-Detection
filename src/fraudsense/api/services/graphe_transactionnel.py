"""GrapheTransactionnel (diagramme de classes) : le voisinage d'un compte, construit à la demande depuis la base.

On ne charge que les opérations utiles : celles du compte, puis celles des comptes liés (jusqu'à deux sauts),
et on réutilise le module ``fraudsense.features.graphe`` du notebook 06.
"""
import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

from fraudsense.api.services.commun import numero
from fraudsense.features import graphe as G

REQUETE = """
SELECT o.operation_id, o.compte_id, o.horodatage, o.type_operation, o.montant, o.compte_partenaire,
       o.est_recurrent, COALESCE(p.niveau, 'Normale') AS niveau
FROM operations o LEFT JOIN predictions p ON p.operation_id = o.operation_id
WHERE o.compte_id = ANY(:comptes)
  AND (o.compte_partenaire IS NOT NULL OR o.type_operation IN ('RETRAIT_ESPECES', 'RETRAIT_CARTE'))
"""


class GrapheTransactionnel:
    def __init__(self, db: Session):
        self.db = db

    def _operations(self, comptes: set[int]) -> pd.DataFrame:
        r = self.db.execute(text(REQUETE), {"comptes": list(comptes)})
        df = pd.DataFrame(r.fetchall(), columns=list(r.keys()))
        if df.empty:
            return df
        df["montant"] = df["montant"].astype(float)
        # Pour l'analyste, une arête « signalée » est une opération en alerte (jamais la vérité terrain)
        df["est_fraude"] = df["niveau"].ne("Normale").astype(int)
        return df

    def _voisins(self, ops: pd.DataFrame) -> set[int]:
        """Comptes de la banque reliés : partenaires internes, et autres clients d'un même partenaire externe."""
        part = ops["compte_partenaire"].dropna()
        internes = {int(p[2:]) for p in part if p.startswith("MA")}
        externes = [p for p in part.unique() if p.startswith("EXT")]
        if externes:
            r = self.db.execute(text("SELECT DISTINCT compte_id FROM operations WHERE compte_partenaire = ANY(:p)"),
                                {"p": externes})
            internes |= {x for (x,) in r}
        r = self.db.execute(text("SELECT DISTINCT compte_id FROM operations WHERE compte_partenaire = ANY(:p)"),
                            {"p": [numero(c) for c in ops["compte_id"].unique()]})
        return internes | {x for (x,) in r}

    def _titulaires(self, noeuds: list[str]) -> dict[str, str]:
        """Nom du titulaire de chaque compte de la banque présent dans le graphe."""
        internes = [n for n in noeuds if n.startswith("MA")]
        if not internes:
            return {}
        r = self.db.execute(text("SELECT c.numero, cl.nom_affiche FROM comptes c "
                                 "JOIN clients cl ON cl.client_id = c.titulaire_id WHERE c.numero = ANY(:n)"),
                            {"n": internes})
        return dict(r.fetchall())

    @staticmethod
    def _libelles(n: str, type_noeud: str, titulaires: dict[str, str]) -> dict:
        """Ce qu'on écrit sous un nœud : un nom lisible (libelle) et l'identifiant (sousLibelle)."""
        if type_noeud == "especes":
            return {"libelle": "Espèces retirées", "sousLibelle": f"par {n.split('|')[0]}"}
        if n.startswith("MA"):
            return {"libelle": titulaires.get(n, "Client de la banque"), "sousLibelle": n}
        # Partenaire externe : « EXT-AB-41403269 » = compte 41403269 dans la banque AB (codes Berka)
        _, banque, compte = (n.split("-", 2) + ["", ""])[:3] if n.startswith("EXT-") else ("", *n.split("-", 1))
        return {"libelle": f"Banque externe {banque}" if banque else "Partenaire externe", "sousLibelle": f"Compte {compte or n}"}

    def voisinage(self, compte: int, profondeur: int = 2, debut=None, fin=None, montant_min: float = 0,
                  sans_recurrents: bool = False, sans_especes: bool = False, max_aretes: int = 250) -> dict:
        comptes, frontiere = {compte}, {compte}
        ops = self._operations(comptes)
        for _ in range(profondeur - 1):
            if ops.empty:
                break
            frontiere = self._voisins(ops[ops["compte_id"].isin(frontiere)]) - comptes
            if not frontiere:
                break
            comptes |= frontiere
            ops = pd.concat([ops, self._operations(frontiere)], ignore_index=True)
        if ops.empty:
            return {"centre": numero(compte), "noeuds": [], "aretes": [], "resume": {}}

        a = G.aretes(ops)
        g = G.sous_graphe(a, compte, profondeur=profondeur, max_aretes=max_aretes, debut=debut, fin=fin,
                          montant_min=montant_min, sans_recurrents=sans_recurrents, sans_especes=sans_especes)
        signales = set(ops.loc[ops["est_fraude"] == 1, "compte_id"].map(numero))
        titulaires = self._titulaires([n for n, d in g.nodes(data=True) if d["type"] != "especes"])
        noeuds = [{"id": n, "type": "centre" if n == g.graph["centre"] else d["type"],
                   **self._libelles(n, d["type"], titulaires),
                   "compte": n if d["type"] == "interne" else None, "signale": n in signales}
                  for n, d in g.nodes(data=True)]
        aretes = [{"source": s, "cible": c, "nb": int(d["nb"]), "total": round(float(d["total"]), 2),
                   "premiere": d["premiere"].isoformat(), "derniere": d["derniere"].isoformat(),
                   "signalee": bool(d["fraude"])} for s, c, d in g.edges(data=True)]
        return {"centre": g.graph["centre"], "noeuds": noeuds, "aretes": aretes,
                "resume": G.resume_compte(a, compte, debut=debut, fin=fin, montant_min=montant_min,
                                          sans_recurrents=sans_recurrents, sans_especes=sans_especes)}
