"""Borne d'inflation [−0,3 % ; 3 %] : un avis quand elle mord (lot de corrections sourcées de la nuit du 25 au 26/11/2026 ; constat M3
de la contre-vérification B du 26/11/2026).

La borne reste un réglage technique (aucune source ne la fonde ni ne la retire) ; elle écrêtait l'inflation de l'année en
silence, alors que la croissance hors de son domaine pose un avis (« filet de croissance », même forme). Désormais,
l'année où la borne mord, ``report.warnings`` porte un avis « borne d'inflation […] atteinte : <année> (<calculée> %
calculés, <retenue> % retenus) ; … », comme celui du filet de croissance. Le calcul ne change pas : ``valid`` reste vrai
(un avis informe, il n'invalide pas), et toutes les sorties sont identiques au bit à ce que rendait le moteur avant
l'avis (preuve sur les dix scénarios et le budget voté dans le dossier du lot de nuit).

Cas d'essai, contrat du site (début 2028), mesurés le 26/11/2026 :
- borne basse : budget voté + gel des pensions et des prestations + rabot uniforme de 10 % + 500 000 postes en moins +
  dotation aux collectivités et budget de l'éducation au bas de leur domaine ;
- borne haute : budget voté + cotisations patronales à 17 % + 50 Md€ d'investissement vert par an ;
- les cas du rapport B, quand le fichier des scénarios est là (``BUDGETLAB_SCENARIOS_JSON``, ou celui du site) : un
  programme à fortes économies (``lr_2027``) plus un rabot uniforme de 7 % et de 10 % ; un programme de dépense
  (``lfi_2027``) avec des cotisations patronales à 17 % (plafond de 3 %).
"""
import copy
import json
import math
import os
import re
from pathlib import Path

import pytest

from budget_simulator.simulator import BudgetSimulatorV45

BORNES = (-0.003, 0.030)
BUDGET_VOTE = {'retraites': {'age_suit_la_loi': 1}}
AUSTERITE = {'retraites': {'age_suit_la_loi': 1, 'indexation': 0.0},
             'prestations_indexation': {'taux_indexation': 0.0},
             'rabot_uniforme': {'taux_reduction': 0.10},
             'fonction_publique': {'effectifs': -500000},
             'collectivites': {'dotation': 95.0}, 'education': {'budget': 60.0}}
RELANCE = {'retraites': {'age_suit_la_loi': 1}, 'cotisations_patronales': {'taux': 0.17},
           'transition_ecologique': {'investissement': 50.0}}
MOTIF = re.compile(r"^Avis — borne d'inflation \[−0,30 % ; 3,00 %\] atteinte : (.+) — réglage technique du moteur, "
                   r"sans source ; inflation écrêtée, résultats à lire avec prudence$")
ANNEE = re.compile(r"(\d{4}) \((−?\d+,\d\d) % calculés, (−?\d+,\d\d) % retenus\)")


def _nombre(texte):
    return float(texte.replace(',', '.').replace('−', '-'))


def _simuler(mesures, profils=None):
    """Simulation au contrat du site, avec l'inflation de chaque année telle que ``calculate_inflation`` la rend
    (oracle indépendant de l'avis : la valeur retenue, bornée). Le bloc « hors de l'effet propre » du budget tourne
    aussi ce calcul sur une copie de l'état, jetée ensuite : la dernière valeur de chaque année est celle de la passe
    réelle. Seul le simulateur de la requête est lu : la simulation de référence de la recherche publique (une autre
    instance, lancée quand un programme déplace le stock de recherche) tourne le même calcul pour son propre compte."""
    kw = dict(periods=10, mesures=copy.deepcopy(mesures), annee_debut=2028)
    if profils:
        kw['profils'] = copy.deepcopy(profils)
    sim = BudgetSimulatorV45(**kw)
    vraie = BudgetSimulatorV45.calculate_inflation
    retenue = {}

    def espion(self, year, state):
        valeur = vraie(self, year, state)
        if self is sim:
            retenue[self.annee_base + year] = float(valeur)
        return valeur
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(BudgetSimulatorV45, 'calculate_inflation', espion)
        df, _, rapport = sim.simulate()
    return df, rapport, retenue


def _avis(rapport):
    return [w for w in rapport['warnings'] if "borne d'inflation" in w]


def _annees_de_l_avis(avis):
    m = MOTIF.match(avis)
    assert m, avis
    return {int(a): (_nombre(c), _nombre(r)) for a, c, r in ANNEE.findall(m.group(1))}


