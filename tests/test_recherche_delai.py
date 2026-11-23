"""Recherche publique : la productivité suit la dépense de 6,5 ans (arbitrage du mainteneur du 23/11/2026, au soir).

Jones et Summers, « A Calculation of the Social Returns to Innovation », NBER WP 27863 (2020), p. 13-14 : « A simple
approach to potential delays assumes that R&D investments borne today increase productivity permanently starting D
years in the future » ; « Aggregating across the different types of research, a middle-of-the-road delay estimate may
be 6.5 years, and a conservative estimate would be 10 years ». Le moteur consomme le stock de fin d'année t dans la
productivité de l'année t + 1 : pour que la productivité commence 6,5 ans après la dépense, la dépense d'une année
entre au stock pour moitié 5 ans après, pour moitié 6 ans après (entrée_t = 0,5 × Δ_{t−5} + 0,5 × Δ_{t−6}). Le reste
de la règle ne change pas (élasticité 0,06, stock et dépréciation de l'Insee, stock de base sur le PIB de référence).

Contrat verrouillé ici, en simulation complète : un seul délai nommé ; l'inventaire suit exactement l'entrée décalée ;
une dépense d'une seule année agit 6 et 7 ans plus tard puis s'efface au rythme de la dépréciation ; une coupe est
décalée de la même façon qu'une hausse ; la simulation de référence n'est lancée que si le stock bouge dans l'horizon.
"""
import math
from pathlib import Path

import pytest

from budget_simulator import constants as C
from budget_simulator.simulator import BudgetSimulatorV45

CLE = 'recherche_publique'
# La décision, écrite ici en clair (le code, lui, la déduit de la constante) : moitié 5 ans, moitié 6 ans.
ENTREE = ((5, 0.5), (6, 0.5))


class _Releve(BudgetSimulatorV45):
    """Relève, à chaque clôture d'année, l'écart de dépense lu, le stock ajouté et la contribution du canal ; et l'offre
    structurelle consommée par chaque année (photographie du potentiel), pour cette simulation seulement (pas pour la
    simulation de référence, qui est une autre instance)."""

    def _contribution_du_stock(self, key, cfg, delta, annee):
        contribution = super()._contribution_du_stock(key, cfg, delta, annee)
        if key == CLE:
            self.__dict__.setdefault('_canal', []).append(
                (annee, delta, self._supply_stock.get(CLE, 0.0), contribution))
        return contribution

    def potentiel_de_l_annee(self):
        photo = super().potentiel_de_l_annee()
        self.__dict__.setdefault('_consomme', []).append(photo.offre_structurelle)
        return photo


def _simuler(mesures, annee_debut=None, periods=10, profils=None):
    kw = {} if annee_debut is None else {'annee_debut': annee_debut}
    if profils:
        kw['profils'] = profils
    sim = _Releve(periods=periods, mesures=mesures, **kw)
    sim.simulate()
    return sim


def test_un_seul_delai_nomme_dont_le_canal_deduit_son_entree_au_stock():
    """6,5 ans entre la dépense et la productivité ; le canal en déduit son décalage d'entrée au stock (un an de moins :
    le stock de fin d'année t sert la productivité de t + 1)."""
    assert C.DELAI_EFFET_RD_PUBLIQUE_ANNEES == 6.5
    assert BudgetSimulatorV45.SUPPLY_EFFECTS[CLE]['delay'] == C.DELAI_EFFET_RD_PUBLIQUE_ANNEES - 1


