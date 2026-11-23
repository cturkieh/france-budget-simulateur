"""Ligne « transition_eco » : plus de règle × 1,5 / × 0,5 selon l'année.

Arbitrage du mainteneur du 22/11/2026 : la règle sans source qui multipliait le
rythme de la ligne par 1,5 jusqu'à l'année 5 puis par 0,5 est retirée de
``engine/expenditures.py``. Le rythme de la ligne est celui qu'elle déclare
pour l'année (``depense/rythmes.py``), le même chaque année tant qu'il n'a pas
de rupture datée. (Le rythme lui-même relève d'un autre commit.)
"""
import pytest

from budget_simulator.depense.rythmes import rythme_de_l_annee
from budget_simulator.simulator import BudgetSimulatorV45


def _un_pas(year):
    sim = BudgetSimulatorV45(periods=1)
    # Rythmes organiques seuls : table des trajectoires votées vidée (un pas isolé après
    # la dernière année votée lève, depense/trajectoires.py ; tests/test_depense_helpers_sans_loi.py).
    sim._trajectoires_votees = ()
    sim._reset_state()
    sim.calculate_expenditures(3000.0, 0.015, 0.015, sim.base_params['chomage_base'], year, 0.0)
    return sim


@pytest.mark.parametrize('year', range(1, 11))
def test_le_rythme_de_la_transition_est_celui_de_l_annee(year):
    sim = _un_pas(year)
    rythme = rythme_de_l_annee(sim.rythmes_depense['transition_eco'], sim.annee_base + year)
    assert sim._spending_factors['transition_eco'] == 1.0 + rythme
