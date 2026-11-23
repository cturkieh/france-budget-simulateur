"""Effort de santé voté figé (décision du 22/11/2026, arbitrage du mainteneur ; règle « la base porte ce qui
est voté, pour la durée votée »).

Règle : l'effort de santé du droit en vigueur (``data/droit_en_vigueur.json``, ``mesures.sante`` : curseurs
hôpital, ambulatoire, prévention-organisation) est figé au niveau de la PREMIÈRE année de l'horloge du levier
(phasages 0,50 administratif / 0,20 structurel) : il ne monte plus en charge. Pour chaque curseur, la part
jusqu'au niveau du droit, min(e, e_droit), garde ces phasages pour toujours ; la part au-dessus garde la montée
en charge (structurel 20 / 40 / 60 / 80 / 100 %, administratif 50 / 80 / 100 %). Franchises, participations et
budget de prévention : inchangés. Avant la première année de l'horloge et pendant celle-ci : inchangé. Même
règle en mode historique et en mode cadre (chaque monde de la composition des horloges l'applique).

Le niveau du droit est LU dans le fichier, jamais recopié : un droit modifié déplace la part figée.

Limite déclarée : le montant figé est celui que le moteur calcule la première année de l'horloge, pas un
montant lu dans la loi de financement de la sécurité sociale pour 2026.

La formule de référence de ce fichier (``_avant``) est celle du levier AVANT la décision (tout l'effort monte
en charge), écrite ici indépendamment du handler : le contrôle de recomposition (droit à 0 → formule d'avant,
au bit, à chaque appel de vraies simulations) et l'égalité avec la règle (droit livré → part figée + part
montante, au bit) se lisent contre elle.
"""
import copy
import json
from contextlib import contextmanager

import pytest

import budget_simulator.engine.cadre as cadre
from budget_simulator.simulator import BudgetSimulatorV45

from cadre_harness import DROIT, DROIT_REAJUSTE, impacts_par_annee, programme_sur_droit, simuler

CLES = ('effort_hopital', 'effort_ambu', 'effort_prev_org')
DEBUT = 2028
ANNEES = range(2024, 2037)                      # années écoulées sur l'horloge 2026 : −2 à +10
PIB, INFLATION, CHOMAGE = 3000.0, 0.017, 0.073


def _droit_livre():
    """Efforts (fraction) du droit en vigueur ACTIF, lus dans le fichier."""
    sante = cadre.charger_droit_en_vigueur().mesures['sante']
    return tuple(sante[k] / 100 for k in CLES)


# ------------------------------------------------------------------------------- formule de référence (test)
def _phasages(ecoulees):
    """(administratif, structurel) du levier selon les années écoulées sur son horloge (avant la décision)."""
    if ecoulees < 0:
        return 0, 0
    return {0: 0.50, 1: 0.80}.get(ecoulees, 1.00), {0: 0.20, 1: 0.40, 2: 0.60, 3: 0.80}.get(ecoulees, 1.00)


def _avant(eh, ea, ep, ecoulees):
    """Économies des trois leviers AVANT la décision : potentiels 13 / 10 / 7 Md€, tout l'effort monte."""
    pa, ps = _phasages(ecoulees)
    return (-13.0 * eh * ps, -10.0 * ea * (0.70 * ps + 0.30 * pa), -7.0 * ep * (0.80 * pa + 0.20 * ps))


def _attendu(efforts, droit, ecoulees):
    """Règle : part jusqu'au droit figée aux phasages de l'année 0, part au-dessus à ceux de l'année."""
    if ecoulees <= 0:
        return _avant(*efforts, ecoulees)
    vote = [min(e, d) for e, d in zip(efforts, droit)]
    dessus = [e - v for e, v in zip(efforts, vote)]
    return tuple(f + m for f, m in zip(_avant(*vote, 0), _avant(*dessus, ecoulees)))


def _composantes(impacts):
    return impacts['hopital'], impacts['ambulatoire'], impacts['prevention_organisation']


def _efforts(params):
    return tuple(params.get(k, 0) / 100 for k in CLES)


def _handler(params, annee):
    """Handler appelé hors simulation : horloge du levier = 2026 (mode historique)."""
    sim = BudgetSimulatorV45(periods=1, mesures={})
    return sim._apply_sante({}, dict(params), annee, PIB, INFLATION, CHOMAGE)


@contextmanager
def _droit_sante(tmp_path, efforts):
    """Le droit en vigueur livré, dont les curseurs santé ``efforts`` sont remplacés, le temps du bloc : fichier
    temporaire validé par le moteur (même mécanisme que ``cadre_harness.droit_sans_valeurs_datees``)."""
    contenu = json.loads(cadre.DROIT_EN_VIGUEUR_PATH.read_text(encoding='utf-8'))
    contenu['mesures']['sante'].update(efforts)
    chemin = tmp_path / 'droit_en_vigueur.json'
    chemin.write_text(json.dumps(contenu, ensure_ascii=False), encoding='utf-8')
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(cadre, 'DROIT_EN_VIGUEUR_PATH', chemin)
        cadre.vider_caches()
        try:
            yield
        finally:
            cadre.vider_caches()


