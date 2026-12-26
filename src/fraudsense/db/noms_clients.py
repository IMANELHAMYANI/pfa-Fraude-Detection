"""Donne des noms fictifs lisibles aux clients d'une base déjà chargée, sans tout recharger.

    python -m fraudsense.db.noms_clients

Les noms sont les mêmes que ceux qu'attribue ``chargement`` (même graine) : relancer ne change rien.
"""
import time

import pandas as pd
from sqlalchemy import text

from fraudsense.data.noms import noms_fictifs
from fraudsense.db.connexion import moteur


def main() -> None:
    t0 = time.time()
    with moteur().begin() as conn:
        clients = pd.DataFrame(conn.execute(text("SELECT client_id, sexe FROM clients")).fetchall(),
                               columns=["client_id", "sexe"])
        clients["nom_affiche"] = noms_fictifs(clients)
        conn.execute(text("CREATE TEMP TABLE noms (client_id int PRIMARY KEY, nom text) ON COMMIT DROP"))
        conn.execute(text("INSERT INTO noms VALUES (:client_id, :nom_affiche)"),
                     clients[["client_id", "nom_affiche"]].to_dict("records"))
        n = conn.execute(text("UPDATE clients c SET nom_affiche = n.nom FROM noms n WHERE n.client_id = c.client_id")).rowcount
        exemples = conn.execute(text("SELECT nom_affiche FROM clients ORDER BY client_id LIMIT 3")).scalars().all()
    print(f"{n} clients renommés en {time.time() - t0:.1f} s, par exemple : {', '.join(exemples)}")


if __name__ == "__main__":
    main()
