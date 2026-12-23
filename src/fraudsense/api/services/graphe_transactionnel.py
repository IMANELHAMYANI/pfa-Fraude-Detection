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
        noeuds = [{"id": n, "type": "centre" if n == g.graph["centre"] else d["type"],
                   "libelle": "Espèces" if d["type"] == "especes" else n,
                   "compte": n if d["type"] == "interne" else None, "signale": n in signales}
                  for n, d in g.nodes(data=True)]
        aretes = [{"source": s, "cible": c, "nb": int(d["nb"]), "total": round(float(d["total"]), 2),
                   "premiere": d["premiere"].isoformat(), "derniere": d["derniere"].isoformat(),
                   "signalee": bool(d["fraude"])} for s, c, d in g.edges(data=True)]
        return {"centre": g.graph["centre"], "noeuds": noeuds, "aretes": aretes,
                "resume": G.resume_compte(a, compte, debut=debut, fin=fin, montant_min=montant_min,
                                          sans_recurrents=sans_recurrents, sans_especes=sans_especes)}
