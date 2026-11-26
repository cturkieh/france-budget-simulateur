"""Tests-propriétés : symétrie budgétaire de l'indexation des retraites.

Contrat verrouillé (cf METHODOLOGIE.md § Retraites) :
- sur-indexation (> 100 %) = surcoût budgétaire, miroir exact de l'économie
  de sous-indexation pour une revalorisation (ratio exact v0.6.10,
  (1 + (1 − δ)π) / (1 + π)), au premier ordre une fois composée ;
- érosion CUMULATIVE (v0.6.7) : écart de niveau composé des revalorisations
  écoulées, chacune à l'inflation de son année, sur la masse indexée
  (pensions que la loi peut geler, 301,8 Md€ de 2025 sur le chemin des
  retraites, depuis le 23/11/2026 ; avant : 0,86 × masse nominale), plateau
  RETRAITES_EROSION_PLATEAU_ANS revalorisations — détail et ancrage OFCE :
  tests/test_desindexation_v067.py ;
- trajectoires ≤ 100 % par ailleurs inchangées — couvertes par les golden
  masters (renaissance_2027 à 0.9, im_competitivite_2029 à 0.8).
"""

import pytest

from budget_simulator.constants import (
    POLICY_START_YEAR,
    RETRAITES_EROSION_PLATEAU_ANS,
    retraites_ref_age_ans,
)
from budget_simulator.simulator import BudgetSimulatorV45

_GDP, _INFLATION, _UNEMP = 3000.0, 0.02, 0.075

# Dernière année de croissance de l'érosion (l'écart au statu quo plafonne ensuite).
_PLATEAU_YEAR = POLICY_START_YEAR + RETRAITES_EROSION_PLATEAU_ANS - 1


def _delta_depenses(indexation: float, year: int) -> float:
    """Impact dépenses (Md€, négatif = économie) du handler retraites —
    âge à la loi (clé « la loi » ; re-déclaré le 23/11/2026 : sans âge, le bloc
    vaut 62,75 demandés chaque année, atteints en 2032, et ajouterait le coût de ce gel), durée au défaut."""
    sim = BudgetSimulatorV45(mesures={})
    delta, _, _ = sim._apply_retraites(
        {}, {'indexation': indexation, 'age_suit_la_loi': 1}, year, _GDP, _INFLATION, _UNEMP
    )
    return delta


def test_surindexation_a_un_cout_budgetaire():
    """120 % de compensation = dépense supplémentaire, pas un repas gratuit."""
    assert _delta_depenses(1.2, POLICY_START_YEAR + 4) > 0


def test_symetrie_sous_sur_indexation():
    """±20 % d'écart à la pleine indexation → impacts budgétaires miroirs AU
    PREMIER ORDRE (v0.6.7) : exacts la première année, puis la composition des
    revalorisations les écarte de O((δπ)²) — (1+x)ⁿ − 1 contre 1 − (1−x)ⁿ."""
    for year in (POLICY_START_YEAR, POLICY_START_YEAR + 2,
                 POLICY_START_YEAR + 4, POLICY_START_YEAR + 9):
        economie = _delta_depenses(0.8, year)
        surcout = _delta_depenses(1.2, year)
        n = min(year - POLICY_START_YEAR + 1, RETRAITES_EROSION_PLATEAU_ANS)
        assert surcout == pytest.approx(-economie, rel=n * 0.2 * _INFLATION), (
            f"asymétrie en {year} : économie {economie:+.2f} vs surcoût {surcout:+.2f}"
        )


def test_pleine_indexation_neutre():
    """100 % = statu quo légal, zéro impact budgétaire."""
    assert _delta_depenses(1.0, POLICY_START_YEAR + 4) == 0


