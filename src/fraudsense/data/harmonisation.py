"""Harmonisation de Berka vers le schéma commun du projet.

Toutes les étapes suivantes (injection des fraudes, étude temporelle, graphe, modèles, base de données,
API) travaillent sur ce schéma unique :

- ``agences``    : une agence par district Berka ;
- ``clients``    : le titulaire de chaque compte (les mandataires sont gardés à part) ;
- ``comptes``    : compte, agence, titulaire, carte, crédit ;
- ``operations`` : une ligne par opération, montants en dirhams, date récente, heure, canal.

Choix (justifiés dans le notebook 03) :
- montants convertis de CZK en DH au taux ``config.TAUX_CZK_DH`` ;
- dates décalées de ``config.DECALAGE_ANNEES`` ans (même jour et même mois) ;
- Berka ne donne pas l'heure : elle est attribuée selon le profil horaire **légitime** de PaySim
  pour le type d'opération correspondant, avec un créneau habituel propre à chaque client ;
  les opérations automatiques (intérêts, frais, ordres permanents, pensions) sont passées au
  traitement de nuit de la banque, à 6 h.
"""
import numpy as np
import pandas as pd

from fraudsense import config

# --- Types d'opération, canal et caractère automatique ------------------------------

MOTIFS_RECURRENTS = {"CHARGES_MENAGE", "ASSURANCE", "MENSUALITE_CREDIT", "LEASING", "PENSION"}
MOTIFS_FRAIS = {"FRAIS_RELEVE", "PENALITE"}

# Type d'opération Berka -> type PaySim dont on reprend le profil horaire légitime
EQUIVALENT_PAYSIM = {
    "DEPOT_ESPECES": "CASH_IN",
    "RETRAIT_ESPECES": "CASH_OUT",
    "VIREMENT_EMIS": "TRANSFER",
    "VIREMENT_RECU": "TRANSFER",
    "RETRAIT_CARTE": "PAYMENT",
}

HEURE_TRAITEMENT_AUTOMATIQUE = 6


def typer_operations(ops: pd.DataFrame) -> pd.DataFrame:
    """Ajoute ``type_operation``, ``canal``, ``est_automatique`` et ``est_recurrent``.

    Dans Berka, les frais de relevé et les pénalités sont codés comme des retraits d'espèces,
    et les intérêts n'ont pas de nature d'opération : on les isole dans leurs propres types.
    """
    op = ops["operation"].astype(str)
    motif = ops["motif"].astype(str)
    type_op = np.select(
        [motif.isin(MOTIFS_FRAIS), motif.eq("INTERETS")],
        ["FRAIS_BANCAIRES", "INTERETS"],
        default=op,
    )
    canal = pd.Series(type_op, index=ops.index).map({
        "DEPOT_ESPECES": "GUICHET", "RETRAIT_ESPECES": "GUICHET", "RETRAIT_CARTE": "CARTE",
        "VIREMENT_EMIS": "VIREMENT", "VIREMENT_RECU": "VIREMENT",
        "FRAIS_BANCAIRES": "AUTOMATIQUE", "INTERETS": "AUTOMATIQUE",
    })
    est_recurrent = motif.isin(MOTIFS_RECURRENTS).to_numpy()
    est_auto = canal.eq("AUTOMATIQUE").to_numpy() | est_recurrent
    return ops.assign(
        type_operation=pd.Categorical(type_op),
        canal=pd.Categorical(canal),
        est_automatique=est_auto,
        est_recurrent=est_recurrent,
    )


# --- Montants et dates ---------------------------------------------------------------

def convertir_montants(ops: pd.DataFrame, taux: float = config.TAUX_CZK_DH) -> pd.DataFrame:
    """CZK -> DH, arrondi au centime. Le solde avant est recalculé à partir du solde après."""
    out = ops.copy()
    for col in ("montant", "montant_signe", "solde_apres"):
        out[col] = (out[col] * taux).round(2)
    out["solde_avant"] = (out["solde_apres"] - out["montant_signe"]).round(2)
    return out


def decaler(dates: pd.Series, annees: int = config.DECALAGE_ANNEES) -> pd.Series:
    """Décale d'un nombre entier d'années : même jour et même mois (fins de mois conservées).
    Avec un multiple de 4 ans, les années bissextiles restent bissextiles."""
    return dates + pd.DateOffset(years=annees)


# --- Heures ----------------------------------------------------------------------------

