"""Désindexation des pensions proportionnelle à l'inflation, prestations alignées
(v0.6.7, lot 3C — audit Codex 10/2026 bloc B constat 2, arbitrage du mainteneur n° 2).

v0.6.6 : pensions = 1,5 Md€ × (1 − indexation) × min(années, 7), SANS inflation —
un gel total rapportait 3,00 Md€ en 2027 que l'inflation vaille 0 %, 1,5 % ou 4 %,
soit une inflation implicite de 0,39 % sur la masse des pensions. Prestations
(lot 2) : base 90 Md€ figée en euros 2025, et rien en 2026.

Contrat : économie(t) = masse indexée(t) × [1 − Π_s (1 + (1 − δ)π⁺_s) / (1 + π⁺_s)],
π⁺ = max(π, 0), δ = 1 − indexation, une revalorisation par an dès POLICY_START_YEAR, chacune à
l'inflation de l'ANNÉE PRÉCÉDENTE (2026 : l'inflation 2025 réalisée, INFLATION_BASE
— réfutation des handlers, v0.6.7 ; c'était l'inflation de l'année courante) ;
masse indexée = masse NOMINALE de la catégorie du moteur l'année t (× part indexée
pour les pensions, calée sur l'OFCE).

Re-déclaré en acte le 21/10/2026, motif « ratio exact v0.6.10 » (contre-audit externe,
réserve V2-03) : chaque revalorisation multipliait la masse par 1 − δπ⁺ (premier ordre) ;
la masse de l'année étant déjà pleinement revalorisée, le rapport exact est
(1 + (1 − δ)π⁺) / (1 + π⁺). Les valeurs attendues ci-dessous portent ce rapport ; les
propriétés (historique, plateau, calendrier N−1, symétrie au premier ordre) sont inchangées.

Re-déclaré le 23/11/2026, motif « nouveau découpage des lignes » (arbitrages du mainteneur des 22 et 23/11/2026) :
la masse indexée de l'année est l'ASSIETTE du levier, lue par ses accesseurs (``assiette_gel_pensions``,
``assiette_desindexation_minima_en_attente`` : assiette de 2025 × facteur organique de la ligne × indice de prix),
et non plus la masse de la ligne (``masse_categorie_nominale``), qui porte désormais 416 Md€ de pensions (ligne
recalée) et 109,3 Md€ d'aides sociales. Valeurs de l'assiette : tests/test_depense_decoupage.py. Les propriétés
gardées ici (formule de l'écart, calendrier, plateau, ancrage OFCE) ne changent pas.
"""
import pytest

from budget_simulator.constants import (
    POLICY_START_YEAR,
    RETRAITES_EROSION_PLATEAU_ANS,
)
from budget_simulator.simulator import BudgetSimulatorV45

# Clé « la loi » posée avec l'indexation : l'âge ne porte aucun écart, seul le
# levier d'indexation joue. Re-déclaré le 23/11/2026 : sans âge, un bloc
# retraites vaut 62,75 demandés chaque année, atteints en 2032, et ajouterait le coût de ce gel.
LOI = {'age_suit_la_loi': 1}


def _pension(indexation, year, inflation):
    sim = BudgetSimulatorV45(mesures={})
    d, _, _ = sim._apply_retraites({}, {'indexation': indexation, **LOI}, year, 3000.0, inflation, 0.075)
    return d, sim


def test_pensions_economie_proportionnelle_a_l_inflation():
    """RED v0.6.6 : −1,50 Md€ en 2026 à π = 0 %, 1,5 % ou 3 %. Désormais :
    2026 = masse indexée × la revalorisation légale effective du 1er janvier 2026
    (un fait, REVALORISATION_PENSIONS_2026), quelle que soit l'inflation du moteur ;
    la revalorisation 2027 porte l'inflation 2026 — nulle sans inflation,
    proportionnelle sinon (hors simulation : l'inflation de l'appel)."""
    from budget_simulator.constants import REVALORISATION_PENSIONS_2026 as r26
    gels_2026 = {pi: _pension(0.0, POLICY_START_YEAR, pi)[0] for pi in (0.0, 0.015, 0.03)}
    _, sim = _pension(0.0, POLICY_START_YEAR, 0.0)
    masse = sim.assiette_gel_pensions()[0]          # assiette du levier (re-déclaré le 23/11/2026, en-tête)
    # ratio exact v0.6.10 : gel = masse × r26 / (1 + r26) (v0.6.7 : masse × r26)
    assert all(g == pytest.approx(-masse * r26 / (1 + r26), rel=1e-12) for g in gels_2026.values())
    for pi in (0.0, 0.015, 0.03):
        d, _ = _pension(0.0, POLICY_START_YEAR + 1, pi)
        assert d == pytest.approx(-masse * (1 - 1 / ((1 + r26) * (1 + pi))), rel=1e-12), pi


