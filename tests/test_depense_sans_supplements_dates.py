"""Dépense de base : aucune ligne n'a de supplément selon l'année.

Arbitrage du mainteneur du 19/11/2026 : les trois suppléments datés, sans source,
de ``engine/expenditures.py`` (retraites +0,2 point dès l'année 5, santé
+0,1 point par an de l'année 3 à l'année 7, dépendance +0,3 point dès
l'année 5) sont retirés. Le rythme hors prix d'une ligne est celui qu'elle
déclare pour l'année, et rien d'autre ne s'y ajoute selon l'année.

Mesure : un pas de ``calculate_expenditures`` depuis l'état de départ
(facteurs à 1), écart de production nul (aucun régime de conjoncture), chômage
à sa base. Le facteur de volume de chaque ligne vaut alors exactement
1 + rythme de l'année, quelle que soit l'année simulée.

Hors du test : ``chomage`` (son facteur suit le taux de chômage, il n'a pas de
rythme) et ``transition_eco`` (règle × 1,5 / × 0,5 selon l'année, retirée par
un commit à part, tests/test_depense_transition_sans_regle.py).
"""
import pytest

from budget_simulator.depense import rythmes
from budget_simulator.simulator import BudgetSimulatorV45

HORS = {'chomage', 'transition_eco'}


def rythme_de_l_annee(sim, ligne, year):
    """Rythme hors prix que la ligne déclare pour l'année simulée ``year``
    (ruptures datées, ``depense/rythmes.py``, lues à l'année civile)."""
    return rythmes.rythme_de_l_annee(sim.rythmes_depense[ligne], sim.annee_base + year)


def _un_pas(year):
    sim = BudgetSimulatorV45(periods=1)
    # Pas ISOLÉ depuis l'état de départ : sans trajectoire votée (re-déclaré le 23/11/2026, lot L7 : la table
    # livrée porte la loi militaire, dont une année après 2030 exige le passage par 2030 ; le facteur organique
    # mesuré ici n'en dépend pas).
    sim._trajectoires_votees = ()
    sim._reset_state()
    sim.calculate_expenditures(3000.0, 0.015, 0.015, sim.base_params['chomage_base'], year, 0.0)
    return sim


@pytest.mark.parametrize('year', range(1, 11))
def test_aucune_ligne_n_a_de_supplement_selon_l_annee(year):
    sim = _un_pas(year)
    ecarts = {
        ligne: (sim._spending_factors[ligne], 1.0 + rythme_de_l_annee(sim, ligne, year))
        for ligne in sim.spending_categories_base
        if ligne not in HORS
        and sim._spending_factors[ligne] != 1.0 + rythme_de_l_annee(sim, ligne, year)
    }
    assert not ecarts, f"année {2025 + year} : supplément selon l'année (facteur, attendu) : {ecarts}"
