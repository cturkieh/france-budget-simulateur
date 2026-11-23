"""
Garde de la référence du taux des émissions nouvelles (release de paramètres, novembre 2026).

Le moteur cale le taux marginal des émissions nouvelles sur UNE mesure publiée : le « taux moyen
pondéré OAT (moyenne des émissions annuelles) » que l'Agence France Trésor affiche dans ses
chiffres clefs (https://www.aft.gouv.fr/fr). Ce chiffre est la somme de deux constantes,
``ANCRE_TAUX_ZONE_EURO + SPREAD_ANCRAGE`` (constants.py), lue au ratio de dette
``SPREAD_ANCRAGE_DETTE`` (engine/debt.py) : seule leur SOMME est mesurée, leur partage est une
construction du moteur (cf. METHODOLOGIE § Taux).

Règle de mise à jour (décision du mainteneur, 17/11/2026) : à chaque version du moteur, on reprend
le dernier chiffre publié de cette même mesure, et on écrit ici sa valeur, sa date et la date de
relecture. Ce fichier est la seule copie du chiffre dans les tests : le commentaire de constants.py
doit citer la même valeur et la même date (vérifié plus bas), jamais une autre.

Ce que ces tests NE vérifient PAS : que le chiffre ci-dessous soit bien le dernier publié (aucun
accès réseau en CI). La garde de fraîcheur borne seulement l'écart entre la date du chiffre et la
date de la version publiée (CHANGELOG) ; la relecture à la source reste un geste de publication.
"""
import datetime
import os
import pathlib
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from budget_simulator import constants as C
from budget_simulator.simulator import BudgetSimulatorV45

# resolve() et non abspath() : dans le dépôt parent, tests/ est un lien symbolique vers ce dossier ;
# abspath() y lirait le CHANGELOG du parent (piège déjà rencontré, cf. test_calibration_mission_v060.py).
RACINE = str(pathlib.Path(__file__).resolve().parent.parent)

# Relu le 17/11/2026 sur https://www.aft.gouv.fr/fr, encart « Chiffres clefs » :
# « 3,64 % — Taux Moyen Pondéré OAT (moyenne des émissions annuelles 2026) — 31 octobre 2026 ».
REFERENCE_AFT = {
    'valeur': 0.0364,
    'valeur_texte': '3,64 %',
    'date': datetime.date(2026, 10, 31),
    'date_texte': '31/10/2026',
    'relu_le': datetime.date(2026, 11, 17),
    'mesure': 'Taux moyen pondéré OAT (moyenne des émissions annuelles 2026)',
    'source': 'https://www.aft.gouv.fr/fr',
}

# Écart maximal entre la date du chiffre et la date de la version publiée. L'AFT publie un chiffre
# de fin de mois ; à toute date, le dernier publié a moins de deux mois. Au-delà, la version a été
# publiée sans reprendre le chiffre : la règle n'a pas été appliquée.
FRAICHEUR_MAX_JOURS = 62


def test_somme_des_constantes_egale_le_chiffre_aft():
    """Ancre zone euro + écart de la France = le chiffre publié par l'AFT, au dix-millième près."""
    somme = C.ANCRE_TAUX_ZONE_EURO + C.SPREAD_ANCRAGE
    assert somme == pytest.approx(REFERENCE_AFT['valeur'], abs=1e-9), (
        f"ancre {C.ANCRE_TAUX_ZONE_EURO} + écart {C.SPREAD_ANCRAGE} = {somme:.4f}, "
        f"AFT {REFERENCE_AFT['valeur_texte']} au {REFERENCE_AFT['date_texte']}")


def test_le_taux_marginal_retrouve_le_chiffre_aft_au_point_d_ancrage():
    """Le moteur lui-même (pas seulement les constantes) rend le chiffre AFT au ratio d'ancrage,
    sans effort budgétaire, quelle que soit l'année."""
    sim = BudgetSimulatorV45()
    for annee in (1, 5, 9):
        taux = sim.calculate_interest_rate(C.SPREAD_ANCRAGE_DETTE, annee, 0.0)
        assert taux == pytest.approx(REFERENCE_AFT['valeur'], abs=1e-9)


def test_le_commentaire_des_constantes_cite_le_meme_chiffre_et_la_meme_date():
    """Le bloc de constantes (de ANCRE_TAUX_ZONE_EURO à SPREAD_ANCRAGE) cite la valeur et la date de
    la référence, et plus l'ancien calage d'août 2026 : un chiffre mis à jour sans son commentaire,
    ou l'inverse, rougit ici."""
    texte = open(os.path.join(RACINE, 'budget_simulator', 'constants.py'), encoding='utf-8').read()
    debut = texte.index('ANCRE_TAUX_ZONE_EURO =')
    fin = texte.index('SPREAD_ANCRAGE =', debut)
    bloc = texte[debut:fin]
    assert REFERENCE_AFT['valeur_texte'] in bloc, bloc
    assert REFERENCE_AFT['date_texte'] in bloc, bloc
    assert '3,47' not in bloc, "le bloc cite encore le calage d'août 2026 (3,47 %)"


def test_fraicheur_du_chiffre_a_la_date_de_la_version():
    """Règle « à chaque version, le dernier chiffre publié » : la date du chiffre précède la version
    publiée (première entrée datée du CHANGELOG) de moins de FRAICHEUR_MAX_JOURS jours, et la
    relecture à la source est postérieure à la date du chiffre."""
    changelog = open(os.path.join(RACINE, 'CHANGELOG.md'), encoding='utf-8').read()
    m = re.search(r"^## \[v\d+\.\d+\.\d+\] — (\d{4}-\d{2}-\d{2})", changelog, re.M)
    assert m, "aucune entrée datée « ## [vX.Y.Z] — AAAA-MM-JJ » dans le CHANGELOG"
    date_version = datetime.date.fromisoformat(m.group(1))
    ecart = (date_version - REFERENCE_AFT['date']).days
    assert REFERENCE_AFT['relu_le'] >= REFERENCE_AFT['date']
    assert 0 <= ecart <= FRAICHEUR_MAX_JOURS, (
        f"version du {date_version} : chiffre AFT du {REFERENCE_AFT['date']} ({ecart} jours) — "
        f"reprendre le dernier chiffre publié sur {REFERENCE_AFT['source']}")