def test_pensions_ancrage_ofce_annee_blanche_2026():
    """OFCE (P. Madec, billet du 30/06/2025, « Impôts et prestations : quels effets
    attendre d'une année blanche ? ») : gel des pensions de retraite au 1er janvier
    2026, revalorisation évitée 1,1 %, économie 3,7 Md€. Le moteur, sur SA masse
    nominale 2026 du statu quo et avec SA formule (le helper, l'hypothèse de l'OFCE
    passée comme taux de la revalorisation 2026), le reproduit à 0,05 Md€ près.

    Re-déclaré en acte le 21/10/2026, motif « ratio exact v0.6.10 » (V2-03) : le test
    recalculait la formule au premier ordre (masse × 1,1 % = 3,697 Md€) ; il passe
    désormais par le helper du moteur, qui rend masse × 1,1 % / 1,011 = 3,656 Md€.
    Tolérance INCHANGÉE (0,05 Md€) et toujours couverte, marge 0,006 Md€ : la part
    indexée 0,86 n'est pas re-dérivée dans une release d'équation (constants.py,
    § Désindexation des pensions — la dérivation cohérente avec le ratio exact
    donnerait 0,87).

    Re-déclaré le 23/11/2026, motif « assiette légale du gel » (arbitrage du mainteneur
    du 23/11/2026) : l'assiette n'est plus la ligne × 0,86 calée sur l'OFCE, mais les
    pensions dont la loi fixe la revalorisation, 301,8 Md€ en 2025 (tableur du COR,
    rapport annuel de juin 2026, données de la partie 2, feuille « Fig 2.6 », hors
    transferts internes : régimes de base et pensions publiques, hors régimes
    complémentaires ; ``PENSIONS_GELABLES_2025``), sur le chemin organique des retraites.

    Re-déclaré le 24/11/2026 (réfutation du lot L8, M-C) : l'identité du helper qui
    remplaçait l'ancrage ne gardait rien. Garde rétablie : le gel d'un an vaut 3,38 Md€
    (à 0,02 près), et son écart au chiffre de l'OFCE est EXPLIQUÉ, pour qu'un changement
    d'assiette, de rythme ou de taux rougisse. Source relue le 24/11/2026 (blog de l'OFCE,
    https://www.ofce.fr/blog2024/fr/2025/20250630_PIM/) : « la revalorisation « usuelle »
    s'établirait à de 1,1% en janvier 2026 » ; « Les pensions de retraites porteraient une
    grande part de l'effort budgétaire (3,7 milliards d'euros) », chiffrage du modèle de
    micro-simulation Ines (législation et population de 2023) ; le billet ne publie pas
    la masse gelée. Calcul :
      - masse implicite de l'OFCE (DÉDUIT) : 3,7 / 1,1 % = 336,4 Md€ ;
      - assiette du moteur en 2026 : 301,8 × 1,016 (rythme des retraites) × 1,0127
        (indice de prix des dépenses de 2026) = 310,5 Md€ ;
      - gel d'un an du moteur : 310,5 × 1,1 % / 1,011 (rapport exact) = 3,38 Md€ ;
      - écart à l'OFCE, −0,32 Md€ = (310,5 − 336,4) × 1,1 % / 1,011 (assiette légale
        contre la masse de l'OFCE, qui compte aussi d'autres pensions : −0,28)
        + 336,4 × (1,1 % / 1,011 − 1,1 %) (rapport exact contre premier ordre : −0,04)."""
    from budget_simulator.depense.lignes import PENSIONS_GELABLES_2025
    ofce, taux = 3.7, 0.011
    sim = BudgetSimulatorV45(periods=1, mesures={})
    sim.simulate()   # l'état final est celui de 2026
    masse_2026 = sim.assiette_gel_pensions()[0]     # assiette du levier (re-déclaré le 23/11/2026, en-tête)
    assert masse_2026 == pytest.approx(PENSIONS_GELABLES_2025 * sim._spending_factors['retraites']
                                       * sim.indice_prix_depenses(), rel=1e-15)
    ecart = sim._ecart_revalorisations(1.0, POLICY_START_YEAR, taux, 1, taux)
    gel_un_an = masse_2026 * ecart
    assert gel_un_an == pytest.approx(3.38, abs=0.02)
    masse_ofce = ofce / taux
    part_assiette = (masse_2026 - masse_ofce) * ecart
    part_formule = masse_ofce * (ecart - taux)
    assert gel_un_an - ofce == pytest.approx(-0.32, abs=0.02)
    assert part_assiette == pytest.approx(-0.28, abs=0.02)
    assert part_formule == pytest.approx(-0.04, abs=0.005)
    assert gel_un_an - ofce == pytest.approx(part_assiette + part_formule, rel=1e-12)


