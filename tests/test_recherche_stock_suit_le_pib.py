"""Recherche publique : le stock de base suit le PIB en valeur (arbitrage du mainteneur du 23/11/2026).

Le stock net de R&D des administrations publiques est une part stable du PIB : 4,42 à 4,55 % chaque année de 2010 à
2025 hors 2020-2021 (Eurostat, nama_10_nfa_bs, S13, N1171N, prix courants, et nama_10_gdp). Le canal ne le fige donc plus
à sa valeur de 2025 : K_t = (K_2025 / PIB_2025) × PIB_t, PIB_t le PIB en valeur de l'année t de la simulation en cours,
et la contribution de l'année t (consommée en t + 1) vaut ε × [ln(1 + A_t / K_t) − ln(1 + A_{t−1} / K_{t−1})], A le stock
ajouté par le programme (inventaire permanent, inchangé). Avec un stock de base figé, un euro de stock rapportait de plus
en plus à mesure que le PIB grandissait (ε × PIB / K : 1,37 en 2026, 1,73 en 2035 au budget voté) ; il rapporte
désormais ε × PIB_2025 / K_2025 ≈ 1,34 chaque année.

Contrat verrouillé ici : la contribution de chaque année est la forme ci-dessus, le PIB de l'année étant lu sur le bloc
« demande » du chemin principal de la simulation (autre voie que celle du code) ; sans programme, contribution nulle au
bit, sans lecture du PIB ; avec un programme, un PIB non enregistré pour l'année est une erreur, jamais un stock figé.
"""
import math

import pytest

from budget_simulator import constants as C
from budget_simulator.simulator import BudgetSimulatorV45

CLE = 'recherche_publique'


class _Releve(BudgetSimulatorV45):
    """Relève le PIB en valeur du chemin principal de chaque année, et après chaque clôture d'année le stock ajouté et
    la contribution du canal recherche."""

    def _niveaux_hors_effet_propre(self, *args):
        self.__dict__['_hors'] = True
        try:
            return super()._niveaux_hors_effet_propre(*args)
        finally:
            self.__dict__['_hors'] = False

    def _demande_de_l_annee(self, year, *args, **kwargs):
        demande = super()._demande_de_l_annee(year, *args, **kwargs)
        if not self.__dict__.get('_hors'):
            self.__dict__.setdefault('_pib_releve', {})[year] = demande.gdp_nominal
        return demande

    def update_potential_growth(self, growth, year):
        super().update_potential_growth(growth, year)
        self.__dict__.setdefault('_canal', []).append(
            (self.annee_base + year, self._supply_stock.get(CLE, 0.0), self._supply_bonus_by_key.get(CLE)))


@pytest.mark.parametrize('budget', [0.0, 4.0, 20.0, 37.0])
@pytest.mark.parametrize('annee_debut', [2028, None], ids=['cadre_2028', 'historique'])
def test_contribution_annuelle_avec_un_stock_de_base_qui_suit_le_pib(budget, annee_debut):
    kw = {} if annee_debut is None else {'annee_debut': annee_debut}
    sim = _Releve(periods=10, mesures={CLE: {'budget': budget}}, **kw)
    sim.simulate()
    cfg = BudgetSimulatorV45.SUPPLY_EFFECTS[CLE]
    part = cfg['stock'] / sim.base_params['pib_base']
    pib = {sim.annee_base: sim.base_params['pib_base'], **sim.__dict__['_pib_releve']}
    canal = sim.__dict__['_canal']
    assert [a for a, _, _ in canal] == list(range(2026, 2036))
    avant = 0.0
    for annee, stock, contribution in canal:
        attendu = cfg['elasticite'] * (math.log1p(stock / (part * pib[annee]))
                                       - math.log1p(avant / (part * pib[annee - 1])))
        assert contribution == pytest.approx(attendu, rel=1e-12, abs=1e-15), (annee, contribution, attendu)
        avant = stock
    if budget != 10.0:
        assert any(s != 0.0 for _, s, _ in canal)
    # Non-vacuité : le PIB en valeur de 2035 dépasse celui de 2025 de plus de 15 %, le stock de base aussi.
    assert pib[2035] > 1.15 * pib[2025]


def test_le_rendement_d_un_euro_de_stock_ne_croit_plus_avec_le_pib():
    """Pente à l'origine de la contribution, en € de PIB par an et par euro de stock : ε × PIB_t / K_t = ε × PIB_2025 /
    K_2025 chaque année (≈ 1,34), et non ε × PIB_t / K_2025."""
    sim = BudgetSimulatorV45(periods=10, mesures={})
    cfg = BudgetSimulatorV45.SUPPLY_EFFECTS[CLE]
    sim._pib_nominal_par_annee = {2026: 3100.0, 2030: 3500.0}
    for annee, pib in sim._pib_nominal_par_annee.items():
        assert cfg['elasticite'] * pib / sim._stock_de_base_du_canal(cfg, annee) == pytest.approx(
            cfg['elasticite'] * C.PIB_BASE_2025_MD_EUR / C.CAPITAL_RD_PUBLIC_MD_EUR, rel=1e-14)
    assert sim._stock_de_base_du_canal(cfg, sim.annee_base) == C.CAPITAL_RD_PUBLIC_MD_EUR


def test_sans_programme_contribution_nulle_sans_lire_le_pib():
    """Stock ajouté nul : contribution 0,0 au bit, même hors simulation (aucun PIB enregistré)."""
    sim = BudgetSimulatorV45(periods=10, mesures={})
    assert sim._pib_nominal_par_annee == {}
    for y in range(1, 6):
        sim.mesures = {CLE: {'budget': 10.0}}
        sim.update_potential_growth(0.01, y)
        assert sim._supply_bonus_by_key[CLE] == 0.0


def test_avec_un_programme_un_pib_absent_est_une_erreur():
    """Hors simulation, aucun PIB de l'année : une erreur nommée, jamais un stock de base figé en silence. Le stock de
    base lève ``RuntimeError`` ; la garde défensive d'``update_potential_growth`` la journalise au niveau ERROR et
    éteint le bonus d'offre de l'année (comportement de cette garde, inchangé)."""
    sim = BudgetSimulatorV45(periods=10, mesures={CLE: {'budget': 20.0}})
    with pytest.raises(RuntimeError, match='PIB nominal'):
        sim._stock_de_base_du_canal(BudgetSimulatorV45.SUPPLY_EFFECTS[CLE], 2026)


def test_la_garde_de_l_offre_journalise_l_erreur(caplog):
    sim = BudgetSimulatorV45(periods=10, mesures={CLE: {'budget': 20.0}})
    with caplog.at_level('ERROR', logger='budget_simulator.engine.growth'):
        sim.update_potential_growth(0.01, 1)
    assert sim._potential_growth_bonus == 0.0
    assert any(r.levelname == 'ERROR' and 'PIB nominal' in r.getMessage() for r in caplog.records), caplog.records