# ------------------------------------------------------------------------------------------- handler seul
def test_budget_vote_economies_figees_des_la_premiere_annee():
    """Droit en vigueur (15 / 20 / 10 au 23/11/2026) : l'économie de la première année de l'horloge (2026) se
    garde telle quelle chaque année ; elle ne monte plus jusqu'en 2030."""
    params = cadre.charger_droit_en_vigueur().mesures['sante']
    premiere = _composantes(_handler(params, 2026)[2])
    assert premiere == _avant(*_droit_livre(), 0)
    assert sum(premiere) < 0
    for an in range(2027, 2037):
        assert _composantes(_handler(params, an)[2]) == premiere, an


@pytest.mark.parametrize('ecart', [(15, 15, 15), (85, 80, 90), (0.5, 0, 0)])
def test_programme_au_dessus_du_droit_la_part_au_dessus_monte(ecart):
    params = {k: DROIT['sante'][k] + d for k, d in zip(CLES, ecart)}
    for an in ANNEES:
        imp = _handler(params, an)[2]
        assert _composantes(imp) == _attendu(_efforts(params), _droit_livre(), an - 2026), an
    hopital = {an: _handler(params, an)[2]['hopital'] for an in range(2026, 2032)}
    assert hopital[2026] > hopital[2027] > hopital[2028] > hopital[2029] > hopital[2030] == hopital[2031]


@pytest.mark.parametrize('efforts', [(0, 0, 0), (5, 10, 0), (7.5, 19.5, 9.9), (15, 0, 10)])
def test_programme_sous_le_droit_fige_a_son_niveau(efforts):
    params = dict(zip(CLES, efforts))
    premiere = _avant(*_efforts(params), 0)
    for an in range(2027, 2037):
        assert _composantes(_handler(params, an)[2]) == premiere, an
    for an in range(2024, 2027):
        assert _composantes(_handler(params, an)[2]) == _avant(*_efforts(params), an - 2026), an


def test_curseurs_a_zero_aucune_economie():
    for an in ANNEES:
        dep, rec, imp = _handler({k: 0 for k in CLES}, an)
        assert _composantes(imp) == (0.0, 0.0, 0.0) and dep == 0.0 and rec == 0, an


def test_franchises_et_prevention_inchangees(tmp_path):
    """Franchises et budget de prévention ne dépendent pas du niveau voté de l'effort."""
    params = dict(DROIT['sante'], franchise_participation_taux=150, prevention_budget=9.0)
    avec = [_handler(params, an) for an in ANNEES]
    with _droit_sante(tmp_path, {k: 0 for k in CLES}):
        sans = [_handler(params, an) for an in ANNEES]
    for an, (_, _, a), (_, _, b) in zip(ANNEES, avec, sans):
        for cle in ('franchise_forfaits', 'prevention_budget', 'menages'):
            assert a[cle] == b[cle], (an, cle)
    assert avec[0][2]['franchise_forfaits'] < 0 and avec[-1][2]['prevention_budget'] > 0


def test_le_niveau_du_droit_est_lu_dans_le_fichier(tmp_path):
    """Droit santé remplacé dans le fichier (30 / 0 / 5) : la part figée suit le fichier, aucun niveau recopié."""
    params = dict(DROIT['sante'])
    with _droit_sante(tmp_path, {'effort_hopital': 30, 'effort_ambu': 0, 'effort_prev_org': 5}):
        droit = _droit_livre()
        assert droit == (0.30, 0.0, 0.05)
        for an in ANNEES:
            assert _composantes(_handler(params, an)[2]) == _attendu(_efforts(params), droit, an - 2026), an


def test_l_effort_de_sante_du_droit_n_est_pas_date():
    """Garde : la règle lit le niveau NON daté du droit (``mesures.sante``). Le jour où le fichier datera ces
    curseurs (``valeurs_datees``), la règle doit être relue (quel niveau figer ?) avant de lever cette garde."""
    datees = cadre.charger_droit_en_vigueur().valeurs_datees
    assert not set(datees.get('sante', {})) & set(CLES), datees.get('sante')


# ------------------------------------------------------------------- vraies simulations, deux modes
class _Enregistre(BudgetSimulatorV45):
    """Garde chaque appel du handler santé (paramètres, année, années écoulées sur l'horloge, sortie)."""

    def _apply_sante(self, measure, params, year, gdp, inflation, unemployment):
        sortie = super()._apply_sante(measure, params, year, gdp, inflation, unemployment)
        self.__dict__.setdefault('_appels', []).append(
            (copy.deepcopy(params), year, year - self._origine('sante'), sortie))
        return sortie