class _Script(BudgetSimulatorV45):
    """Le moteur, inflation imposée (année civile → π), masses relevées à chaque appel."""
    script: dict = {}

    def calculate_inflation(self, year, economic_state):
        return self.script[self.annee_base + year]

    def _apply_retraites(self, measure, params, year, gdp, inflation, unemployment):
        self.masses.setdefault('retraites', {})[year] = self.assiette_gel_pensions()[0]
        return super()._apply_retraites(measure, params, year, gdp, inflation, unemployment)

    def _apply_prestations_indexation(self, measure, params, year, gdp, inflation, unemployment):
        self.masses.setdefault('prestations', {})[year] = self.assiette_desindexation_minima_en_attente()[0]
        return super()._apply_prestations_indexation(measure, params, year, gdp, inflation, unemployment)


def _trajectoire(levier, params, script):
    cls = type('_S', (_Script,), {'script': script})
    sim = cls(periods=10, mesures={levier: params})
    sim.masses = {}
    _, _, rapport = sim.simulate()
    dep = {an['Année']: an.get(levier, {}).get('depenses', 0.0)
           for an in rapport['measure_impacts_by_year']}
    return dep, sim.masses


def _ecart(delta, script, annee, n_max, levier='retraites'):
    """Revalorisation de s à l'inflation de s − 1 ; celle de 2026 est un fait que
    le script n'impose pas : le taux légal effectif pour les pensions, l'inflation
    2025 réalisée (INFLATION_BASE) pour les prestations."""
    return _ecart_n_moins_1(delta, script, annee, n_max, _TAUX_2026[levier])


from budget_simulator.constants import INFLATION_BASE, REVALORISATION_PENSIONS_2026  # noqa: E402

_TAUX_2026 = {'retraites': REVALORISATION_PENSIONS_2026, 'prestations': INFLATION_BASE}

PIS = [0.011, 0.01, 0.03, 0.005, -0.01, 0.02, 0.0, 0.015, 0.04, 0.012, 0.018]
SCRIPT = dict(zip(range(2025, 2036), PIS))


def test_pensions_historique_et_plateau_de_cohortes():
    """Inflation quelconque (déflation comprise) : l'écart de niveau vaut le produit
    des revalorisations écoulées, chacune à l'inflation N−1 ; il cesse de croître après
    RETRAITES_EROSION_PLATEAU_ANS revalorisations (renouvellement des cohortes), sans
    jamais se rembourser."""
    dep, masses = _trajectoire('retraites', {'indexation': 0.8, **LOI}, SCRIPT)
    for annee in range(2026, 2036):
        attendu = -masses['retraites'][annee] * _ecart(0.2, SCRIPT, annee, RETRAITES_EROSION_PLATEAU_ANS)
        assert dep[annee] == pytest.approx(attendu, rel=1e-12, abs=1e-12), annee
    ratio = [dep[a] / masses['retraites'][a] for a in range(2026, 2036)]
    assert all(ratio[i + 1] <= ratio[i] + 1e-15 for i in range(9))
    fin_plateau = POLICY_START_YEAR + RETRAITES_EROSION_PLATEAU_ANS - 1
    assert ratio[-1] == pytest.approx(ratio[fin_plateau - 2026], rel=1e-12)


