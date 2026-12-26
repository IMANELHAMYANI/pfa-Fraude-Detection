"""Noms fictifs des titulaires.

Berka est anonymisé : un client n'y est qu'un numéro. Pour que l'analyste lise « Fatima Zahra Bennani »
plutôt que « Client 00042 », on attribue à chaque client un prénom (selon son sexe dans Berka) et un nom
de famille, tirés au hasard avec une graine fixe : le même client garde toujours le même nom.
Ces noms sont inventés ; ils ne désignent aucune personne réelle.
"""
import numpy as np
import pandas as pd

from fraudsense.config import GRAINE

PRENOMS_F = [
    "Fatima Zahra", "Khadija", "Salma", "Rania", "Meryem", "Aya", "Nadia", "Hajar", "Sanae", "Zineb",
    "Houda", "Leila", "Samira", "Asmae", "Kawtar", "Ghita", "Hanane", "Loubna", "Nour", "Rim",
    "Siham", "Wafae", "Yasmine", "Btissam", "Chaimae", "Dounia", "Ikram", "Jihane", "Malak", "Oumaima",
    "Rajae", "Souad", "Najat", "Latifa", "Amal", "Hind", "Sara", "Ilham", "Fadwa", "Naima",
]
PRENOMS_M = [
    "Mohamed", "Youssef", "Ahmed", "Omar", "Hamza", "Mehdi", "Karim", "Anas", "Ayoub", "Hicham",
    "Rachid", "Said", "Abdelilah", "Adil", "Amine", "Badr", "Driss", "Ismail", "Khalid", "Mustapha",
    "Nabil", "Othmane", "Reda", "Soufiane", "Tarik", "Walid", "Yassine", "Zakaria", "Abdellah", "Brahim",
    "Hassan", "Jamal", "Mourad", "Noureddine", "Rida", "Saad", "Ilyas", "Aziz", "Fouad", "Hakim",
]
NOMS = [
    "Alaoui", "Bennani", "El Idrissi", "Tazi", "Berrada", "Chraibi", "Amrani", "Benjelloun", "Fassi", "Kettani",
    "Lahlou", "Sqalli", "Benkirane", "Ouazzani", "Cherkaoui", "El Fassi", "Bouzidi", "Hajji", "Naciri", "Mernissi",
    "Benali", "Ziani", "El Amrani", "Kabbaj", "Lamrani", "Rachidi", "Sabri", "Tahiri", "Zerouali", "Belhaj",
    "Bensouda", "Daoudi", "El Khatib", "Filali", "Guessous", "Haddad", "Jaidi", "Lazrak", "Mansouri", "Nejjar",
    "Ouahbi", "Raji", "Saadi", "Talbi", "Yacoubi", "Zaki", "Aouad", "Bakkali", "Chafik", "Doukkali",
    "Essafi", "Ghazi", "Hamdaoui", "Karimi", "Lyoubi", "Moussaoui", "Rifai", "Slaoui", "Touimi", "Wahbi",
]


def noms_fictifs(clients: pd.DataFrame) -> pd.Series:
    """Nom affiché « Prénom Nom » pour chaque client (colonnes ``client_id`` et ``sexe`` : F ou M)."""
    ordre = clients["client_id"].astype(int).to_numpy()
    rng = np.random.default_rng(GRAINE)
    # Tirage dans l'ordre des identifiants : le résultat ne dépend pas de l'ordre des lignes reçues
    tri = np.argsort(ordre, kind="stable")
    n = len(ordre)
    i_f, i_m, i_nom = rng.integers(0, len(PRENOMS_F), n), rng.integers(0, len(PRENOMS_M), n), rng.integers(0, len(NOMS), n)
    noms = np.empty(n, dtype=object)
    femme = clients["sexe"].to_numpy()[tri] == "F"
    prenoms = np.where(femme, np.array(PRENOMS_F, dtype=object)[i_f], np.array(PRENOMS_M, dtype=object)[i_m])
    noms[tri] = [f"{p} {NOMS[k]}" for p, k in zip(prenoms, i_nom)]
    return pd.Series(noms, index=clients.index, name="nom_affiche")
