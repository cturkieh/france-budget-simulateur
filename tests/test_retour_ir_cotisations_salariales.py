"""Retour d'impôt sur le revenu d'une baisse de cotisations salariales (arbitrage du mainteneur du 18/11/2026).

Une cotisation salariale est déductible du revenu imposable (CGI, art. 83) : la baisser relève le revenu imposable
des salariés du montant baissé, donc leur impôt sur le revenu, de τ × la baisse ; la relever le réduit d'autant.
τ = taux marginal moyen d'imposition des salariés du privé de l'évaluation préalable de l'article 38 du PLF 2018
(17,10 %, PDF p. 206), le taux que le rapport n° 273 de l'Assemblée nationale (tome III) applique aux cotisations
salariales supprimées ; appliqué au montant entier (la lecture « × 0,9 » de l'abattement de 10 % est une déduction,
non retenue), l'année même.

Contrat verrouillé :
1. une seule constante, 0,171 ;
2. le levier rend 0,171 × son montant l'année même, dans ses recettes ET au canal ménages des prélèvements directs
   (l'impôt payé en plus réduit le revenu rendu aux salariés), en mode montant (5, 15 et 120 Md€, les trois
   programmes publiés qui le touchent) et en mode points, chaque année ; une hausse coûte le même taux ;
3. la CSG ne rend rien : une hausse de CSG garde son rendement brut, quel que soit le taux du retour des
   cotisations (aucune loi de déductibilité n'est écrite par un programme) ;
4. le Gini reste celui du montant rendu aux salariés, brut (à dire dans la Documentation).
"""
import pytest

import budget_simulator.constants as C
import budget_simulator.handlers.fiscalite_menages as FM
from budget_simulator.simulator import BudgetSimulatorV45

TAUX = 0.171


class _Capture(BudgetSimulatorV45):
    def apply_measures(self, year, spending, revenues, gdp, inflation, unemployment):
        sp, rv, imp = super().apply_measures(year, spending, revenues, gdp, inflation, unemployment)
        self.__dict__.setdefault('_vus', []).append((year, gdp, imp))
        return sp, rv, imp


def _impacts(mesures, annee_debut=None, periods=8):
    sim = _Capture(periods=periods, mesures=mesures, annee_debut=annee_debut)
    sim.simulate()
    return sim, sim._vus


def test_une_seule_constante_au_taux_du_plf_2018():
    assert C.TAUX_RETOUR_IR_COTISATIONS_SALARIALES == TAUX


@pytest.mark.parametrize('annee_debut', [None, 2028])
@pytest.mark.parametrize('montant', [5.0, 15.0, 120.0])
def test_une_baisse_en_montant_rend_17_1_pct_l_annee_meme(montant, annee_debut):
    """Renaissance (5), LR (15), Nouvelle Énergie (120 Md€ par an) : chaque année d'application, la recette du
    levier vaut −(1 − 0,171) × le montant, et le canal ménages des prélèvements directs le même montant net."""
    _sim, vus = _impacts({'cotisations_salariales': {'montant_md': montant}}, annee_debut)
    n = 0
    for year, _gdp, imp in vus:
        bloc = imp.get('cotisations_salariales')
        if not bloc or not bloc.get('recettes'):
            continue
        n += 1
        attendu = -montant + TAUX * montant
        assert bloc['recettes'] == pytest.approx(attendu, rel=1e-15), (year, bloc['recettes'])
        assert bloc['menages']['prelevements_directs'] == pytest.approx(attendu, rel=1e-15), year
    assert n >= 5


def test_une_baisse_en_points_rend_17_1_pct_du_cout_du_point():
    """Mode points : coût brut = points × coût du point × indice d'assiette de l'année ; retour 0,171 × ce coût."""
    sim, vus = _impacts({'cotisations_salariales': {'baisse_points': 2.0}})
    n = 0
    for year, gdp, imp in vus:
        bloc = imp.get('cotisations_salariales')
        if not bloc or not bloc.get('recettes'):
            continue
        n += 1
        brut = -2.0 * C.COUT_PAR_POINT_COTIS_SAL * sim._indice_pib_source(C.ANNEE_SOURCE_COTIS_SAL, gdp)
        assert bloc['recettes'] == pytest.approx(brut - TAUX * brut, rel=1e-12), year
        assert bloc['menages']['prelevements_directs'] == pytest.approx(brut - TAUX * brut, rel=1e-12), year
    assert n >= 5


def test_une_hausse_coute_le_meme_taux():
    """Symétrie (le domaine du registre ne permet qu'une baisse ; appel direct du handler) : une hausse de 5 Md€
    rapporte (1 − 0,171) × 5, l'impôt sur le revenu baissant de 0,171 × 5."""
    sim = BudgetSimulatorV45(periods=2)
    mesure = sim.measure_registry['cotisations_salariales']
    dep, rec, imp = sim._apply_cotisations_salariales(mesure, {'montant_md': -5.0}, 2026, 3000.0, 0.015, 0.075)
    assert dep == 0
    assert rec == pytest.approx(5.0 - TAUX * 5.0, rel=1e-15)
    assert imp['recettes'] == rec and imp['menages']['prelevements_directs'] == rec


def test_la_csg_ne_rend_rien(monkeypatch):
    """Écologistes (+1 point de CSG) avec une baisse de cotisations : la recette de la CSG est la même, au bit,
    que le retour des cotisations soit compté ou non ; celle des cotisations change (non-vacuité)."""
    mesures = {'csg': {'taux': 0.108039}, 'cotisations_salariales': {'montant_md': 5.0}}
    _s, avec = _impacts(mesures)
    with monkeypatch.context() as mp:
        mp.setattr(FM, 'TAUX_RETOUR_IR_COTISATIONS_SALARIALES', 0.0, raising=False)
        _s, sans = _impacts(mesures)
    csg_avec = [imp['csg'] for _y, _g, imp in avec if imp.get('csg')]
    csg_sans = [imp['csg'] for _y, _g, imp in sans if imp.get('csg')]
    assert csg_avec and [b['recettes'] for b in csg_avec] == [b['recettes'] for b in csg_sans]
    assert [b['menages'] for b in csg_avec] == [b['menages'] for b in csg_sans]
    cot_avec = [imp['cotisations_salariales']['recettes'] for _y, _g, imp in avec if imp.get('cotisations_salariales')]
    cot_sans = [imp['cotisations_salariales']['recettes'] for _y, _g, imp in sans if imp.get('cotisations_salariales')]
    assert cot_avec != cot_sans, 'non-vacuité : le retour des cotisations doit mordre'


def test_le_gini_reste_celui_du_montant_brut():
    """L'effet sur le Gini, ponctuel, est celui du montant rendu aux salariés (brut), sans le retour d'impôt."""
    _s, vus = _impacts({'cotisations_salariales': {'montant_md': 15.0}})
    ginis = [imp['cotisations_salariales'].get('gini', 0.0) for _y, _g, imp in vus if imp.get('cotisations_salariales')]
    assert ginis[0] == pytest.approx(C.GINI_COTIS_SAL_PAR_MD * 15.0, rel=1e-15)
    assert all(g == 0.0 for g in ginis[1:])