def test_pensions_l_ecart_constitue_ne_disparait_pas():
    """π = 2 % jusqu'en 2027 puis 0 : l'écart constitué subsiste ensuite, en part
    de la masse — revalorisations 2026 (taux légal effectif), 2027 et 2028 (les
    2 % de 2026 et 2027), rien au-delà."""
    from budget_simulator.constants import REVALORISATION_PENSIONS_2026 as r26
    script = {a: (0.02 if a <= 2027 else 0.0) for a in range(2025, 2036)}
    dep, masses = _trajectoire('retraites', {'indexation': 0.0, **LOI}, script)
    for annee in range(2028, 2036):
        # ratio exact v0.6.10 (v0.6.7 : 1 − (1 − r26) × 0,98²)
        assert dep[annee] / masses['retraites'][annee] == pytest.approx(
            -(1 - 1 / ((1 + r26) * 1.02 ** 2)), rel=1e-12)


def test_prestations_alignees_masse_nominale_et_premiere_revalorisation_2026():
    """RED lot 2 : base 90 Md€ en euros 2025 et 2026 = 0 (un gel voté pour 2026 ne
    rapportait rien en 2026). Désormais même convention que les pensions : masse
    NOMINALE de la catégorie `minima_sociaux` de l'année (90 Md€ en 2025), première
    revalorisation en 2026 (à l'inflation 2025 réalisée), dix au plus."""
    from budget_simulator.constants import INFLATION_BASE
    dep, masses = _trajectoire('prestations_indexation', {'taux_indexation': 0.8}, SCRIPT)
    # ratio exact v0.6.10 : 0,2 × π / (1 + π) (v0.6.7 : 0,2 × π)
    assert dep[2026] == pytest.approx(
        -masses['prestations'][2026] * 0.2 * INFLATION_BASE / (1 + INFLATION_BASE), rel=1e-12)
    for annee in range(2026, 2036):
        attendu = -masses['prestations'][annee] * _ecart(0.2, SCRIPT, annee, 10, 'prestations')
        assert dep[annee] == pytest.approx(attendu, rel=1e-12, abs=1e-12), annee
    assert masses['prestations'][2030] > 90.0   # masse nominale, plus des euros 2025


@pytest.mark.parametrize('annee', [POLICY_START_YEAR, POLICY_START_YEAR + 4, POLICY_START_YEAR + 9])
def test_pensions_symetrie_au_premier_ordre(annee):
    """±20 % autour de la pleine indexation : miroir EXACT la première année ; ensuite
    la composition des revalorisations écarte économie et surcoût de O((δπ)²) — un
    écart de NIVEAU composé n'est pas linéaire, ni d'un côté ni de l'autre."""
    eco, _ = _pension(0.8, annee, 0.02)
    sur, _ = _pension(1.2, annee, 0.02)
    if annee == POLICY_START_YEAR:
        assert sur == pytest.approx(-eco, rel=1e-12)
    else:
        n = min(annee - POLICY_START_YEAR + 1, RETRAITES_EROSION_PLATEAU_ANS)
        assert abs(sur + eco) <= abs(eco) * n * 0.2 * 0.02 * 1.01
        assert sur > 0 > eco


# ---------------------------------------------------------------------------
# Revalorisation à l'inflation N−1 (v0.6.7, réfutation des handlers, angle 3).
# La loi revalorise les pensions au 1er janvier, et les prestations au 1er avril,
# sur l'inflation PASSÉE ; c'est elle que l'OFCE chiffre (gel 2026 : 1,1 %,
# l'inflation 2025, 3,7 Md€) et sur elle qu'est calée la part indexée 0,86. Le
# moteur revalorisait à l'inflation de l'année COURANTE (π₂₀₂₆ = 1,33 %) : gel
# 2026 = 4,48 Md€, 21 % de trop sur l'ancrage même de la calibration.
# ---------------------------------------------------------------------------

