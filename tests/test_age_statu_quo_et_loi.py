"""Âge de la retraite : sans âge posé, 62 ans et 9 mois pour toujours ; « appliquer la loi » est une clé explicite.

Décision du mainteneur du 23/11/2026 : le point de départ est l'âge valable aujourd'hui (62 ans et 9 mois), pas le
calendrier légal ; un programme qui applique la loi le dit (``retraites.age_suit_la_loi``), un programme qui pose un
âge le voit appliqué dès son année de début, comme avant. Le calcul compare toujours l'âge de l'année à l'âge légal de
l'année (``constants.retraites_ref_age_ans``), base comprise : seule la valeur d'un âge absent change.
"""
import math

import pytest

from budget_simulator import _seniors
from budget_simulator.constants import (
    POLICY_START_YEAR,
    RETRAITES_AGE_STATU_QUO_ANS,
    RETRAITES_COEFF_AGE_MD_EUR,
    FUITE_SOCIALE_RESIDUELLE,
    retraites_ref_age_ans,
)
from budget_simulator.engine._param_domain import EntreeInvalide, ParametreIgnore, ValeurInvalide
from budget_simulator.simulator import BudgetSimulatorV45

from cadre_harness import simuler

ANNEES = tuple(range(POLICY_START_YEAR, POLICY_START_YEAR + 20))
DEBUT = 2028
LOI = {'age_suit_la_loi': 1}
CORRIGEE = 'Entrée ou sortie corrigée'


def _impacts(rapport, annee, groupe='retraites'):
    for bloc in rapport['measure_impacts_by_year']:
        if bloc['Année'] == annee:
            return bloc.get(groupe) or {}
    raise AssertionError(f"année {annee} absente des impacts")


def test_statu_quo_constante_unique_egale_a_l_age_legal_d_aujourd_hui():
    """62 ans et 9 mois, l'âge légal de 2026 (génération 1964, loi n° 2025-1403). Si la loi change l'âge de
    départ d'aujourd'hui, ce test rougit : la décision du mainteneur est à reprendre, pas à suivre en silence."""
    assert RETRAITES_AGE_STATU_QUO_ANS == 62.75
    assert RETRAITES_AGE_STATU_QUO_ANS == retraites_ref_age_ans(POLICY_START_YEAR)


@pytest.mark.parametrize('bloc', [{}, {'indexation': 1.0, 'duree_cotisation': 42.5}],
                         ids=['bloc_vide', 'bloc_sans_age'])
@pytest.mark.parametrize('annee', ANNEES)
def test_age_absent_vaut_le_statu_quo_cote_depense(bloc, annee):
    attendu = RETRAITES_AGE_STATU_QUO_ANS - retraites_ref_age_ans(annee)
    assert _seniors.retraites_ecart_age_ans(bloc, annee) == attendu


@pytest.mark.parametrize('bloc', [{}, {'indexation': 1.0}, {'age_depart': None},
                                  {'age_depart': float('nan')}, {'age_depart': float('inf')}],
                         ids=['vide', 'sans_age', 'null', 'nan', 'inf'])
@pytest.mark.parametrize('annee', ANNEES)
def test_age_absent_vaut_le_statu_quo_cote_macro(bloc, annee):
    """Ce que la porte retire (``null``, NaN, ±inf) rend le levier à son défaut : 62,75 aussi côté macro."""
    attendu = RETRAITES_AGE_STATU_QUO_ANS - retraites_ref_age_ans(annee)
    assert _seniors.retraites_ecart_age_ans_moteur({'retraites': bloc}, annee) == attendu


@pytest.mark.parametrize('annee', ANNEES)
def test_cle_loi_ecart_nul_dans_les_deux_lectures(annee):
    assert _seniors.retraites_ecart_age_ans(dict(LOI), annee) == 0.0
    assert _seniors.retraites_ecart_age_ans_moteur({'retraites': dict(LOI)}, annee) == 0.0
    assert _seniors.offre_seniors_niveau_pib({'retraites': dict(LOI)}, annee, DEBUT) == 0.0
    assert _seniors.chomage_seniors_ecart({'retraites': dict(LOI)}, annee, DEBUT) == 0.0


