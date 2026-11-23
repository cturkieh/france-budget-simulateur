"""Recherche publique : stock et usure de la statistique publique (arbitrage du mainteneur du 23/11/2026).

Insee, comptes nationaux annuels (base 2020), « Comptes de patrimoine en 2025 », publié le 30/07/2026 :
- tableau 8.204 (patrimoine des administrations publiques, S13, en fin d'année), ligne N1171N « Recherche et
  développement (net) » : 133,81 Md€ fin 2025 ;
- tableau 8.214 (variation de patrimoine des APU), ligne N1171 : consommation de capital fixe de 2025, 26,17 Md€, sur un
  stock d'ouverture (fin 2024) de 130,50 Md€, soit 20,05 % (19,9 à 20,4 % chaque année de 2019 à 2025).
Le moteur posait jusqu'ici un stock dérivé (flux de 28 Md€ / 15 % ≈ 186,7 Md€), en écrivant qu'aucune statistique du
stock n'était publiée. L'élasticité (0,06, Fieldhouse et Mertens, Dallas Fed WP 2305, note 2) et le calendrier (la
productivité de l'année t + 1 lit le stock de fin d'année t) ne changent pas.
"""
import pytest

from budget_simulator import constants as C
from budget_simulator.simulator import BudgetSimulatorV45


def test_stock_de_fin_2025_de_l_insee():
    assert C.CAPITAL_RD_PUBLIC_MD_EUR == 133.81


def test_usure_de_2025_de_l_insee_sans_arrondi():
    assert C.DEPRECIATION_RD_PUBLIQUE == 26.17 / 130.50
    assert C.DEPRECIATION_RD_PUBLIQUE == pytest.approx(0.2005, abs=1e-4)


def test_plus_de_flux_d_investissement_sans_lecteur():
    """Le flux de R&D des APU ne servait qu'à dériver le stock : sans lecteur, la constante est retirée."""
    assert not hasattr(C, 'INVESTISSEMENT_RD_APU_MD_EUR')


def test_le_canal_lit_le_stock_l_usure_et_l_elasticite_inchangee():
    cfg = BudgetSimulatorV45.SUPPLY_EFFECTS['recherche_publique']
    assert cfg['stock'] == C.CAPITAL_RD_PUBLIC_MD_EUR
    assert cfg['deprec'] == C.DEPRECIATION_RD_PUBLIQUE
    assert cfg['elasticite'] == C.ELASTICITE_PIB_CAPITAL_RD_PUBLIC == 0.06
    assert cfg['delay'] == C.DELAI_EFFET_RD_PUBLIQUE_ANNEES - 1   # délai de 6,5 ans (arbitrage du 23/11/2026, soir)


def test_en_simulation_le_canal_calcule_avec_le_stock_de_l_insee():
    """Simulation complète (mode historique, 20 Md€ de recherche, soit 10 au-dessus du défaut dès 2026) : la première
    contribution, en 2031 (la moitié de la dépense de 2026 entre au stock 5 ans après), vaut ε × ln(1 + 5 / K_2031),
    K_2031 = 133,81 × PIB de référence de 2031 / PIB de 2025. Un calcul qui garderait un autre stock en dur (186,7) en
    s'écartant de la constante rougit ici."""
    import math

    class _Releve(BudgetSimulatorV45):
        def update_potential_growth(self, growth, year):
            super().update_potential_growth(growth, year)
            self.__dict__.setdefault('_contributions', []).append(self._supply_bonus_by_key.get('recherche_publique'))

    sim = _Releve(periods=10, mesures={'recherche_publique': {'budget': 20.0}})
    sim.simulate()
    k_2031 = 133.81 * sim._pib_reference[2031] / sim.base_params['pib_base']
    attendu = 0.06 * math.log1p(5.0 / k_2031)
    assert sim.__dict__['_contributions'][:5] == [0.0] * 5
    assert sim.__dict__['_contributions'][5] == pytest.approx(attendu, rel=1e-12)
