"""Lignes de la dépense primaire de 2025 : une source unique, ``budget_simulator/depense/lignes.py``.

La somme des lignes est la dépense primaire de 2025 (INSEE : dépense des
administrations publiques moins la charge d'intérêts) ; la ligne « autres » en
est le reste, calculé, jamais tapé ; le simulateur lit ces lignes sans les
recopier.
"""
import ast
import inspect

from budget_simulator.constants import CHARGES_INTERET_MD_EUR, DEPENSES_BASE_MD_EUR
from budget_simulator.depense import lignes
from budget_simulator.simulator import BudgetSimulatorV45


def test_la_somme_des_lignes_est_la_depense_primaire_2025():
    assert lignes.PRIMAIRE_2025 == DEPENSES_BASE_MD_EUR - CHARGES_INTERET_MD_EUR
    assert abs(sum(lignes.BASES_LIGNES_2025.values()) - lignes.PRIMAIRE_2025) <= 1e-9


def test_autres_est_le_reste_calcule():
    reste = lignes.PRIMAIRE_2025 - sum(lignes.LIGNES_IDENTIFIEES_2025.values())
    assert abs(lignes.AUTRES_2025 - reste) <= 1e-9
    assert 'autres' not in lignes.LIGNES_IDENTIFIEES_2025
    assert lignes.BASES_LIGNES_2025['autres'] == lignes.AUTRES_2025
    assert list(lignes.BASES_LIGNES_2025)[-1] == 'autres'


def test_autres_n_est_jamais_tape():
    """Aucun nombre tapé pour « autres » dans le module : ni l'affectation de
    AUTRES_2025, ni une clé 'autres' à valeur littérale."""
    arbre = ast.parse(inspect.getsource(lignes))
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Assign) and any(getattr(c, 'id', None) == 'AUTRES_2025' for c in noeud.targets):
            assert not isinstance(noeud.value, ast.Constant), "AUTRES_2025 tapé"
        if isinstance(noeud, ast.Dict):
            for cle, valeur in zip(noeud.keys, noeud.values):
                if isinstance(cle, ast.Constant) and cle.value == 'autres':
                    assert not isinstance(valeur, (ast.Constant, ast.UnaryOp)), "'autres' tapé"


def test_le_simulateur_lit_les_lignes_sans_les_recopier():
    sim = BudgetSimulatorV45(periods=1)
    attendu = list(lignes.BASES_LIGNES_2025.items())
    assert list(sim.spending_categories_base.items()) == attendu      # mêmes valeurs, même ordre
    assert list(sim._spending_categories_base_initial.items()) == attendu
    sim.spending_categories_base['sante'] = 0.0                       # une copie par instance
    sim._reset_state()
    assert list(sim.spending_categories_base.items()) == attendu
    assert lignes.BASES_LIGNES_2025['sante'] != 0.0
    source = inspect.getsource(BudgetSimulatorV45.__init__)
    for motif in ("'sante': 250", "'autres': 84.3", "'minima_sociaux': 90"):
        assert motif not in source, f"ligne recopiée dans simulator.py : {motif}"