def test_cle_loi_aucun_euro_d_age_dans_le_levier():
    """Avec la clé, le terme d'âge du levier est nul (dépense, publication par levier) ; sans âge, il vaut le gel."""
    sim = BudgetSimulatorV45(mesures={})
    for annee in (2028, 2032, 2035):
        delta, _, impacts = sim._apply_retraites({}, {**LOI, 'indexation': 1.0}, annee, 3000.0, 0.015, 0.075)
        assert delta == 0.0 and impacts['par_levier']['age_depart'] == 0.0


def test_gel_publie_sous_age_depart_et_loi_a_zero():
    """Requête vide (mode cadre) : le terme d'âge du groupe retraites est le coût du gel, publié sous
    ``age_depart`` ; la clé « loi » le ramène à zéro. Plein régime en 2033 (montée en charge de cinq ans depuis
    2028, âge légal à 64 ans) : 1,25 an × 6,0 Md€ × (1 − fuite sociale)."""
    _, _, rapport_vide, _ = simuler({}, annee_debut=DEBUT)
    _, _, rapport_loi, _ = simuler({'retraites': dict(LOI)}, annee_debut=DEBUT)
    plein = -(64.0 - RETRAITES_AGE_STATU_QUO_ANS) * RETRAITES_COEFF_AGE_MD_EUR * (1 - FUITE_SOCIALE_RESIDUELLE)
    vide = _impacts(rapport_vide, 2033)
    assert vide['par_levier']['age_depart'] == pytest.approx(plein, abs=1e-9)
    assert sum(vide['par_levier'].values()) == pytest.approx(vide['recettes'] - vide['depenses'], abs=1e-9)
    for annee in range(DEBUT, 2036):
        assert _impacts(rapport_loi, annee).get('par_levier', {}).get('age_depart', 0.0) == 0.0


def test_les_deux_cles_ensemble_sont_refusees_en_strict():
    with pytest.raises(ExceptionGroup) as excinfo:
        simuler({'retraites': {**LOI, 'age_depart': 64.0}}, periods=3, strict=True, annee_debut=DEBUT)
    erreurs = excinfo.value.exceptions
    assert any(isinstance(e, ParametreIgnore) and isinstance(e, EntreeInvalide) for e in erreurs), erreurs
    assert any('age_suit_la_loi' in str(e) and 'age_depart' in str(e) for e in erreurs), erreurs


def test_les_deux_cles_ensemble_en_tolerant_la_loi_est_retenue_et_signalee():
    df, _, rapport, _ = simuler({'retraites': {**LOI, 'age_depart': 60.0}}, annee_debut=DEBUT)
    df_loi, _, _, _ = simuler({'retraites': dict(LOI)}, annee_debut=DEBUT)
    assert rapport['valid'] is False
    assert [w for w in rapport['warnings'] if w.startswith(CORRIGEE) and 'age_depart' in w]
    assert list(df['Dette/PIB %']) == list(df_loi['Dette/PIB %'])


def test_cle_loi_n_admet_que_la_valeur_un():
    """Une clé de présence : 1 seulement. Strict : 0 est refusé ; tolérant : ramené à 1, et signalé."""
    with pytest.raises(ExceptionGroup) as excinfo:
        simuler({'retraites': {'age_suit_la_loi': 0}}, periods=3, strict=True, annee_debut=DEBUT)
    assert any(isinstance(e, ValeurInvalide) for e in excinfo.value.exceptions), excinfo.value.exceptions
    df, _, rapport, _ = simuler({'retraites': {'age_suit_la_loi': 0}}, annee_debut=DEBUT)
    df_loi, _, _, _ = simuler({'retraites': dict(LOI)}, annee_debut=DEBUT)
    assert rapport['valid'] is False
    assert list(df['Dette/PIB %']) == list(df_loi['Dette/PIB %'])


