"""Rythmes hors prix des lignes, avec ruptures datées : ``budget_simulator/depense/rythmes.py``.

Le calcul de la dépense de base lit le rythme de l'année CIVILE simulée (année
des bases + indice d'année), jamais l'indice d'année seul ; le dictionnaire de
scalaires ``spending_growth_rates`` en est dérivé (première rupture) pour ses
lecteurs existants.
"""
import math

import pytest

from budget_simulator.depense import lignes, rythmes
from budget_simulator.simulator import BudgetSimulatorV45


def _facteur_apres_un_pas(sim, ligne, year):
    sim._reset_state()
    sim.calculate_expenditures(3000.0, 0.015, 0.015, sim.base_params['chomage_base'], year, 0.0)
    return sim._spending_factors[ligne]


def test_une_rupture_datee_se_lit_a_la_bonne_annee():
    sim = BudgetSimulatorV45(periods=1)
    sim.rythmes_depense['retraites'] = ((2026, 0.016, 'essai'), (2031, 0.009, 'essai'))
    assert _facteur_apres_un_pas(sim, 'retraites', 1) == 1 + 0.016     # 2026
    assert _facteur_apres_un_pas(sim, 'retraites', 5) == 1 + 0.016     # 2030
    assert _facteur_apres_un_pas(sim, 'retraites', 6) == 1 + 0.009     # 2031
    assert _facteur_apres_un_pas(sim, 'retraites', 10) == 1 + 0.009    # 2035


def test_la_rupture_se_lit_a_l_annee_civile_pas_a_l_indice():
    """Base décalée d'un an (2024) : l'indice 6 est 2030, la rupture de 2031
    tombe à l'indice 7. Une lecture à l'indice d'année (« year >= 6 ») échoue."""
    sim = BudgetSimulatorV45(periods=1)
    sim.rythmes_depense['retraites'] = ((2025, 0.016, 'essai'), (2031, 0.009, 'essai'))
    sim.annee_base = 2024
    assert _facteur_apres_un_pas(sim, 'retraites', 6) == 1 + 0.016     # 2030
    assert _facteur_apres_un_pas(sim, 'retraites', 7) == 1 + 0.009     # 2031


def test_aucun_rythme_avant_la_premiere_rupture():
    with pytest.raises(ValueError):
        rythmes.rythme_de_l_annee(((2026, 0.01, 'essai'),), 2025)
    assert rythmes.rythme_de_l_annee(((2026, 0.01, 's'), (2031, 0.02, 's')), 2030) == 0.01
    assert rythmes.rythme_de_l_annee(((2026, 0.01, 's'), (2031, 0.02, 's')), 2031) == 0.02


def test_les_scalaires_du_simulateur_sont_derives_des_rythmes():
    sim = BudgetSimulatorV45(periods=1)
    attendu = {ligne: r[0][1] for ligne, r in rythmes.RYTHMES_HORS_PRIX.items()}
    assert list(sim.spending_growth_rates.items()) == list(attendu.items())
    assert dict(sim.rythmes_depense) == dict(rythmes.RYTHMES_HORS_PRIX)


def test_chaque_ligne_a_un_rythme_et_aucun_rythme_n_est_orphelin():
    assert set(rythmes.RYTHMES_HORS_PRIX) <= set(lignes.BASES_LIGNES_2025)
    assert set(lignes.BASES_LIGNES_2025) - set(rythmes.RYTHMES_HORS_PRIX) <= {'chomage'}
    for ligne, ruptures in rythmes.RYTHMES_HORS_PRIX.items():
        assert ruptures[0][0] == lignes.ANNEE_DES_BASES + 1, ligne
        assert all(math.isfinite(t) and s.strip() for _a, t, s in ruptures), ligne


@pytest.mark.parametrize('defaut', [
    {'ligne_inconnue': ((2026, 0.0, 's'),)},
    {'retraites': ()},
    {'retraites': ((2027, 0.0, 's'),)},
    {'retraites': ((2026, 0.0, 's'), (2026, 0.1, 's'))},
    {'retraites': ((2026, float('nan'), 's'),)},
    {'retraites': ((2026, 0.0, ' '),)},
], ids=['ligne-inconnue', 'sans-rupture', 'premiere-annee', 'annees-non-croissantes', 'nan', 'sans-source'])
def test_un_rythme_mal_forme_est_refuse(defaut):
    mal = {**rythmes.RYTHMES_HORS_PRIX, **defaut}
    with pytest.raises(ValueError):
        rythmes._verifier(mal)


def test_une_ligne_sans_rythme_est_refusee():
    mal = {k: v for k, v in rythmes.RYTHMES_HORS_PRIX.items() if k != 'sante'}
    with pytest.raises(ValueError):
        rythmes._verifier(mal)


def test_retraites_1_6_jusqu_en_2030_puis_0_9():
    """Arbitrage du mainteneur du 19/11/2026 : retraites au rythme de la mission
    (1,6 % hors prix) jusqu'en 2030, puis au rythme du COR (rapport annuel de juin
    2026, Tableau 2.1 : +0,9 % par an en euros constants sur 2030-2045) à partir
    de 2031."""
    r = rythmes.RYTHMES_HORS_PRIX['retraites']
    assert [a for a, _t, _s in r] == [2026, 2031]
    assert rythmes.rythme_de_l_annee(r, 2030) == 0.016
    assert rythmes.rythme_de_l_annee(r, 2031) == 0.009
    assert rythmes.rythme_de_l_annee(r, 2035) == 0.009


def test_sante_1_9_sur_toute_la_periode():
    """Arbitrage du mainteneur du 20/11/2026 : santé à 1,9 % hors prix, une seule
    rupture (aucune source ne décrit de rupture après 2030). Calcul de France
    Budget : Ondam 273 -> 313 Md€ de 2026 à 2030 (mission, Tableau 4), 3,5 % par an
    prix compris, moins 1,58 % de prix (hypothèses de la mission)."""
    r = rythmes.RYTHMES_HORS_PRIX['sante']
    assert len(r) == 1 and r[0][:2] == (2026, 0.019)


def test_dependance_2_1_sur_toute_la_periode():
    """Arbitrage du mainteneur du 21/11/2026 : dépendance à 2,1 % hors prix, une seule
    rupture. Calcul de France Budget sur le HCSP (document de travail, aide à
    l'autonomie des personnes âgées 32,1 Md€ en 2025 -> 54,2 Md€ de 2025 en 2050,
    « augmentation de 69 %, hors inflation ») : (54,2 / 32,1) ** (1 / 25) − 1 ≈ 2,1 %."""
    r = rythmes.RYTHMES_HORS_PRIX['dependance']
    assert len(r) == 1 and r[0][:2] == (2026, 0.021)
    assert (54.2 / 32.1) ** (1 / 25) - 1 == pytest.approx(0.021, abs=0.0005)
