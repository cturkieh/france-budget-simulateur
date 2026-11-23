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

from budget_simulator.constants import OUTPUT_GAP_RAPPEL
from budget_simulator.simulator import BudgetSimulatorV45, FiscalMultipliers

RACINE = Path(__file__).resolve().parent.parent
ECARTS_PRODUCTION = (-0.08, -0.04, -0.03, -0.021, -0.02, -0.01, 0.0, 0.01, 0.02, 0.021, 0.03, 0.06)
ECARTS_CHOMAGE = (-0.04, -0.02, -0.011, -0.01, 0.0, 0.01, 0.02, 0.021, 0.03, 0.05)
# Années passées à get_multiplier : rang de l'année simulée (ce que passe le moteur) et années civiles.
ANNEES = (1, 2, 5, 10, 2026, 2030, 2031, 2035, 2040)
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
        for annee in ANNEES:
            def k(gap, ecart):
                etat = {'output_gap': gap, 'unemployment_gap': ecart, 'debt_ratio': dette, 'interest_rate': 0.02}
                return fm.get_multiplier(sens, composition, etat, annee, mesure)
            reference = k(0.0, 0.0)
            assert reference != 0.0
            ecarts = {(g, u): k(g, u) / reference - 1 for g in ECARTS_PRODUCTION for u in ECARTS_CHOMAGE
                      if k(g, u) != reference}
            assert not ecarts, (composition, annee, ecarts)


class _Economie(BudgetSimulatorV45):
    """Écart de production de départ imposé ; relève, à chaque appel de ``calculate_growth``, l'écart lu, la croissance
    rendue et sa décomposition (potentiel total, rappel, somme des impulsions × k × profil)."""
    ECART = 0.0

    def _reset_state(self):
        super()._reset_state()
        self.output_gap_courant = self.ECART

    def calculate_growth(self, year, economic_state):
        g = super().calculate_growth(year, economic_state)
        impulsions = sum(-k * d * p[year - an] for (an, _m, _c, _s), (d, k, p) in self._fiscal_impulses.items()
                         if 0 <= year - an < len(p))
        attendu = (self.croissance_potentielle_totale()
                   + self.economic_coeffs['chomage_gap_weight'] * economic_state['unemployment_gap']
                   - OUTPUT_GAP_RAPPEL * economic_state['output_gap'] + impulsions)
        self.__dict__.setdefault('_releve', []).append((year, economic_state['output_gap'], g, attendu, impulsions))
        return g


def _economie(ecart):
    classe = type('_Economie_%d' % round(ecart * 1000), (_Economie,), {'ECART': ecart})
    sim = classe(periods=10, mesures={'transition_ecologique': {'investissement': 30.0}})
    sim.simulate()
    return sim


@pytest.mark.parametrize('ecart', [-0.045, 0.0, 0.035])
def test_en_simulation_complete_l_effet_des_impulsions_ne_lit_pas_la_conjoncture(ecart):
    """Simulation complète (30 Md€ d'investissement vert dès 2026), écart de production de départ −4,5 %, 0 ou
    +3,5 % : chaque année, la croissance rendue = potentiel total + rappel + Σ impulsions × k × profil, à 1e-15 ; aucun
    facteur de récession ou de surchauffe sur l'effet des impulsions. Non-vacuité : en récession, plusieurs années
    sous −2 % d'écart avec un effet d'impulsions non nul."""
    releve = _economie(ecart).__dict__['_releve']
    for annee, gap, g, attendu, _imp in releve:
        assert g == pytest.approx(attendu, abs=1e-15), (annee, gap, g, attendu)
    if ecart < 0:
        assert sum(1 for _a, gap, _g, _t, imp in releve if gap < -0.02 and imp != 0.0) >= 2, releve


def test_en_simulation_complete_le_coefficient_de_chaque_impulsion_ne_depend_pas_de_l_ecart():
    """Mêmes impulsions stockées dans une économie en récession (−4,5 %) et à l'équilibre : pour chaque levier, flux
    et sens, le coefficient k de chaque année est le même dans les deux (dette au-delà de 110 % dans les deux)."""
    def coefficients(sim):
        return {(an, m, c, s): k for (an, m, c, s), (_d, k, _p) in sim._fiscal_impulses.items()}
    recession, equilibre = _economie(-0.045), _economie(0.0)
    kr, ke = coefficients(recession), coefficients(equilibre)
    communs = set(kr) & set(ke)
    assert len(communs) >= 5, (sorted(kr), sorted(ke))
    assert {c: (kr[c], ke[c]) for c in communs if kr[c] != ke[c]} == {}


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