def test_reference_du_canal_recherche_simule_la_loi():
    """Le stock de base du canal recherche se lit sur une simulation de référence commune à tous les programmes :
    le budget voté, c'est-à-dire la loi (clé posée), et non la requête vide (gel)."""
    sim = BudgetSimulatorV45(periods=10, mesures={'recherche_publique': {'budget': 15}}, annee_debut=DEBUT)
    sim.simulate()
    reference = sim._simuler_le_pib_de_reference()
    loi = BudgetSimulatorV45(periods=10, mesures={'retraites': dict(LOI)}, annee_debut=DEBUT)
    loi.simulate()
    vide = BudgetSimulatorV45(periods=10, mesures={}, annee_debut=DEBUT)
    vide.simulate()
    assert reference == loi._pib_nominal_par_annee
    assert reference != vide._pib_nominal_par_annee


def test_requete_vide_porte_le_gel_et_la_cle_loi_non():
    """Bout en bout : la requête vide chiffre le gel (dette plus haute que la loi dès que l'âge légal dépasse
    62,75), la clé « loi » ne chiffre aucune mesure d'âge."""
    df_vide, _, _, _ = simuler({}, annee_debut=DEBUT)
    df_loi, _, _, _ = simuler({'retraites': dict(LOI)}, annee_debut=DEBUT)
    vide = df_vide.set_index('Année')['Dette/PIB %']
    loi = df_loi.set_index('Année')['Dette/PIB %']
    assert all(vide[a] == loi[a] for a in range(2025, DEBUT))
    assert all(vide[a] > loi[a] for a in range(2029, 2036))
    assert not any(math.isnan(v) for v in vide)


# --- Porte de l'API : le chemin réel de /simulate, pas seulement le simulateur ---------------------------------------

@pytest.fixture(scope='module')
def client_api():
    import importlib.util
    from pathlib import Path
    from fastapi.testclient import TestClient
    chemin = Path(__file__).resolve().parent.parent / 'api.py'
    spec = importlib.util.spec_from_file_location('api_age_statu_quo', chemin)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return TestClient(module.app, raise_server_exceptions=False)


def _poster(client, retraites, monkeypatch, strict):
    monkeypatch.setenv('BUDGETLAB_STRICT', '1' if strict else '')
    return client.post('/simulate', json={'mesures': {'retraites': retraites}, 'annee_debut': DEBUT})


@pytest.mark.parametrize('strict', [False, True], ids=['tolerant', 'strict'])
def test_api_accepte_la_cle_loi(client_api, monkeypatch, strict):
    reponse = _poster(client_api, dict(LOI), monkeypatch, strict)
    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert corps['report']['valid'] is True
    assert not [w for w in corps['report']['warnings'] if w.startswith(CORRIGEE)]


def test_api_refuse_les_deux_cles_en_strict(client_api, monkeypatch):
    reponse = _poster(client_api, {**LOI, 'age_depart': 64.0}, monkeypatch, True)
    assert reponse.status_code == 422, reponse.text
    assert 'age_suit_la_loi' in reponse.text and 'age_depart' in reponse.text


def test_api_signale_les_deux_cles_en_tolerant(client_api, monkeypatch):
    reponse = _poster(client_api, {**LOI, 'age_depart': 64.0}, monkeypatch, False)
    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert corps['report']['valid'] is False
    assert [w for w in corps['report']['warnings'] if w.startswith(CORRIGEE) and 'age_depart' in w]


