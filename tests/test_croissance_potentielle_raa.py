"""Croissance potentielle : le tendanciel suit la prévision année par année (arbitrage du mainteneur du 23/11/2026, au
soir, sujet 9).

Source : mission Jaravel/Ragot/Tavernier/Valla (07/2026), dépôt parent,
docs/plans/suite-backlog-2026-11/sources-rythmes-base/pdf/mission.txt, l. 389-394 : « la prévision de croissance
potentielle du rapport annuel d'avancement (RAA) pour 2026 est de 1,2 % en 2027 et 2028, puis 1,0 % à partir de 2029
[…] La mission juge plausible ce scénario » ; l. 1169-1170 : « en prolongeant au-delà de 2029 les hypothèses du RAA ».
Le moteur appliquait la moyenne 2027-2030, 1,1 %, à plat. Désormais : 1,2 % en 2027 et 2028, 1,0 % dès 2029 et au-delà.
2026 et avant : la source est muette ; le moteur garde 1,1 % (le tendanciel d'entrée, publié pour 2025 et consommé en
2026). L'hystérèse joue comme avant, ses bornes (−0,4 / +0,1 point) suivant le profil.
"""
import pytest

from budget_simulator import constants as C
from budget_simulator.simulator import BudgetSimulatorV45

PROFIL = {2025: 0.011, 2026: 0.011, 2027: 0.012, 2028: 0.012, **{a: 0.010 for a in range(2029, 2041)}}


def test_le_profil_de_la_prevision():
    assert C.CROISSANCE_POTENTIELLE_RAA_2026 == {2027: 0.012, 2028: 0.012, 2029: 0.010}
    assert C.CROISSANCE_POTENTIELLE == 0.011
    for annee, valeur in PROFIL.items():
        assert C.croissance_potentielle_de_l_annee(annee) == pytest.approx(valeur, abs=1e-15), annee


@pytest.fixture(scope='module')
def pleine_precision():
    import budget_simulator.engine.orchestrator as orch
    mp = pytest.MonkeyPatch()
    mp.setattr(orch, 'round', lambda x, n=None: float(x), raising=False)
    yield
    mp.undo()


@pytest.mark.parametrize('annee_debut', [2028, 2031, None], ids=['cadre_2028', 'cadre_2031', 'historique'])
def test_le_tendanciel_consomme_suit_le_profil(pleine_precision, annee_debut):
    """Programme vide (budget voté en mode cadre, statu quo en historique), quinze ans : le tendanciel publié de chaque
    année (celui qu'elle consomme) est celui de la prévision, à 1e-12 point ; aucune hystérèse ne joue."""
    kw = {} if annee_debut is None else {'annee_debut': annee_debut}
    _, detail, _ = BudgetSimulatorV45(periods=15, mesures={}, **kw).simulate()
    for annee, r in detail.set_index('Année').iterrows():
        assert r['Croissance_Potentielle %'] == pytest.approx(100 * PROFIL[annee], abs=1e-12), annee


def test_les_bornes_de_l_hysteresis_suivent_le_profil(pleine_precision):
    """Consolidation sévère (hystérèse négative active) : le tendanciel de chaque année reste dans [profil − 0,4 ;
    profil + 0,1] point, et passe sous le profil (non-vacuité)."""
    mesures = {'depenses_publiques': {'credits_etat': -60.0, 'ondam': -10.0},
               'prestations_menages': {'solidarite': -30.0, 'pensions': -20.0}}
    _, detail, _ = BudgetSimulatorV45(periods=15, mesures=mesures).simulate()
    t = detail.set_index('Année')['Croissance_Potentielle %']
    for annee, v in t.items():
        assert 100 * (PROFIL[annee] - C.HYSTERESE_POTENTIEL_MARGE_BASSE) - 1e-12 <= v, annee
        assert v <= 100 * (PROFIL[annee] + C.HYSTERESE_POTENTIEL_MARGE_HAUTE) + 1e-12, annee
    assert any(v < 100 * PROFIL[a] - 1e-6 for a, v in t.items()), dict(t)
