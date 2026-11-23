"""Rythmes hors prix des lignes, avec ruptures datées : ``budget_simulator/depense/rythmes.py``.

Le calcul de la dépense de base lit le rythme de l'année CIVILE simulée (année
des bases + indice d'année), jamais l'indice d'année seul ; le dictionnaire de
scalaires ``spending_growth_rates`` en est dérivé (première rupture) pour ses
lecteurs existants.
"""
import math
import re
from pathlib import Path

import pytest

import budget_simulator
from budget_simulator.depense import lignes, rythmes
from budget_simulator.simulator import BudgetSimulatorV45


def _facteur_apres_un_pas(sim, ligne, year):
    # Rythmes organiques seuls : table des trajectoires votées vidée (un pas isolé après
    # la dernière année votée lève, depense/trajectoires.py ; tests/test_depense_helpers_sans_loi.py).
    sim._trajectoires_votees = ()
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


def test_la_ligne_chomage_n_a_pas_de_rythme():
    """Arbitrage du mainteneur du 23/11/2026 : le rythme de −0,3 % de la version
    0.9.1, jamais lu (le facteur de la ligne suit le taux de chômage), est
    retiré ; la dépense de base calcule sans lui."""
    assert 'chomage' not in rythmes.RYTHMES_HORS_PRIX
    sim = BudgetSimulatorV45(periods=1)
    assert 'chomage' not in sim.rythmes_depense and 'chomage' not in sim.spending_growth_rates
    assert _facteur_apres_un_pas(sim, 'chomage', 1) == 1.0     # chômage au taux de base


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


# --- Lecteurs du scalaire spending_growth_rates (rythme de la PREMIÈRE rupture) ---
# Garde ajoutée le 23/11/2026 après réfutation : un module qui lit
# ``spending_growth_rates['ligne']`` ne voit que la première rupture de la ligne
# (aujourd'hui : l'indice de la masse salariale publique de base de
# l'orchestrateur, ``masse_salariale``). Poser une rupture datée sur une ligne
# ainsi lue, sans traiter ce lecteur, désaccorderait ce lecteur et la dépense de
# base sans bruit : la garde rougit.
_LECTURE_SCALAIRE = re.compile(r"spending_growth_rates\s*(?:\[\s*|\.get\(\s*)['\"](\w+)['\"]")


def _lignes_lues_en_scalaire(racine):
    """{ligne: [fichier:ligne, ...]} des lectures du scalaire dans le code du moteur (commentaires exclus)."""
    lues = {}
    for chemin in sorted(Path(racine).rglob('*.py')):
        for numero, texte in enumerate(chemin.read_text(encoding='utf-8').splitlines(), start=1):
            for m in _LECTURE_SCALAIRE.finditer(texte.split('#')[0]):
                lues.setdefault(m.group(1), []).append(f'{chemin.name}:{numero}')
    return lues


def _ruptures_datees_lues_en_scalaire(rythmes_des_lignes, lues):
    return {ligne: (lues[ligne], [a for a, _t, _s in rythmes_des_lignes[ligne]])
            for ligne in lues if ligne in rythmes_des_lignes and len(rythmes_des_lignes[ligne]) > 1}


def test_aucune_rupture_datee_sur_une_ligne_lue_en_scalaire():
    lues = _lignes_lues_en_scalaire(Path(budget_simulator.__file__).parent)
    assert 'masse_salariale' in lues, lues       # la garde voit bien le lecteur de l'orchestrateur
    defauts = _ruptures_datees_lues_en_scalaire(rythmes.RYTHMES_HORS_PRIX, lues)
    assert not defauts, (f"rupture datée sur une ligne lue en scalaire (spending_growth_rates = première "
                         f"rupture) : traiter d'abord ces lecteurs {defauts}")


def test_la_garde_du_scalaire_rougit_sur_une_rupture_de_la_masse_salariale():
    mal = dict(rythmes.RYTHMES_HORS_PRIX,
               masse_salariale=((2026, 0.006, 'essai'), (2031, 0.003, 'essai')))
    lues = _lignes_lues_en_scalaire(Path(budget_simulator.__file__).parent)
    assert 'masse_salariale' in _ruptures_datees_lues_en_scalaire(mal, lues)
