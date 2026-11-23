"""Plafond de la remise de taux accordée à la consolidation : 40 pb (arbitrage du mainteneur du 23/11/2026, au soir).

Source : mission Jaravel/Ragot/Tavernier/Valla (07/2026), encadré 4 : « La mission pose l'hypothèse favorable que
l'engagement dans une stratégie de consolidation pourrait conduire à une baisse des taux de l'ordre de 0,4 %, à 3,3 % »
(dépôt parent, docs/plans/suite-backlog-2026-11/sources-rythmes-base/pdf/mission.txt, l. 1160-1164). Le plafond de la
REMISE suit ce nombre (45 pb jusqu'ici) ; la pénalité (60 pb), la pente (20 pb par point de PIB d'effort) et
l'amplification par la dette au-delà de 90 % ne bougent pas (choix du moteur déjà arbitrés, à déclarer dans la
Documentation).
"""
import pytest

from budget_simulator import constants as C
from budget_simulator.simulator import BudgetSimulatorV45


def test_le_plafond_de_la_remise_est_celui_de_la_mission():
    assert C.PRIME_TAUX_CAP_BONUS == 0.0040
    assert (C.PRIME_TAUX_CAP_MALUS, C.PRIME_TAUX_PAR_PT_EFFORT, C.PRIME_TAUX_PENTE_DETTE,
            C.PRIME_TAUX_SEUIL_DETTE) == (0.0060, 0.0020, 1.00, 0.90)


@pytest.mark.parametrize('dette', [1.20, 1.40, 1.60])
def test_une_forte_consolidation_obtient_au_plus_40_pb(dette):
    """Effort de 2 à 10 points de PIB : la remise vaut exactement 40 pb ; 1 point de PIB à 120 % de dette reste sous
    le plafond (20 × 1 × 1,3 = 26 pb)."""
    sim = BudgetSimulatorV45(periods=1)
    base = sim.calculate_interest_rate(dette, 3, 0.0)
    for effort in (0.02, 0.05, 0.10):
        assert sim.calculate_interest_rate(dette, 3, effort) - base == pytest.approx(-0.0040, abs=1e-12)
    if dette == 1.20:
        assert sim.calculate_interest_rate(dette, 3, 0.01) - base == pytest.approx(-0.0026, abs=1e-12)