@pytest.mark.parametrize('budget', [0.0, 4.0, 20.0, 37.0])
@pytest.mark.parametrize('annee_debut', [2028, None], ids=['cadre_2028', 'historique'])
def test_l_inventaire_recoit_la_depense_pour_moitie_5_ans_et_6_ans_apres(budget, annee_debut):
    sim = _simuler({CLE: {'budget': budget}}, annee_debut, periods=15)
    canal = sim.__dict__['_canal']
    assert [a for a, *_ in canal] == list(range(2026, 2041))
    deltas = [d for _, d, _, _ in canal]
    stock, delta_ = 0.0, C.DEPRECIATION_RD_PUBLIQUE
    for i, (annee, _d, a, _c) in enumerate(canal):
        entree = sum(w * (deltas[i - k] if i >= k else 0.0) for k, w in ENTREE)
        stock = (1 - delta_) * stock + entree
        assert a == pytest.approx(stock, rel=1e-13, abs=1e-13), (annee, a, stock)
    premiere = min(a for a, d, *_ in canal if d != 0.0)
    assert all(s == 0.0 and c == 0.0 for a, _d, s, c in canal if a < premiere + 5)
    assert all(s != 0.0 for a, _d, s, _c in canal if a >= premiere + 5)


def test_une_depense_d_une_seule_annee_agit_6_ans_et_demi_plus_tard_puis_s_efface():
    """10 Md€ de plus en 2028 seulement (calendrier « annee » : la valeur du programme l'année choisie, la référence
    les autres ; « valeurs » remet la valeur du programme après sa dernière année). Stock : moitié en 2033, moitié en
    2034, puis × (1 − δ) chaque année ; productivité (offre consommée) nulle jusqu'en 2033, relevée en 2034 et 2035
    (6 et 7 ans après la dépense : 6,5 en moyenne), puis qui recule."""
    sim = _simuler({CLE: {'budget': 20.0}}, 2028, periods=15,
                   profils={f'{CLE}.budget': {'forme': 'annee', 'annee': 2028}})
    canal = {a: (d, s, c) for a, d, s, c in sim.__dict__['_canal']}
    assert [a for a in canal if canal[a][0] != 0.0] == [2028]
    delta_ = C.DEPRECIATION_RD_PUBLIQUE
    assert all(canal[a][1] == 0.0 for a in range(2026, 2033))
    assert canal[2033][1] == pytest.approx(5.0, abs=1e-12)
    assert canal[2034][1] == pytest.approx((1 - delta_) * 5.0 + 5.0, abs=1e-12)
    for a in range(2035, 2041):
        assert canal[a][1] == pytest.approx((1 - delta_) * canal[a - 1][1], rel=1e-13)
    assert canal[2033][2] > 0 and canal[2034][2] > 0
    assert all(canal[a][2] < 0 for a in range(2035, 2041))
    consomme = dict(zip(range(2025, 2041), sim.__dict__['_consomme']))
    assert all(consomme[a] == 0.0 for a in range(2025, 2034)), consomme
    assert consomme[2034] > 0 and consomme[2035] > 0 and consomme[2036] < 0


@pytest.mark.parametrize('annee_debut', [2028, None], ids=['cadre_2028', 'historique'])
def test_une_coupe_est_decalee_comme_une_hausse(annee_debut):
    """Budget 0 (coupe de 10 Md€) et 20 (hausse de 10) : stocks exactement opposés chaque année, nuls les cinq
    premières années du programme, non nuls ensuite."""
    hausse = _simuler({CLE: {'budget': 20.0}}, annee_debut, periods=15).__dict__['_canal']
    coupe = _simuler({CLE: {'budget': 0.0}}, annee_debut, periods=15).__dict__['_canal']
    assert [s for _, _, s, _ in coupe] == [-s for _, _, s, _ in hausse]
    debut = annee_debut or C.POLICY_START_YEAR
    assert all(s == 0.0 for a, _, s, _ in hausse if a < debut + 5)
    assert all(s > 0.0 for a, _, s, _ in hausse if a >= debut + 5)