SOUS_LE_DROIT = {'effort_hopital': 5, 'effort_ambu': 10, 'effort_prev_org': 0}
AU_DESSUS = {'effort_hopital': 30, 'effort_ambu': 20, 'effort_prev_org': 10,
             'franchise_participation_taux': 150, 'prevention_budget': 9.0}


def _appels_de_vraies_simulations():
    """Appels du handler dans six simulations : budget voté, programme au-dessus du droit, programme sous le droit,
    chacun en mode historique et en mode cadre (début 2028)."""
    cas = [({'sante': copy.deepcopy(DROIT['sante'])}, {}),
           ({'sante': AU_DESSUS}, {}),
           ({'sante': SOUS_LE_DROIT}, {}),
           (programme_sur_droit(), {'annee_debut': DEBUT}),
           (programme_sur_droit(sante=dict(DROIT_REAJUSTE['sante'], **AU_DESSUS)), {'annee_debut': DEBUT}),
           (programme_sur_droit(sante=dict(DROIT_REAJUSTE['sante'], **SOUS_LE_DROIT)), {'annee_debut': DEBUT})]
    appels = []
    for mesures, kw in cas:
        de_la_simulation = simuler(mesures, classe=_Enregistre, **kw)[3].__dict__['_appels']
        assert {an for _, an, _, _ in de_la_simulation} >= set(range(2026, 2036)), kw
        appels += de_la_simulation
    return appels


def _verifier_appels(appels, droit):
    for params, an, ecoulees, (dep, rec, imp) in appels:
        e = _efforts(params)
        assert _composantes(imp) == _attendu(e, droit, ecoulees), (params, an, ecoulees)
        assert dep == imp['depenses'] == (imp['hopital'] + imp['ambulatoire'] + imp['prevention_organisation']
                                          + imp['franchise_forfaits'] + imp['prevention_budget']), (an, ecoulees)
        assert rec == 0


def test_recomposition_au_bit_quand_le_droit_est_a_zero(tmp_path):
    """Contrôle (d) du banc d'ensemble B18 refait : droit santé à 0 → part figée nulle et part montante = tout
    l'effort : chaque appel du handler, dans de vraies simulations des deux modes, redonne AU BIT la formule
    d'avant la décision."""
    with _droit_sante(tmp_path, {k: 0 for k in CLES}):
        appels = _appels_de_vraies_simulations()
        assert _droit_livre() == (0.0, 0.0, 0.0)
        _verifier_appels(appels, (0.0, 0.0, 0.0))
        for params, an, ecoulees, (_, _, imp) in appels:
            assert _composantes(imp) == _avant(*_efforts(params), ecoulees), (params, an, ecoulees)
    assert any(ec > 0 for _, _, ec, _ in appels) and any(ec == 0 for _, _, ec, _ in appels)


def test_regle_au_bit_a_chaque_appel_de_vraies_simulations():
    """Droit livré : chaque appel = part figée + part montante, au bit ; les deux branches (au-dessus et sous le
    droit) et les deux côtés de l'horloge (première année, années suivantes) sont couverts."""
    appels = _appels_de_vraies_simulations()
    droit = _droit_livre()
    _verifier_appels(appels, droit)
    suivantes = [(_efforts(p), ec) for p, _, ec, _ in appels if ec > 0]
    assert any(any(e > d for e, d in zip(ef, droit)) for ef, _ in suivantes)
    assert any(any(e < d for e, d in zip(ef, droit)) for ef, _ in suivantes)
    assert any(ec == 0 for _, _, ec, _ in appels)


def test_regle_en_mode_cadre_comme_en_mode_historique():
    """Budget voté (droit réajusté, début 2028) et droit santé seul en mode historique : économies des trois
    leviers constantes de 2026 à 2035, au niveau de la première année de l'horloge."""
    premiere = _avant(*_droit_livre(), 0)
    for mesures, kw in ((programme_sur_droit(), {'annee_debut': DEBUT}),
                        ({'sante': copy.deepcopy(DROIT['sante'])}, {})):
        imp = impacts_par_annee(simuler(mesures, **kw)[2])
        for an in range(2026, 2036):
            assert _composantes(imp[an]['sante']) == pytest.approx(premiere, rel=1e-12, abs=1e-15), (kw, an)


def test_horloge_d_un_programme_qui_commence_en_2028():
    """Hôpital : droit 15, programme 30, début 2028 : la part votée reste à son niveau de la première année de
    l'horloge 2026 ; seul l'incrément de 15 points suit 20 / 40 / 60 / 80 / 100 % à partir de 2028."""
    d = DROIT['sante']['effort_hopital'] / 100
    sante = dict(DROIT_REAJUSTE['sante'], effort_hopital=30)
    imp = impacts_par_annee(simuler(programme_sur_droit(sante=sante), annee_debut=DEBUT)[2])
    for an in range(DEBUT, 2036):
        attendu = -13.0 * d * 0.20 + -13.0 * (0.30 - d) * _phasages(an - DEBUT)[1]
        assert imp[an]['sante']['hopital'] == pytest.approx(attendu, rel=1e-12), an