def profil_horaire_legitime(paysim: pd.DataFrame) -> pd.DataFrame:
    """Probabilité de chaque heure (0-23) pour les opérations légitimes de chaque type PaySim,
    plus une ligne ``TOUS`` (profil global)."""
    leg = paysim[paysim["isFraud"] == 0]
    profil = leg.groupby(["type", "heure"], observed=True).size().unstack(fill_value=0)
    profil = profil.reindex(columns=range(24), fill_value=0)
    profil.index = profil.index.astype(str)
    profil.loc["TOUS"] = profil.sum()          # profil global, tous types confondus
    return profil.div(profil.sum(axis=1), axis=0)


def attribuer_heures(ops: pd.DataFrame, profil: pd.DataFrame, part_habitude: float = 0.6,
                     ecart_habitude_h: float = 1.5, graine: int = config.GRAINE) -> pd.Series:
    """Attribue un horodatage à chaque opération.

    - opérations automatiques : 6 h (traitement de nuit), quelques minutes d'écart ;
    - opérations du client : chaque compte a un **créneau habituel** tiré du profil légitime
      global. Avec la probabilité ``part_habitude``, l'heure est proche de ce créneau
      (écart-type ``ecart_habitude_h``) ; sinon elle suit le profil PaySim du type d'opération ;
    - dans une même journée, l'ordre réel des opérations (``rang_jour``) est respecté, pour que
      la chaîne des soldes reste exacte (voir ``_respecter_ordre_du_jour``).

    ``ops`` doit être trié par compte, date et rang dans la journée.
    """
    rng = np.random.default_rng(graine)
    n = len(ops)
    heures = np.empty(n, dtype=np.float64)

    # Créneau habituel de chaque compte (tiré du profil légitime global)
    global_ = profil.loc["TOUS"].to_numpy()
    comptes = ops["compte_id"].unique()
    creneau = pd.Series(rng.choice(24, size=len(comptes), p=global_) + 0.5, index=comptes)

    auto = ops["est_automatique"].to_numpy()
    heures[auto] = HEURE_TRAITEMENT_AUTOMATIQUE + rng.uniform(0, 0.25, auto.sum())

    client = ~auto
    types = ops.loc[client, "type_operation"].astype(str).map(EQUIVALENT_PAYSIM).to_numpy()
    h_client = np.empty(client.sum())
    for t in np.unique(types):
        m = types == t
        h_client[m] = rng.choice(24, size=m.sum(), p=profil.loc[t].to_numpy()) + rng.uniform(0, 1, m.sum())
    habitude = rng.random(client.sum()) < part_habitude
    proche = creneau.reindex(ops.loc[client, "compte_id"]).to_numpy() + rng.normal(0, ecart_habitude_h, client.sum())
    h_client = np.where(habitude, proche, h_client)
    heures[client] = np.clip(h_client, 0, 23.99)

    heures = _respecter_ordre_du_jour(ops, heures, auto)
    secondes = np.round(heures * 3600).astype(np.int64)
    return ops["date"] + pd.to_timedelta(secondes, unit="s")


def _respecter_ordre_du_jour(ops: pd.DataFrame, heures: np.ndarray, auto: np.ndarray) -> np.ndarray:
    """Rend les heures d'une même journée compatibles avec l'ordre réel des opérations.

    Les heures des opérations du client sont triées et données dans l'ordre réel. Une opération
    automatique placée avant toute opération du client garde son heure de traitement (6 h, ou juste
    avant la première opération du client si celle-ci est plus matinale) ; placée après une opération
    du client, elle est passée une minute après celle-ci. Les heures du client ne sont ainsi jamais
    déplacées vers 6 h.
    """
    heures = heures.copy()
    jour = ops["date"].to_numpy().astype("datetime64[D]").astype(np.int64)
    cle = ops["compte_id"].to_numpy().astype(np.int64) * 100_000 + jour
    debuts = np.r_[0, np.flatnonzero(np.diff(cle)) + 1]
    fins = np.r_[debuts[1:], len(cle)]
    une_minute = 1 / 60
    for a, b in zip(debuts, fins):
        if b - a < 2:
            continue
        est_auto = auto[a:b]
        h_client = np.sort(heures[a:b][~est_auto])
        premiere_client = h_client[0] if len(h_client) else 24.0
        k, precedente = 0, None
        for i in range(a, b):                 # lignes déjà dans l'ordre réel de la journée
            if not auto[i]:
                heures[i] = h_client[k]
                k += 1
            elif precedente is None:
                heures[i] = min(heures[i], premiere_client - une_minute)
            else:
                heures[i] = precedente + une_minute
            heures[i] = min(max(heures[i], 0.0), 23.999)
            if precedente is not None and heures[i] < precedente:
                heures[i] = precedente
            precedente = heures[i]
    return heures