def test_gel_des_pensions_2026_en_simulation_porte_la_revalorisation_legale():
    """RED : 4,48 Md€ (inflation 2026 du moteur), puis 3,70 (inflation 2025, 1,1 %,
    l'hypothèse de l'OFCE). La revalorisation du 1er janvier 2026 a eu lieu : 0,9 %
    (service-public.fr, circulaire Cnav 2025/29). Le gel 2026 vaut la masse indexée
    calée sur l'OFCE (336 Md€ = 3,7 / 1,1 %) × 0,9 % = 3,0 Md€ — la part indexée ne
    bouge pas, seul le taux évité change.

    Re-déclaré le 23/11/2026, motif « assiette légale du gel » (arbitrage du mainteneur
    du 23/11/2026) : la masse gelée est l'assiette légale de 2026 (301,8 Md€ de 2025 sur
    le chemin organique des retraites, lue au statu quo) et non plus la masse calée sur
    l'OFCE ; le taux évité reste 0,9 % et la tolérance (3 %, écarts de macro entre le
    statu quo et la simulation du gel) est inchangée. Mesuré : 2,77 Md€ (3,03 avant)."""
    from budget_simulator.constants import REVALORISATION_PENSIONS_2026 as r26
    _, _, rapport = BudgetSimulatorV45(periods=10, mesures={'retraites': {'indexation': 0.0}}).simulate()
    gel_2026 = -rapport['measure_impacts_by_year'][1]['retraites']['depenses']
    statu_quo = BudgetSimulatorV45(periods=1, mesures={})
    statu_quo.simulate()   # l'état final est celui de 2026
    assert r26 == 0.009
    assert gel_2026 == pytest.approx(statu_quo.assiette_gel_pensions()[0] * r26 / (1 + r26), rel=0.03)


def _ecart_n_moins_1(delta, script, annee, n_max, pi_2025):
    # pi_2025 : le taux de la revalorisation 2026 (un fait, jamais le script)
    """Revalorisation de l'année s à l'inflation de s − 1 ; celle de 2026 à
    l'inflation 2025 réalisée (constante INSEE du moteur, pas le script).
    Rapport exact masse sous-indexée / masse pleinement revalorisée (v0.6.10,
    V2-03), écrit sous sa forme « deux masses » indépendamment du moteur ;
    v0.6.7 : f *= 1 − δπ⁺."""
    f = 1.0
    for s in range(POLICY_START_YEAR, min(annee, POLICY_START_YEAR + n_max - 1) + 1):
        pi = max(pi_2025 if s == POLICY_START_YEAR else script[s - 1], 0.0)
        f *= (1 + (1 - delta) * pi) / (1 + pi)
    return 1 - f


@pytest.mark.parametrize('levier, params, n_max, cle', [
    ('retraites', {'indexation': 0.8, **LOI}, RETRAITES_EROSION_PLATEAU_ANS, 'retraites'),
    ('prestations_indexation', {'taux_indexation': 0.8}, 10, 'prestations'),
])
def test_revalorisation_a_l_inflation_de_l_annee_precedente(levier, params, n_max, cle):
    """Inflation scriptée quelconque (déflation comprise) : chaque revalorisation
    porte l'inflation de l'année PRÉCÉDENTE ; celle de 2026 est un fait,
    indépendant du script — le taux légal effectif pour les pensions, l'inflation
    2025 réalisée pour les prestations."""
    script = {**SCRIPT, 2025: 0.5}   # 2025 scripté absurde : jamais lu
    dep, masses = _trajectoire(levier, params, script)
    for annee in range(2026, 2036):
        attendu = -masses[cle][annee] * _ecart_n_moins_1(0.2, script, annee, n_max, _TAUX_2026[cle])
        assert dep[annee] == pytest.approx(attendu, rel=1e-12, abs=1e-12), annee
