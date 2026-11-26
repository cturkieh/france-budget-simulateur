"""Croissance : la traînée de dette est retirée (arbitrage du mainteneur du 23/11/2026).

Le moteur ôtait chaque année à la croissance POTENTIELLE −0,005 × (dette/PIB − 0,9) au-delà de 90 % du PIB, soit
−0,05 point de croissance par 10 points de dette, et relevait le tendanciel de départ du même frein au niveau de la
dette de 2025 (1,2285 % au lieu du potentiel officiel de 1,1 %). Le coefficient n'avait pas de source : les « −0,008 »
et « −0,003 » attribués à Reinhart-Rogoff et à Herndon, Ash et Pollin comparent des croissances moyennes par tranche
de dette, pas une pente. Les sources rouvertes ne s'accordent pas : Heimberger (Journal of Economic Surveys 37(4),
2023, méta-analyse de 826 estimations tirées de 48 études) trouve en moyenne −0,14 point de croissance par 10 points
de dette, mais « we cannot reject a zero effect after correcting for publication bias » ; Kumar et Woo (FMI WP/10/174,
2010) −0,15 à −0,2 point par 10 points de dette initiale dans les économies avancées ; Pescatori, Sandri et Simon (FMI,
2014) aucun seuil. Le moteur ne compte plus de lien direct entre le niveau de la dette et la croissance : limite
déclarée ; la dette agit encore par la prime de taux.

Contrat verrouillé ici : la croissance et le potentiel ne lisent plus la dette ; le tendanciel de départ est le
potentiel officiel (la formule de ré-ancrage, coefficient nul) ; le potentiel publié est la somme de ses trois
composantes publiées ; plus aucun symbole de la traînée dans le moteur.
"""
import ast
from pathlib import Path

import pytest

from budget_simulator import constants
from budget_simulator.simulator import BudgetSimulatorV45

RACINE = Path(__file__).resolve().parent.parent
DETTES = (0.5, 0.9, 1.157, 1.3, 1.6, 2.5)


def _croissance_et_potentiel(dette):
    sim = BudgetSimulatorV45(periods=1)
    sim._reset_state()
    sim._last_impacts = {}
    etat = {'output_gap': 0.0, 'unemployment_gap': 0.0, 'debt_ratio': dette,
            'unemployment': 0.075, 'deficit_ratio': -0.05, 'interest_rate': 0.03}
    croissance = sim.calculate_growth(1, etat)
    return croissance, sim.croissance_potentielle_totale()


def test_la_croissance_et_le_potentiel_ne_lisent_pas_la_dette():
    """Même état, dette de 50 % à 250 % du PIB : croissance et potentiel total identiques au bit. Avant le retrait,
    160 % de dette ôtait 0,35 point à l'un et à l'autre par rapport à 90 %."""
    reference = _croissance_et_potentiel(0.9)
    ecarts = {d: tuple(a - b for a, b in zip(_croissance_et_potentiel(d), reference)) for d in DETTES}
    assert all(e == (0.0, 0.0) for e in ecarts.values()), ecarts


def test_le_tendanciel_de_depart_est_le_potentiel_de_la_mission():
    """Sans traînée, la formule de ré-ancrage rend le potentiel tel quel, sans terme de dette : le tendanciel de départ
    est la valeur de la prévision, et non elle + 0,005 × (1,157 − 0,9) (1,2285 % quand elle valait 1,1 %).

    Re-déclaré le 26/11/2026 (lot de corrections sourcées, nuit du 25 au 26) : le tendanciel de départ, celui de 2025
    et 2026, vaut 1,2 %, la valeur de la prévision du Gouvernement pour ces deux années (avis du HCFP n° 2026-3,
    tableau 11, et n° 2026-5, tableau 17 ; tests/test_croissance_potentielle_raa.py). Ancienne valeur gardée ici :
    1,1 %, égale à CROISSANCE_POTENTIELLE_MISSION (moyenne 2027-2030 de la prévision), qui reste 1,1 % et ne sert plus
    qu'aux seuils d'hystérèse."""
    assert constants.CROISSANCE_POTENTIELLE == 0.012               # 0,011 jusqu'au 26/11/2026
    assert constants.CROISSANCE_POTENTIELLE_MISSION == 0.011
    assert BudgetSimulatorV45(periods=1).base_params['croissance_potentielle'] == constants.CROISSANCE_POTENTIELLE