# --- Tables ----------------------------------------------------------------------------

def construire_agences(districts: pd.DataFrame, taux: float = config.TAUX_CZK_DH) -> pd.DataFrame:
    return pd.DataFrame({
        "agence_id": districts["district_id"].map(lambda d: f"AG{d:02d}"),
        "district_id": districts["district_id"],
        "nom": "Agence " + districts["nom"].astype(str),
        "region": districts["region"],
        "habitants": districts["habitants"],
        "salaire_moyen_dh": (districts["salaire_moyen"] * taux).round(0),
        "chomage_pct": districts["chomage_96"],
    })


def construire_clients(clients: pd.DataFrame, disp: pd.DataFrame,
                       annees: int = config.DECALAGE_ANNEES) -> pd.DataFrame:
    """Clients avec leur rôle ; le nom affiché est un identifiant anonyme (Berka n'a pas de noms)."""
    roles = disp[["client_id", "compte_id", "role"]]
    out = clients.merge(roles, on="client_id", how="left")
    return pd.DataFrame({
        "client_id": out["client_id"],
        "nom_affiche": out["client_id"].map(lambda c: f"Client {c:05d}"),
        "compte_id": out["compte_id"],
        "role": out["role"],
        "agence_id": out["district_id"].map(lambda d: f"AG{d:02d}"),
        "date_naissance": decaler(out["date_naissance"], annees),
        "sexe": out["sexe"],
    })


def construire_comptes(comptes: pd.DataFrame, disp: pd.DataFrame, cartes: pd.DataFrame,
                       credits: pd.DataFrame, annees: int = config.DECALAGE_ANNEES) -> pd.DataFrame:
    titulaires = disp[disp["role"] == "TITULAIRE"][["compte_id", "client_id", "disp_id"]]
    out = comptes.merge(titulaires, on="compte_id", how="left")
    carte = cartes.merge(disp[["disp_id", "compte_id"]], on="disp_id")
    carte = carte.sort_values("date_emission").groupby("compte_id").last()[["type_carte", "date_emission"]]
    out = out.merge(carte, on="compte_id", how="left")
    out = out.merge(credits[["compte_id", "mensualite", "statut"]].rename(
        columns={"statut": "statut_credit"}), on="compte_id", how="left")
    return pd.DataFrame({
        "compte_id": out["compte_id"],
        "numero": out["compte_id"].map(lambda c: f"MA{c:08d}"),
        "agence_id": out["district_id"].map(lambda d: f"AG{d:02d}"),
        "titulaire_id": out["client_id"],
        "date_ouverture": decaler(out["date_ouverture"], annees),
        "frequence_releve": out["frequence_releve"],
        "type_carte": out["type_carte"].astype("string"),
        "date_carte": decaler(out["date_emission"], annees),
        "a_credit": out["mensualite"].notna(),
        "statut_credit": out["statut_credit"].astype("string"),
    })


def construire_operations(ops: pd.DataFrame, profil: pd.DataFrame,
                          taux: float = config.TAUX_CZK_DH,
                          annees: int = config.DECALAGE_ANNEES) -> pd.DataFrame:
    """Schéma commun des opérations. Les opérations Berka sont toutes légitimes (``est_fraude`` = 0)."""
    ops = ops.sort_values(["compte_id", "date", "rang_jour"], ignore_index=True)
    ops = typer_operations(ops)
    ops = convertir_montants(ops, taux)
    horodatage = attribuer_heures(ops, profil)
    horodatage = decaler(horodatage, annees)
    partenaire = np.where(
        ops["compte_partenaire"].notna(),
        "EXT-" + ops["banque_partenaire"].fillna("XX").astype(str) + "-" + ops["compte_partenaire"].astype("string").fillna(""),
        None,
    )
    out = pd.DataFrame({
        "operation_id": ops["operation_id"].map(lambda i: f"B{i:07d}"),
        "compte_id": ops["compte_id"],
        "horodatage": horodatage,
        "type_operation": ops["type_operation"],
        "canal": ops["canal"],
        "sens": ops["sens"],
        "montant": ops["montant"],
        "montant_signe": ops["montant_signe"],
        "solde_avant": ops["solde_avant"],
        "solde_apres": ops["solde_apres"],
        "motif": ops["motif"],
        "compte_partenaire": pd.array(partenaire, dtype="string"),
        "est_automatique": ops["est_automatique"],
        "est_recurrent": ops["est_recurrent"],
        "est_fraude": np.int8(0),
        "scenario": "NORMAL",
        "source": "BERKA",
    })
    return out.sort_values(["compte_id", "horodatage"], kind="stable", ignore_index=True)