def _verifier(rapport, retenue, sens):
    """L'avis existe, une fois ; il nomme exactement les années où la valeur retenue est sur la borne ; chaque année
    nommée a une valeur calculée au-delà de la borne et une valeur retenue égale à la borne ; ``valid`` reste vrai."""
    avis = _avis(rapport)
    assert len(avis) == 1, rapport['warnings']
    annees = _annees_de_l_avis(avis[0])
    sur_la_borne = {a for a, v in retenue.items() if math.isclose(v, BORNES[0 if sens < 0 else 1], abs_tol=1e-15)}
    assert set(annees) == sur_la_borne and annees, (annees, retenue)
    borne = 100 * BORNES[0 if sens < 0 else 1]
    for annee, (calculee, ecrite) in annees.items():
        assert ecrite == pytest.approx(borne, abs=1e-9), (annee, calculee, ecrite)
        assert (calculee < borne) if sens < 0 else (calculee > borne), (annee, calculee, ecrite)
    assert all(BORNES[0] < v < BORNES[1] for a, v in retenue.items() if a not in annees), retenue
    assert rapport['valid'] is True
    return annees


@pytest.mark.parametrize('mesures, sens', [(AUSTERITE, -1), (RELANCE, +1)], ids=['borne_basse', 'borne_haute'])
def test_un_avis_l_annee_ou_la_borne_mord(mesures, sens):
    _, rapport, retenue = _simuler(mesures)
    _verifier(rapport, retenue, sens)


def test_la_premiere_annee_ecretee_porte_la_valeur_calculee_sans_borne():
    """Contre-épreuve : la valeur « calculée » de la première année écrêtée est celle que rend le moteur quand la
    borne est levée (même trajectoire jusque-là ; ensuite, les deux trajectoires divergent)."""
    _, rapport, retenue = _simuler(AUSTERITE)
    annees = _annees_de_l_avis(_avis(rapport)[0])
    premiere = min(annees)
    import budget_simulator.engine.inflation as module
    vrai_np = module.np

    class _SansBorne:
        def __getattr__(self, nom):
            return getattr(vrai_np, nom)

        @staticmethod
        def clip(x, bas, haut):
            return x if (bas, haut) == BORNES else vrai_np.clip(x, bas, haut)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(module, 'np', _SansBorne())
        _, _, libre = _simuler(AUSTERITE)
    assert round(100 * libre[premiere], 2) == pytest.approx(annees[premiere][0], abs=1e-9), (libre, annees)


def test_le_budget_vote_ne_recoit_aucun_avis_de_borne():
    _, rapport, retenue = _simuler(BUDGET_VOTE)
    assert not _avis(rapport), rapport['warnings']
    assert all(BORNES[0] < v < BORNES[1] for v in retenue.values()), retenue


def _scenarios():
    racine = Path(__file__).resolve().parent.parent
    env = (os.environ.get('BUDGETLAB_SCENARIOS_JSON') or '').strip()
    for chemin in ([Path(env)] if env else []) + [racine / '..' / '..' / 'frontend-react' / 'src' / 'data' /
                                                  'scenarios.json']:
        if chemin.exists():
            return json.loads(chemin.read_text(encoding='utf-8'))
    return None


@pytest.mark.parametrize('sid, levier, param, valeur, sens', [
    ('lr_2027', 'rabot_uniforme', 'taux_reduction', 0.07, -1),
    ('lr_2027', 'rabot_uniforme', 'taux_reduction', 0.10, -1),
    ('lfi_2027', 'cotisations_patronales', 'taux', 0.17, +1),
], ids=['lr_rabot_7', 'lr_rabot_10', 'lfi_cotisations_17'])
def test_les_cas_du_rapport_b(sid, levier, param, valeur, sens):
    scenarios = _scenarios()
    if scenarios is None or sid not in scenarios:
        pytest.skip("fichier des scénarios introuvable (moteur seul)")
    sc = scenarios[sid]
    mesures = copy.deepcopy(sc['apiMeasures'])
    mesures.setdefault(levier, {})[param] = valeur
    _, rapport, retenue = _simuler(mesures, sc.get('profils'))
    _verifier(rapport, retenue, sens)


def test_les_dix_scenarios_ne_recoivent_aucun_avis_de_borne():
    scenarios = _scenarios()
    if scenarios is None:
        pytest.skip("fichier des scénarios introuvable (moteur seul)")
    for sid, sc in scenarios.items():
        if 'apiMeasures' not in sc:
            continue
        _, rapport, _ = _simuler(sc['apiMeasures'], sc.get('profils'))
        assert not _avis(rapport), (sid, rapport['warnings'])
