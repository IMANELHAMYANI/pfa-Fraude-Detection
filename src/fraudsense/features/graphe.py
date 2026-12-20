"""Graphe transactionnel : qui envoie de l'argent à qui, et quand.

- **Nœuds** : les comptes de la banque (``MA…``), les comptes partenaires externes (``EXT-…``) et un nœud
  ``ESPECES`` par compte pour représenter les retraits d'espèces (l'argent qui sort du circuit bancaire).
- **Arêtes** : un virement (émetteur -> bénéficiaire) ou un retrait d'espèces (compte -> ``ESPECES``),
  avec la date, le montant et l'identifiant de l'opération.

Le module sert à trois choses :
1. décrire la structure des relations entre comptes (notebook 06) ;
2. calculer des **variables de graphe causales** pour le modèle (uniquement le passé) ;
3. fournir à l'analyste un **sous-graphe filtrable** autour d'un compte (application).
"""
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd

from fraudsense.features.temporel import JOUR_S, _cles, somme_passee

ESPECES = "ESPECES"


def _numero(compte_id) -> str:
    return f"MA{int(compte_id):08d}"


# --- Arêtes ---------------------------------------------------------------------------------

def aretes(ops: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par flux d'argent entre deux nœuds.

    Un virement entre deux comptes de la banque apparaît deux fois dans les opérations (émis et reçu) :
    on ne garde que le côté émetteur. Les virements reçus d'un partenaire externe sont gardés tels quels.
    """
    t = ops["type_operation"].astype(str)
    part = ops["compte_partenaire"].astype("string")
    interne = part.str.startswith("MA").fillna(False)
    compte = ops["compte_id"].map(_numero)

    emis = ops[(t == "VIREMENT_EMIS") & part.notna()]
    recu = ops[(t == "VIREMENT_RECU") & part.notna() & ~interne]
    retraits = ops[t.isin(["RETRAIT_ESPECES", "RETRAIT_CARTE"])]

    def bloc(df, source, cible, nature):
        return pd.DataFrame({
            "source": source.to_numpy(), "cible": cible.to_numpy(), "horodatage": df["horodatage"].to_numpy(),
            "montant": df["montant"].to_numpy(), "nature": nature, "operation_id": df["operation_id"].to_numpy(),
            "est_fraude": df["est_fraude"].to_numpy(), "est_recurrent": df["est_recurrent"].to_numpy(),
        })

    return pd.concat([
        bloc(emis, compte[emis.index], part[emis.index], "VIREMENT"),
        bloc(recu, part[recu.index], compte[recu.index], "VIREMENT"),
        bloc(retraits, compte[retraits.index], pd.Series(ESPECES, index=retraits.index), "ESPECES"),
    ], ignore_index=True).sort_values("horodatage", ignore_index=True)


def filtrer(a: pd.DataFrame, debut=None, fin=None, montant_min: float = 0.0,
            sans_recurrents: bool = False, sans_especes: bool = False) -> pd.DataFrame:
    """Filtres de l'outil analyste : période, montant minimal, paiements récurrents, espèces."""
    m = pd.Series(True, index=a.index)
    if debut is not None:
        m &= a["horodatage"] >= pd.Timestamp(debut)
    if fin is not None:
        m &= a["horodatage"] <= pd.Timestamp(fin)
    if montant_min:
        m &= a["montant"] >= montant_min
    if sans_recurrents:
        m &= ~a["est_recurrent"]
    if sans_especes:
        m &= a["nature"] != "ESPECES"
    return a[m]


def construire_graphe(a: pd.DataFrame) -> nx.DiGraph:
    """Graphe orienté agrégé : une arête par couple (source, cible), avec nombre, total et dates.
    Chaque compte a son propre nœud ``ESPECES`` pour que les retraits ne relient pas les comptes entre eux."""
    a = a.assign(cible=np.where(a["cible"] == ESPECES, a["source"] + "|" + ESPECES, a["cible"]))
    agg = a.groupby(["source", "cible"]).agg(
        nb=("montant", "size"), total=("montant", "sum"), premiere=("horodatage", "min"),
        derniere=("horodatage", "max"), fraude=("est_fraude", "max")).reset_index()
    g = nx.from_pandas_edgelist(agg, "source", "cible", edge_attr=["nb", "total", "premiere", "derniere", "fraude"],
                                create_using=nx.DiGraph)
    for n in g.nodes:
        g.nodes[n]["type"] = "especes" if n.endswith(ESPECES) else ("interne" if n.startswith("MA") else "externe")
    return g


# --- Outil analyste ----------------------------------------------------------------------------

def sous_graphe(a: pd.DataFrame, compte, profondeur: int = 2, max_aretes: int = 300, **filtres) -> nx.DiGraph:
    """Voisinage d'un compte jusqu'à ``profondeur`` sauts, après filtrage (période, montant…).
    ``compte`` : identifiant numérique ou numéro ``MA…``."""
    centre = compte if isinstance(compte, str) else _numero(compte)
    a = filtrer(a, **filtres)
    a_sans_esp = a[a["cible"] != ESPECES]
    noeuds, frontiere = {centre}, {centre}
    for _ in range(profondeur):
        voisins = set(a_sans_esp.loc[a_sans_esp["source"].isin(frontiere), "cible"]) | \
                  set(a_sans_esp.loc[a_sans_esp["cible"].isin(frontiere), "source"])
        frontiere = voisins - noeuds
        noeuds |= voisins
        if not frontiere:
            break
    sel = a[a["source"].isin(noeuds) & (a["cible"].isin(noeuds) | (a["cible"] == ESPECES))]
    if len(sel) > max_aretes:  # garder les flux les plus importants
        sel = sel.nlargest(max_aretes, "montant")
    g = construire_graphe(sel)
    g.graph["centre"] = centre
    return g


def resume_compte(a: pd.DataFrame, compte, **filtres) -> dict:
    centre = compte if isinstance(compte, str) else _numero(compte)
    a = filtrer(a, **filtres)
    sortants = a[(a["source"] == centre) & (a["nature"] == "VIREMENT")]
    entrants = a[a["cible"] == centre]
    retraits = a[(a["source"] == centre) & (a["nature"] == "ESPECES")]
    return {
        "compte": centre,
        "beneficiaires_distincts": int(sortants["cible"].nunique()),
        "emetteurs_distincts": int(entrants["source"].nunique()),
        "virements_emis_dh": round(float(sortants["montant"].sum()), 2),
        "virements_recus_dh": round(float(entrants["montant"].sum()), 2),
        "retraits_especes_dh": round(float(retraits["montant"].sum()), 2),
    }


def dessiner(g: nx.DiGraph, ax=None, titre: str | None = None, montrer_fraudes: bool = False):
    """Dessin du sous-graphe : centre en noir, comptes de la banque en bleu, partenaires externes en gris,
    retraits d'espèces en orange. Épaisseur = montant total. ``montrer_fraudes`` colore en rouge les flux
    frauduleux connus (vérité terrain, pour la démonstration uniquement)."""
    ax = ax or plt.subplots(figsize=(8, 6))[1]
    centre = g.graph.get("centre")
    couleurs = {"interne": "#3b6fb6", "externe": "#9aa0a6", "especes": "#e08a1e"}
    pos = nx.spring_layout(g, seed=1, k=0.9)
    nx.draw_networkx_nodes(g, pos, ax=ax, node_size=[500 if n == centre else 220 for n in g.nodes],
                           node_color=["#111111" if n == centre else couleurs[g.nodes[n]["type"]] for n in g.nodes])
    totaux = np.array([d["total"] for *_, d in g.edges(data=True)]) if g.number_of_edges() else np.array([1])
    largeurs = 0.8 + 4 * totaux / totaux.max()
    rouges = [montrer_fraudes and d["fraude"] == 1 for *_, d in g.edges(data=True)]
    nx.draw_networkx_edges(g, pos, ax=ax, width=largeurs, edge_color=["#d23f4f" if r else "#7a7a7a" for r in rouges],
                           arrows=True, arrowsize=12, connectionstyle="arc3,rad=0.08")
    etiquettes = {n: ("Espèces" if n.endswith(ESPECES) else n.replace("EXT-", "")[:14]) for n in g.nodes}
    nx.draw_networkx_labels(g, pos, labels=etiquettes, ax=ax, font_size=7)
    ax.set_title(titre or f"Relations du compte {centre}")
    ax.axis("off")
    return ax


# --- Variables de graphe causales -----------------------------------------------------------------

def variables_graphe(ops: pd.DataFrame) -> pd.DataFrame:
    """Variables calculées uniquement avec le passé, pour chaque opération.

    Côté bénéficiaire d'un virement émis :
    - ``dest_nb_emetteurs_avant`` : nombre de comptes distincts lui ayant déjà envoyé de l'argent ;
    - ``dest_jamais_vu`` : ce bénéficiaire n'a jamais reçu d'argent de personne auparavant.
    Côté compte qui reçoit :
    - ``emetteur_nouveau`` : premier virement reçu de cet émetteur ;
    - ``ratio_sortie_vs_recu_24h`` : débits du compte sur 24 h rapportés à ce qu'il a reçu sur 24 h
      (proche de 1 quand l'argent ne fait que transiter).
    """
    ops = ops.sort_values(["compte_id", "horodatage"], kind="stable", ignore_index=True)
    a = aretes(ops)
    a = a[a["nature"] == "VIREMENT"].sort_values("horodatage", kind="stable")
    nouveau_couple = ~a.duplicated(["cible", "source"])
    a["dest_nb_emetteurs_avant"] = nouveau_couple.astype(int).groupby(a["cible"]).cumsum() - nouveau_couple.astype(int)
    a["dest_jamais_vu"] = a.groupby("cible").cumcount() == 0
    # les deux côtés d'un virement interne partagent la même arête : on la rattache aux deux opérations
    cote_dest = a.set_index("operation_id")[["dest_nb_emetteurs_avant", "dest_jamais_vu"]]

    out = pd.DataFrame({"operation_id": ops["operation_id"]})
    t = ops["type_operation"].astype(str)
    emis = (t == "VIREMENT_EMIS").to_numpy()
    out["dest_nb_emetteurs_avant"] = np.where(emis, ops["operation_id"].map(cote_dest["dest_nb_emetteurs_avant"]), np.nan)
    out["dest_jamais_vu"] = emis & ops["operation_id"].map(cote_dest["dest_jamais_vu"]).fillna(False).astype(bool).to_numpy()

    recu = (t == "VIREMENT_RECU").to_numpy()
    part = ops["compte_partenaire"].astype("string")
    vu = ops.assign(p=part).duplicated(["compte_id", "p"]).to_numpy()
    out["emetteur_nouveau"] = recu & part.notna().to_numpy() & ~vu

    cle = _cles(ops)
    debit = ops["sens"].astype(str).eq("DEBIT").to_numpy() & ~ops["est_automatique"].to_numpy()
    recu_24h = somme_passee(cle, np.where(recu, ops["montant"], 0.0), JOUR_S)
    sortie_24h = somme_passee(cle, np.where(debit, ops["montant"], 0.0), JOUR_S, inclure_courant=True)
    out["ratio_sortie_vs_recu_24h"] = np.where(debit & (recu_24h > 0), sortie_24h / np.maximum(recu_24h, 1), 0.0)
    return out


VARIABLES = ["dest_nb_emetteurs_avant", "dest_jamais_vu", "emetteur_nouveau", "ratio_sortie_vs_recu_24h"]