def test_symetrie_age_et_duree():
    """Le refactor uniformise aussi âge et durée : ±1 an autour de la
    référence → impacts budgétaires miroirs (même contrat que l'indexation,
    non couvert par les golden masters en direction baisse).

    Recalibrage v0.6.1 : l'écart d'âge se mesure désormais au DROIT EN VIGUEUR
    de l'année simulée (62,75 ans jusqu'en 2027, 64 ans dès 2033), plus à une
    référence figée à 62,75. Les valeurs ±1 an sont donc dérivées de
    `retraites_ref_age_ans(year)` au lieu d'être épinglées — c'est la symétrie
    qui est testée, pas le millésime. La durée seule se teste avec la clé « la
    loi » (re-déclaré le 23/11/2026 : sans âge, le bloc porte le gel de 62,75)."""
    sim = BudgetSimulatorV45(mesures={})
    year = POLICY_START_YEAR + 4
    ref_age = retraites_ref_age_ans(year)

    def delta(params):
        d, _, _ = sim._apply_retraites({}, params, year, _GDP, _INFLATION, _UNEMP)
        return d

    assert delta({'age_depart': ref_age + 1.0}) == pytest.approx(
        -delta({'age_depart': ref_age - 1.0}))
    assert delta({'duree_cotisation': 43.5, 'age_suit_la_loi': 1}) == pytest.approx(
        -delta({'duree_cotisation': 41.5, 'age_suit_la_loi': 1}))


def test_gel_total_erosion_composee_puis_plateau():
    """Caractérisation, valeurs épinglées en littéral à dessein (v0.6.7) : hors
    simulation, masse = base 2025 (380 Md€) × 0,86, π = 2 % chaque année ; la
    revalorisation 2026 est le taux légal effectif (0,9 %), les suivantes
    l'inflation N−1 ; écart = 326,8 × [1 − 1 / (1,009 × 1,02ⁿ⁻¹)], ratio exact.
    Re-déclaré en acte le 21/10/2026, motif « ratio exact v0.6.10 » (contre-audit
    externe V2-03 : la masse est déjà pleinement revalorisée, le gel d'une
    revalorisation π en retire π / (1 + π)) ; v0.6.7-v0.6.9, premier ordre :
    326,8 × [1 − 0,991 × 0,98ⁿ⁻¹] = −2,9412 / −28,0830 / −39,9121. (v0.6.6 :
    1,5 Md€ × années, soit −1,5 / −7,5 / −10,5 quelle que soit l'inflation ; avant
    la réfutation des handlers : 326,8 × [1 − 0,98ⁿ], −6,536 / −31,3987 / −43,0966 ;
    à 1,1 % pour 2026 : −3,5948 / −28,6858 / −40,4911.)
    Re-déclaré le 23/11/2026, motif « assiette légale du gel » (arbitrage du
    mainteneur du 23/11/2026) : la masse indexée hors simulation est la sous-masse
    des pensions que la loi peut geler, 301,8 Md€ (COR, juin 2026), au lieu de
    0,86 × 380 = 326,8 : écart = 301,8 × [1 − 1 / (1,009 × 1,02ⁿ⁻¹)] ; avant :
    −2,9150 / −27,5803 / −39,1994."""
    assert _delta_depenses(0.0, POLICY_START_YEAR) == pytest.approx(-2.6920, abs=1e-4)
    assert _delta_depenses(0.0, POLICY_START_YEAR + 4) == pytest.approx(-25.4704, abs=1e-4)
    assert _delta_depenses(0.0, _PLATEAU_YEAR) == pytest.approx(-36.2006, abs=1e-4)
    # Plateau : au-delà, l'écart au statu quo n'augmente plus.
    assert _delta_depenses(0.0, POLICY_START_YEAR + 9) == pytest.approx(
        _delta_depenses(0.0, _PLATEAU_YEAR)
    )


def test_surindexation_degrade_le_deficit_en_simulation_complete(statu_quo):
    """Intégration bout en bout : sur-indexer à 120 % doit creuser le déficit
    par rapport au statu quo (câblage handler → assemblage vérifié)."""
    sur_df, _, _ = BudgetSimulatorV45(
        mesures={'retraites': {'indexation': 1.2}}
    ).simulate()
    year = POLICY_START_YEAR + 4
    base = statu_quo.loc[statu_quo['Année'] == year, 'Déficit/PIB %'].iloc[0]
    sur = sur_df.loc[sur_df['Année'] == year, 'Déficit/PIB %'].iloc[0]
    assert sur < base, (
        f"déficit {year} inchangé malgré la sur-indexation : {sur} vs {base}"
    )
