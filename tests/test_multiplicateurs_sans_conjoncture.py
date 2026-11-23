"""Multiplicateurs : plus de facteur de conjoncture (arbitrage du mainteneur du 23/11/2026).

Tout multiplicateur (impôts, transferts, dépense, investissement, fraude fiscale) était grossi de 15 % en récession
(écart de production sous −2 % ou écart de chômage au-delà de 2 points) et réduit de 15 % en surchauffe (écart au-delà
de +2 % et écart de chômage sous −1 point), à transition continue. Aucune source ne donne 1,15 ni 0,85, ni un facteur
commun à tous les instruments ; la littérature est partagée sur la dépendance à la conjoncture : Auerbach et
Gorodnichenko (AEJ: Economic Policy 4(2), 2012) trouvent « large differences in the size of spending multipliers in
recessions and expansions », Ramey et Zubairy (Journal of Political Economy 126(2), 2018) « no evidence that multipliers
differ by the amount of slack in the economy », toutes deux sur la dépense publique américaine. Les deux facteurs sont
retirés ensemble ; restent, inchangés, le × 0,95 au-delà de 110 % de dette et la branche de la borne zéro des taux.

Contrat verrouillé ici : à dette et taux donnés, le multiplicateur ne dépend ni de l'écart de production ni de
l'écart de chômage, au bit, pour chaque sens, chaque composition et la fraude fiscale ; plus aucun symbole des deux
facteurs dans le moteur.
"""
import ast
from pathlib import Path

import pytest

from budget_simulator.simulator import FiscalMultipliers

RACINE = Path(__file__).resolve().parent.parent
ECARTS_PRODUCTION = (-0.08, -0.04, -0.03, -0.021, -0.02, -0.01, 0.0, 0.01, 0.02, 0.021, 0.03, 0.06)
ECARTS_CHOMAGE = (-0.04, -0.02, -0.011, -0.01, 0.0, 0.01, 0.02, 0.021, 0.03, 0.05)
COMPOSITIONS = (
    {'depenses': 0.0, 'recettes': 1.0, 'investissement': 0.0},
    {'depenses': 1.0, 'recettes': 0.0, 'investissement': 0.0},
    {'depenses': 1.0, 'recettes': 0.0, 'investissement': 1.0},
    {'depenses': 1.0, 'recettes': 0.0, 'investissement': 0.0, 'transferts': 1.0},
    {'depenses': 0.6, 'recettes': 0.4, 'investissement': 0.2, 'transferts': 0.1},
)


@pytest.mark.parametrize('dette', [0.9, 1.3])
@pytest.mark.parametrize('mesure', [None, 'fraude_fiscale'])
@pytest.mark.parametrize('sens', ['consolidation', 'expansion'])
def test_le_multiplicateur_ne_lit_pas_la_conjoncture(sens, mesure, dette):
    """Écart de production de −8 % à +6 %, écart de chômage de −4 à +5 points (les deux anciens seuils et leurs zones
    de transition traversés), taux à 2 % (branche de la borne zéro inerte) : même multiplicateur qu'à l'équilibre, au
    bit. Avant le retrait : × 1,15 en pleine récession, × 0,85 en pleine surchauffe."""
    fm = FiscalMultipliers()
    for composition in COMPOSITIONS:
        def k(gap, ecart):
            etat = {'output_gap': gap, 'unemployment_gap': ecart, 'debt_ratio': dette, 'interest_rate': 0.02}
            return fm.get_multiplier(sens, composition, etat, 2030, mesure)
        reference = k(0.0, 0.0)
        assert reference != 0.0
        ecarts = {(g, u): k(g, u) / reference - 1 for g in ECARTS_PRODUCTION for u in ECARTS_CHOMAGE
                  if k(g, u) != reference}
        assert not ecarts, (composition, ecarts)


def test_les_ajustements_ne_gardent_que_la_dette_elevee():
    assert FiscalMultipliers().adjustments == {'high_debt': 0.95}


def _identifiants(arbre):
    for n in ast.walk(arbre):
        if isinstance(n, ast.Name):
            yield n.id
        elif isinstance(n, ast.Attribute):
            yield n.attr
        elif isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            yield n.name
        elif isinstance(n, ast.alias):
            yield n.asname or n.name


def test_aucun_symbole_des_deux_facteurs_dans_le_moteur():
    """Ni la méthode du facteur, ni les deux poids de régime qu'elle seule lisait."""
    interdits = {'_facteur_conjoncturel', 'poids_recession', 'poids_expansion'}
    trouves = {}
    for fichier in sorted((RACINE / 'budget_simulator').rglob('*.py')) + [RACINE / 'api.py']:
        noms = set(_identifiants(ast.parse(fichier.read_text(encoding='utf-8'))))
        if noms & interdits:
            trouves[str(fichier.relative_to(RACINE))] = sorted(noms & interdits)
    assert not trouves, trouves
