"""Les tests des RYTHMES organiques ne dépendent pas de la table des trajectoires votées.

Leurs helpers font un seul pas de ``calculate_expenditures`` après reset, à une
année quelconque. Avec une table non vide (défense, contribution à l'Union
européenne), une année postérieure à la dernière année votée, atteinte sans
passer par elle, lève : c'est l'échec voulu du moteur (``RuntimeError``,
``depense/trajectoires.py``), jamais une composante nulle en silence. Ces
helpers testent les rythmes, pas la loi : ils vident donc explicitement
``_trajectoires_votees``.

Garde (23/11/2026, après réfutation du lot de la dépense de base) : sous une
table non vide chargée d'un fichier temporaire (le fichier livré n'est pas
touché), chaque helper rend exactement ce qu'il rend sous une table vide.
"""
import json

import pytest

import budget_simulator.simulator as simmod
from budget_simulator.depense import trajectoires as T
from budget_simulator.simulator import BudgetSimulatorV45

import test_continuite_regimes_v067 as continuite
import test_depense_rythmes as rythmes_t
import test_depense_sans_conjoncture as conjoncture
import test_depense_sans_supplements_dates as supplements
import test_depense_transition_sans_regle as transition
import test_measures
import test_simulator
from test_depense_trajectoires import CONTRIBUTION_UE, DEFENSE


@pytest.fixture
def table_non_vide(tmp_path, monkeypatch):
    chemin = tmp_path / 'trajectoires.json'
    chemin.write_text(json.dumps({'description': 'essai', 'remplacement': 'essai',
                                  'trajectoires': [DEFENSE, CONTRIBUTION_UE]}, ensure_ascii=False),
                      encoding='utf-8')
    table = T.lire_trajectoires(chemin)
    assert table
    monkeypatch.setattr(simmod, 'trajectoires_en_vigueur', lambda: table)
    return table


def test_la_table_d_essai_fait_lever_un_pas_isole(table_non_vide):
    """La table d'essai atteint bien le chemin qui lève : un pas isolé en 2033
    (après 2027 et 2030, dernières années votées), sans vider la table."""
    sim = BudgetSimulatorV45(periods=1)
    sim._reset_state()
    with pytest.raises(RuntimeError, match='sans passage'):
        sim.calculate_expenditures(3000.0, 0.015, 0.015, 0.075, 8, 0.0)


HELPERS = {
    'conjoncture-2028': lambda: conjoncture._un_pas(-0.03, 3),
    'conjoncture-2033': lambda: conjoncture._un_pas(0.0, 8),
    'supplements-2033': lambda: dict(supplements._un_pas(8)._spending_factors),
    'rythmes-2031': lambda: rythmes_t._facteur_apres_un_pas(BudgetSimulatorV45(periods=1), 'retraites', 6),
    'continuite-seuil': lambda: continuite._depenses(-0.02),
    'transition-2033': lambda: dict(transition._un_pas(8)._spending_factors),
}


@pytest.mark.parametrize('nom', list(HELPERS))
def test_un_helper_des_rythmes_ne_lit_pas_la_loi(nom, table_non_vide, monkeypatch):
    avec_loi = HELPERS[nom]()
    monkeypatch.setattr(simmod, 'trajectoires_en_vigueur', lambda: ())
    assert avec_loi == HELPERS[nom]()


@pytest.mark.parametrize('test', [test_simulator.test_calculate_expenditures,
                                  test_measures.test_calculate_expenditures_vieillissement],
                         ids=['test_simulator', 'test_measures'])
def test_un_pas_isole_des_tests_unitaires_ne_lit_pas_la_loi(test, table_non_vide, request):
    test(request.getfixturevalue('simulator'))