@pytest.mark.parametrize('mesures,annee_debut,periods,appels', [
    ({}, 2028, 10, 0),
    ({'transition_ecologique': {'investissement': 30.0}}, 2028, 10, 0),
    ({CLE: {'budget': 20.0}}, 2028, 10, 1),
    ({CLE: {'budget': 20.0}}, None, 10, 1),
    ({CLE: {'budget': 20.0}}, 2031, 10, 0),   # le stock ne bouge qu'en 2036, après l'horizon
    ({CLE: {'budget': 20.0}}, 2031, 15, 1),
], ids=['budget_vote', 'sans_recherche', 'cadre_2028', 'historique', 'cadre_2031_10_ans', 'cadre_2031_15_ans'])
def test_la_reference_n_est_simulee_que_si_le_stock_bouge(monkeypatch, mesures, annee_debut, periods, appels):
    compte = []
    origine = BudgetSimulatorV45._simuler_le_pib_de_reference

    def espion(self):
        compte.append(self)
        return origine(self)
    monkeypatch.setattr(BudgetSimulatorV45, '_simuler_le_pib_de_reference', espion)
    kw = {} if annee_debut is None else {'annee_debut': annee_debut}
    BudgetSimulatorV45(periods=periods, mesures=mesures, **kw).simulate()
    assert len(compte) == appels


@pytest.mark.parametrize('periods', [5, 15])
@pytest.mark.parametrize('annee_debut', [2028, None], ids=['cadre_2028', 'historique'])
def test_horizons_courts_et_longs_sans_erreur(periods, annee_debut, caplog):
    with caplog.at_level('ERROR'):
        sim = _simuler({CLE: {'budget': 37.0}}, annee_debut, periods=periods)
    assert len(sim.__dict__['_canal']) == periods
    assert not [r for r in caplog.records if r.levelname == 'ERROR'], caplog.records
    if periods == 15:
        assert math.isfinite(sim.__dict__['_canal'][-1][3]) and sim.__dict__['_canal'][-1][2] > 0


def test_la_citation_de_fieldhouse_et_mertens_2025_est_entiere():
    """Correction D3 de la réfutation : « not necessarily realistic » (NBER WP 33780, 2025, p. 15) ne se cite pas
    sans la phrase qui suit dans la même page, « That said, Appendix Figure E.1 of Fieldhouse and Mertens (2024) shows
    that the Cobb-Douglas functional form seems reasonable in this context » : coupée, elle ferait dire aux auteurs
    l'inverse de leur conclusion. Chaque occurrence dans le code est suivie de la seconde moitié."""
    import re
    racine = Path(__file__).resolve().parent.parent
    for fichier in ('budget_simulator/constants.py', 'budget_simulator/engine/growth.py'):
        texte = ' '.join(re.sub(r'^\s*#\s?', '', ligne) for ligne in
                         (racine / fichier).read_text(encoding='utf-8').splitlines())
        texte = ' '.join(texte.split())
        for m in re.finditer('not necessarily realistic', texte):
            suite = texte[m.end():m.end() + 300]
            assert 'Appendix Figure E.1 of Fieldhouse and Mertens (2024)' in suite, (fichier, suite)
            assert 'seems reasonable in this context' in suite, (fichier, suite)


def test_la_limite_du_delai_dit_ce_que_vaut_le_chiffre():
    """D4 (arbitrage du mainteneur du 23/11/2026) : 6,5 ans est gardé, et le commentaire du délai dit exactement ce
    qu'est ce chiffre : la moyenne pondérée de toute la R&D américaine (Jones & Summers, note 9), 20 ans pour la
    recherche fondamentale, et la part de la recherche fondamentale dans la R&D des administrations françaises."""
    import re
    texte = ' '.join(re.sub(r'^\s*#\s?', '', ligne) for ligne in
                     (Path(__file__).resolve().parent.parent / 'budget_simulator' / 'constants.py')
                     .read_text(encoding='utf-8').splitlines())
    texte = ' '.join(texte.split())
    for extrait in ('62.5% of recent U.S. R&D spending represents product development',
                    'and 20-year delay for basic R&D, the average delay',
                    'would be 6.5 years',
                    'For basic research, the delays are naturally longer',
                    'Le secteur des administrations consacre 51 % de sa DIRD à la recherche fondamentale'):
        assert extrait in texte, extrait