def test_un_bloc_retraites_partiel_herite_du_droit_en_vigueur():
    """La clé « la loi » fait de `retraites` un levier à modes exclusifs ; la règle « présent = imposé, absent =
    hérité » doit pourtant continuer d'y faire hériter l'indexation et la durée du droit en vigueur : le droit ne
    porte aucune clé d'âge, rien de ce qu'il transmet ne peut en masquer une (``HERITAGE_MALGRE_MODES_EXCLUSIFS``).
    Les autres leviers à modes exclusifs (le chômage) gardent la règle de la v0.7.2 : aucun héritage."""
    from budget_simulator.engine.cadre import heriter_du_droit
    droit = {'retraites': {'indexation': 0.9, 'duree_cotisation': 43.0},
             'chomage_alloc': {'taux_remplacement': 0.6, 'duree': 18, 'degressivite': False}}
    for programme in ({'age_suit_la_loi': 1}, {'age_depart': 64.0}, {'indexation': 0.5}):
        effectif = heriter_du_droit({'retraites': dict(programme)}, droit)['retraites']
        assert effectif == {**droit['retraites'], **programme}, programme
    assert heriter_du_droit({'chomage_alloc': {'montant': 30.0}}, droit)['chomage_alloc'] == {'montant': 30.0}


# --- Horloge du choc : ouverte à l'année de début dès que l'âge posé n'est pas 62,75 -------------------------------

@pytest.mark.parametrize('age', [63.0, 63.25, 65.0, 60.0])
def test_horloge_ouverte_a_l_annee_de_debut_des_que_l_age_n_est_pas_le_statu_quo(age):
    """Un âge posé s'écarte de 62,75 dès l'année de début, même quand il égale l'âge légal de cette année (63 ans en
    2028) : son horloge part à l'année de début, celle du gel aussi. Les deux lectures de l'horloge le disent."""
    assert _seniors.retraites_annee_debut_ecart_age({'retraites': {'age_depart': age}}, DEBUT) == DEBUT
    assert _seniors.retraites_annee_debut_ecart_age_handler({'age_depart': age}, DEBUT) == DEBUT


def test_horloge_du_gel_et_de_la_loi_inchangees():
    """Sans âge (gel) : l'écart s'ouvre la première année où la loi dépasse 62,75 ; la clé « la loi » : aucun écart,
    l'horloge rend l'année de début (inobservable)."""
    assert _seniors.retraites_annee_debut_ecart_age({'retraites': {}}, POLICY_START_YEAR) == 2028
    assert _seniors.retraites_annee_debut_ecart_age_handler({}, POLICY_START_YEAR) == 2028
    assert _seniors.retraites_annee_debut_ecart_age({'retraites': dict(LOI)}, DEBUT) == DEBUT


def test_effet_affiche_de_63_ans_contre_le_point_zero_au_centime():
    """Effet direct du curseur à 63 ans, compté depuis le point de départ (requête vide, 62,75 pour toujours) :
    0,25 an × 6,0 Md€ × (1 − fuite sociale) × montée en charge par cohortes depuis 2028, chaque année, au centime.
    Sans l'horloge ouverte à l'année de début, 63 ans (égal à la loi en 2028) ouvrait son écart en 2029 et
    affichait +2,17 Md€ en 2032 au lieu de +1,36."""
    from budget_simulator.constants import PHASING_RETRAITES_5ANS
    _, _, rapport_vide, _ = simuler({}, annee_debut=DEBUT)
    _, _, rapport_63, _ = simuler({'retraites': {'age_depart': 63.0}}, annee_debut=DEBUT)
    net = RETRAITES_COEFF_AGE_MD_EUR * (1 - FUITE_SOCIALE_RESIDUELLE)
    for annee in range(DEBUT, 2036):
        def solde(rapport):
            groupe = _impacts(rapport, annee)
            return groupe.get('recettes', 0.0) - groupe.get('depenses', 0.0)
        montee = PHASING_RETRAITES_5ANS[min(annee - DEBUT, len(PHASING_RETRAITES_5ANS) - 1)]
        assert solde(rapport_63) - solde(rapport_vide) == pytest.approx(0.25 * net * montee, abs=0.005), annee
