"""
Pente du taux des émissions nouvelles selon la dette : 3 points de base par point de dette au-delà de 90 %, sans
autre palier (décision du mainteneur du 24/11/2026).

Règle : le taux d'une émission nouvelle monte de 2 pb par point de dette/PIB sous 90 %, de 3 pb au-delà, à tout niveau
de dette. 3 pb est la forme linéaire de Pamies, Carnot et Patarau 2021 (Commission européenne, DP 141, tableau 1 :
2,91 pb), convergente avec Laubach 2009, Baldacci et Kumar 2010, Gruber et Kamin 2010. Le moteur portait la pente à
5,5 pb entre 120 et 150 % et à 8 pb au-delà (commentaire du code : « point interpolé », « extrapolation hors
échantillon ») ; aucune projection officielle (Gouvernement, Commission européenne, Haut-Commissariat au Plan) ne fait
monter les taux avec la dette, et la charge de 2035 qui en sortait dépassait toutes ces projections. Limite déclarée :
les formes non linéaires de la même étude donnent davantage au-delà de 90 % (quadratique : 4,4 pb à 120 %, 6,2 à
150 % ; par palier à 90 % : 5,7). Comparaison : dépôt parent, docs/plans/veille-2026-11-24/projections-officielles.md ;
règle et limite : METHODOLOGIE § Taux d'Intérêt.

Ce que ces tests vérifient, sans effort budgétaire (la prime d'effort a ses propres tests, test_taux_v060.py et
test_remise_de_taux_mission.py) :
1. la pente locale vaut 3 pb par point à 100, 115, 130, 150 et 170 % de dette, et 2 pb sous 90 % ;
2. le taux vaut exactement point d'ancrage AFT + 3 pb × (dette − dette d'ancrage) à 130, 150 et 170 % ;
3. aucun palier : même pente de part et d'autre de 120 et de 150 %, et pas de saut ;
4. monotonie stricte tant que le plafond de stress n'est pas atteint ;
5. le plafond de stress (TAUX_PLAFOND_ABSOLU, inchangé) borne toujours le taux, et n'est atteint, sans effort,
   qu'au ratio de dette où la droite le croise (calculé depuis les constantes, au-delà de 250 %).
Le point d'ancrage (ANCRE_TAUX_ZONE_EURO + SPREAD_ANCRAGE à SPREAD_ANCRAGE_DETTE) a sa propre garde :
test_taux_reference_aft.py. Remettre 5,5 ou 8 pb au-delà de 120 ou de 150 % rougit les propriétés 1 à 3.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from budget_simulator import constants as C
from budget_simulator.simulator import BudgetSimulatorV45

PENTE_DECIDEE = 0.0003      # 3 pb par point de dette/PIB au-delà de 90 % (décision du 24/11/2026)
PENTE_SOUS_90 = 0.0002      # 2 pb par point sous 90 % (inchangée)


@pytest.fixture(scope='module')
def sim():
    return BudgetSimulatorV45(periods=1)


def _taux(sim, dette, effort=0.0):
    return sim.calculate_interest_rate(dette, 3, effort)


def _pente_par_point(sim, gauche, droite):
    """Pente du taux entre deux ratios de dette, en fraction de taux par point de dette/PIB."""
    return (_taux(sim, droite) - _taux(sim, gauche)) / ((droite - gauche) * 100.0)


def _point_ancrage():
    return C.ANCRE_TAUX_ZONE_EURO + C.SPREAD_ANCRAGE


@pytest.mark.parametrize('dette', [1.00, 1.15, 1.30, 1.50, 1.70])
def test_pente_de_3_pb_par_point_au_dela_de_90(sim, dette):
    """Pente locale (± 0,5 point de dette) = 3 pb par point, à tout niveau au-delà de 90 %."""
    assert _pente_par_point(sim, dette - 0.005, dette + 0.005) == pytest.approx(PENTE_DECIDEE, abs=1e-12)


def test_pente_de_2_pb_par_point_sous_90(sim):
    """Sous 90 %, la pente reste 2 pb par point (inchangée par la décision)."""
    assert _pente_par_point(sim, 0.70, 0.80) == pytest.approx(PENTE_SOUS_90, abs=1e-12)


@pytest.mark.parametrize('dette', [1.30, 1.50, 1.70])
def test_taux_sur_la_droite_issue_du_point_d_ancrage(sim, dette):
    """Taux = point d'ancrage AFT + 3 pb × (dette − dette d'ancrage), en points de dette/PIB."""
    attendu = _point_ancrage() + PENTE_DECIDEE * (dette - C.SPREAD_ANCRAGE_DETTE) * 100.0
    assert _taux(sim, dette) == pytest.approx(attendu, abs=1e-12)


@pytest.mark.parametrize('frontiere', [1.20, 1.50])
def test_aucun_palier_a_120_ni_a_150(sim, frontiere):
    """Même pente sur le point qui précède et sur le point qui suit l'ancienne frontière, et pas de saut."""
    avant = _pente_par_point(sim, frontiere - 0.01, frontiere)
    apres = _pente_par_point(sim, frontiere, frontiere + 0.01)
    assert avant == pytest.approx(PENTE_DECIDEE, abs=1e-12)
    assert apres == pytest.approx(PENTE_DECIDEE, abs=1e-12)
    saut = _taux(sim, frontiere + 1e-6) - _taux(sim, frontiere - 1e-6)
    assert saut == pytest.approx(PENTE_DECIDEE * 2e-4, abs=1e-12)


def test_monotonie_stricte_sous_le_plafond(sim):
    """De 50 à 300 % de dette, par pas de 0,1 point : le taux monte strictement tant qu'il est sous le plafond."""
    precedent = None
    for millieme in range(500, 3001):
        taux = _taux(sim, millieme / 1000.0)
        if precedent is not None and precedent < C.TAUX_PLAFOND_ABSOLU:
            assert taux > precedent, f"non strictement croissant à {millieme / 10:.1f} %"
        precedent = taux


def test_plafond_respecte_et_atteint_seulement_ou_la_droite_le_croise(sim):
    """Le plafond borne le taux à toute dette et pour tout effort ; sans effort, il n'est atteint qu'au ratio de dette
    où la droite issue du point d'ancrage le croise, au-delà de 250 % (aucun des programmes publiés n'en approche)."""
    for millieme in range(500, 4001, 10):
        for effort in (-0.05, 0.0, 0.05):
            assert _taux(sim, millieme / 1000.0, effort) <= C.TAUX_PLAFOND_ABSOLU
    croisement = C.SPREAD_ANCRAGE_DETTE + (C.TAUX_PLAFOND_ABSOLU - _point_ancrage()) / PENTE_DECIDEE / 100.0
    assert croisement > 2.50
    assert _taux(sim, croisement - 0.001) < C.TAUX_PLAFOND_ABSOLU
    assert _taux(sim, croisement + 0.001) == C.TAUX_PLAFOND_ABSOLU
