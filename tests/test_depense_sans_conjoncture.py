"""Dépense de base : aucun facteur de conjoncture.

Arbitrage du mainteneur du 22/11/2026 : le facteur sans source qui comprimait
la croissance en volume de chaque ligne de 10 % en récession (écart de
production sous −2 %) et la relevait de 2 % en surchauffe (au-dessus de +2 %)
est retiré de ``engine/expenditures.py``. La dépense de base de l'année, et le
facteur de volume de chaque ligne, ne dépendent plus de l'écart de production.
"""
import pytest

from budget_simulator.simulator import BudgetSimulatorV45


def _un_pas(output_gap, year=3):
    sim = BudgetSimulatorV45(periods=1)
    # Rythmes organiques seuls : table des trajectoires votées vidée (un pas isolé après
    # la dernière année votée lève, depense/trajectoires.py ; tests/test_depense_helpers_sans_loi.py).
    sim._trajectoires_votees = ()
    sim._reset_state()
    depense = sim.calculate_expenditures(3000.0, 0.015, 0.015, 0.075, year, output_gap)
    return depense, dict(sim._spending_factors)


@pytest.mark.parametrize('output_gap', [-0.05, -0.03, -0.021, -0.02, -0.019, 0.019, 0.02, 0.021, 0.03, 0.05])
@pytest.mark.parametrize('year', [1, 3, 8])
def test_la_depense_de_base_ne_depend_pas_de_l_ecart_de_production(output_gap, year):
    assert _un_pas(output_gap, year) == _un_pas(0.0, year)