@pytest.fixture(scope='module')
def pleine_precision():
    import budget_simulator.engine.orchestrator as orch
    mp = pytest.MonkeyPatch()
    mp.setattr(orch, 'round', lambda x, n=None: float(x), raising=False)
    yield
    mp.undo()


@pytest.mark.parametrize('annee_debut', [2028, None], ids=['cadre_2028', 'historique'])
def test_le_potentiel_publie_est_la_somme_de_ses_trois_composantes(pleine_precision, annee_debut):
    """Programme vide (budget voté en mode cadre, statu quo en mode historique) : chaque année, la colonne du
    potentiel total = tendanciel + offre structurelle + offre de travail, à 1e-12 point ; plus de quatrième terme
    sans colonne (la traînée ôtait 0,13 point dès 2026, puis davantage à mesure que la dette montait)."""
    kw = {} if annee_debut is None else {'annee_debut': annee_debut}
    _, detail, _ = BudgetSimulatorV45(periods=10, mesures={}, **kw).simulate()
    for annee, r in detail.set_index('Année').iterrows():
        somme = r['Croissance_Potentielle %'] + r['Bonus_Potentiel_Supply %'] + r['Bonus_Offre_Travail %']
        assert r['Croissance_Potentielle_Totale %'] == pytest.approx(somme, abs=1e-12), (annee, r.to_dict())


@pytest.mark.parametrize('mesures', [{}, {'transition_ecologique': {'investissement': 30.0}}],
                         ids=['statu_quo', 'investissement_vert_30'])
def test_en_simulation_complete_la_croissance_ne_depend_pas_de_la_dette_de_depart(pleine_precision, mesures):
    """Simulation complète, dettes de départ de 115,7 % et de 140 % du PIB, toutes deux au-delà des 110 % du × 0,95
    des multiplicateurs (seul le niveau de dette diffère) : croissance, PIB réel et potentiel publiés identiques au bit
    chaque année ; la dette diffère (non-vacuité). Ferme la voie d'une traînée remise ailleurs que dans
    ``calculate_growth`` (sur le tendanciel, ou sur la croissance du bloc « demande »). Mode historique : le mode cadre
    impose la dette observée de 2026 (atterrissage)."""
    sorties = []
    for dette in (1.157, 1.40):
        sim = BudgetSimulatorV45(periods=10, mesures=mesures)
        sim.base_params['dette_ratio'] = dette
        df, detail, _ = sim.simulate()
        sorties.append((df, detail))
    (df_a, det_a), (df_b, det_b) = sorties
    assert list(df_a['Croissance %']) == list(df_b['Croissance %'])
    assert list(det_a['PIB_Réel_Base2025']) == list(det_b['PIB_Réel_Base2025'])
    assert list(det_a['Croissance_Potentielle_Totale %']) == list(det_b['Croissance_Potentielle_Totale %'])
    assert df_b['Dette/PIB %'].iloc[-1] > df_a['Dette/PIB %'].iloc[-1] + 20


def _identifiants(arbre):
    for n in ast.walk(arbre):
        if isinstance(n, ast.Name):
            yield n.id
        elif isinstance(n, ast.Attribute):
            yield n.attr
        elif isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            yield n.name
        elif isinstance(n, ast.arg):
            yield n.arg
        elif isinstance(n, ast.alias):
            yield n.asname or n.name
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.isidentifier():
            yield n.value   # clés de dictionnaire ('debt_drag', …)


def test_aucun_symbole_de_la_trainee_dans_le_moteur():
    """Ni constante, ni coefficient, ni état, ni champ de la photographie du potentiel."""
    interdits = {'DEBT_DRAG_COEFF', 'DEBT_DRAG_SEUIL', 'debt_drag', '_debt_drag', 'trainee_dette'}
    trouves = {}
    for fichier in sorted((RACINE / 'budget_simulator').rglob('*.py')) + [RACINE / 'api.py']:
        noms = set(_identifiants(ast.parse(fichier.read_text(encoding='utf-8'))))
        if noms & interdits:
            trouves[str(fichier.relative_to(RACINE))] = sorted(noms & interdits)
    assert not trouves, trouves
