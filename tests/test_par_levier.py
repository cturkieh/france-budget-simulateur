"""Montant de chaque levier d'un groupe de mesures (``par_levier``), publié dans ``measure_impacts``.

Contrat (``engine/par_levier.py``, demande du mainteneur du 23/11/2026, page d'expérience du dépôt parent
``docs/experiences/2026-11-23-detail-par-levier-additivite.md``) : dans le dictionnaire d'un groupe, le
sous-dictionnaire ``par_levier`` = {paramètre du moteur : Md€}, montant signé avant le retour direct (positif = une
économie ou une recette en plus ; l'effet du groupe sur le solde ajoute sa clé ``retour_direct``,
tests/test_retour_direct_publie.py), dont la somme vaut ``recettes − depenses`` du groupe la même année. Chaque montant est le terme que le
calcul du groupe additionne déjà ; aucun partage n'est inventé. Un groupe qui ne se découpe pas sans règle arbitraire
ne publie pas ``par_levier``. La publication ne change aucun résultat.

Tolérance de la somme : ``par_levier.TOLERANCE_MD`` (1e-9 Md€, 1 euro). Le total du groupe et la somme des leviers
sont les mêmes termes additionnés dans un autre ordre, puis composés entre trois mondes (a + (b − c)) en mode cadre :
l'écart est de quelques unités du dernier chiffre du plus grand terme (au plus ~1e-13 Md€ pour des termes de cent
milliards). 1e-9 laisse quatre ordres de grandeur de marge et attrape toute erreur d'attribution réelle (dès 1 000 €).
"""
import copy
import math

import numpy as np
import pytest

import budget_simulator.engine.orchestrator as orch
from budget_simulator.engine import par_levier as pl
from budget_simulator.simulator import BudgetSimulatorV45

CLE = pl.CLE

# Groupes qui publient le détail et leurs clés (un réglage par clé ; les hypothèses et options sans montant propre
# — dégressivité du chômage, progressivité de la CSG, évitement du plancher, élasticités — n'ont pas de clé : leur
# effet est dans le montant du levier qu'elles modulent).
ATTENDU = {
    'retraites': {'age_depart', 'duree_cotisation', 'indexation'},
    'sante': {'effort_hopital', 'effort_ambu', 'effort_prev_org', 'franchise_participation_taux',
              'prevention_budget'},
    'chomage_alloc': {'taux_remplacement', 'duree'},
    'fonction_publique': {'effectifs', 'point_indice'},
    'education': {'budget', 'enseignants', 'salaires'},
    'transition_ecologique': {'investissement', 'renovation', 'taxe_carbone'},
    'impot_revenu': {'taux_superieur', 'decote'},
    'impot_societes': {'taux', 'niches'},
    'csg': {'taux'},
    'impot_plancher_patrimoine': {'taux'},
    'collectivites': {'dotation', 'investissement'},
    'immigration': {'ame', 'integration'},
    'depenses_publiques': {'credits_etat', 'ondam', 'transferts_capital'},
    'prestations_menages': {'solidarite', 'pensions'},
    'fiscalite_indirecte': {'tva_ciblee', 'accises_energie'},
    'multinationales': {'benefices_recuperes', 'taux_tsn'},
    'operations_financieres': {'taux_ttf', 'rachats_actions', 'crypto_actifs'},
}

# Une valeur non neutre par levier (dans les bornes du registre).
VALEURS = {
    'retraites': {'age_depart': 65, 'duree_cotisation': 44, 'indexation': 0.5},
    'sante': {'effort_hopital': 60, 'effort_ambu': 60, 'effort_prev_org': 60, 'franchise_participation_taux': 150,
              'prevention_budget': 10},
    'chomage_alloc': {'taux_remplacement': 0.5, 'duree': 12},
    'fonction_publique': {'effectifs': -50000, 'point_indice': 3},
    'education': {'budget': 72, 'enseignants': 20000, 'salaires': 10},
    'transition_ecologique': {'investissement': 10, 'renovation': 5, 'taxe_carbone': 100},
    'impot_revenu': {'taux_superieur': 0.50, 'decote': 0.5},
    'impot_societes': {'taux': 0.30, 'niches': 10},
    'csg': {'taux': 0.11},
    'impot_plancher_patrimoine': {'taux': 0.02},
    'collectivites': {'dotation': 125, 'investissement': 5},
    'immigration': {'ame': 0.5, 'integration': 2.0},
    'depenses_publiques': {'credits_etat': -10, 'ondam': -5, 'transferts_capital': -3},
    'prestations_menages': {'solidarite': -5, 'pensions': -10},
    'fiscalite_indirecte': {'tva_ciblee': 3, 'accises_energie': 2},
    'multinationales': {'benefices_recuperes': 5, 'taux_tsn': 0.05},
    'operations_financieres': {'taux_ttf': 0.005, 'rachats_actions': 2, 'crypto_actifs': 1},
}

# Hypothèses et options : elles changent le montant du groupe sans avoir de clé.
HYPOTHESES = {
    'chomage_alloc': {'degressivite': True},
    'csg': {'progressive': 1},
    'impot_plancher_patrimoine': {'evitement': 0.5},
    'multinationales': {'erosion_tsn': 5},
    'operations_financieres': {'elasticite_volume': 0.2},
}

# Groupes à plusieurs réglages qui ne publient pas le détail (raisons : par_levier.GROUPES_SANS_DETAIL).
SANS_DETAIL = {
    'fonction_publique_reforme': {'fusion_agences': 60, 'digitalisation': 60},
    'fiscalite_capital': {'taux_ir_forfaitaire': 0.15, 'prelevements_sociaux_capital': 0.20},
    'asu': {'asu_activation': 1, 'asu_plafonnement': 0.6},
    'rabot_uniforme': {'taux_reduction': 0.05, 'exclure_defense': 0},
    'cotisations_salariales': {'baisse_points': 2},
}


def _net(groupe):
    return float(groupe.get('recettes', 0) or 0) - float(groupe.get('depenses', 0) or 0)


def _simuler(mesures, annee_debut=None, profils=None):
    kw = {'periods': 10, 'mesures': copy.deepcopy(mesures)}
    if annee_debut is not None:
        kw['annee_debut'] = annee_debut
    if profils:
        kw['profils'] = copy.deepcopy(profils)
    return BudgetSimulatorV45(**kw).simulate()


def _groupes_avec_detail(rapport):
    """[(année, groupe, dict du groupe)] des groupes publiés qui portent ``par_levier``."""
    return [(ligne['Année'], g, d) for ligne in rapport['measure_impacts_by_year']
            for g, d in ligne.items() if g != 'Année' and isinstance(d, dict) and CLE in d]


def _verifier_sommes(rapport, contexte):
    vus = 0
    for annee, g, d in _groupes_avec_detail(rapport):
        detail = d[CLE]
        assert detail, f"{contexte} {g} {annee} : par_levier vide"
        for cle, v in detail.items():
            assert isinstance(v, float) and math.isfinite(v), (contexte, g, annee, cle, v)
        ecart = sum(detail.values()) - _net(d)
        assert abs(ecart) <= pl.TOLERANCE_MD, f"{contexte} {g} {annee} : Σ par_levier − (recettes − dépenses) = {ecart:.3e}"
        vus += 1
    return vus


@pytest.fixture(scope='module')
def tous_les_groupes():
    """Un programme qui règle chaque levier des groupes à détail et des groupes sans détail."""
    mesures = {g: dict(v) for g, v in VALEURS.items()}
    for g, v in HYPOTHESES.items():
        mesures[g].update(v)
    mesures.update({g: dict(v) for g, v in SANS_DETAIL.items()})
    return mesures


@pytest.mark.parametrize('annee_debut', [None, 2028])
def test_somme_egale_effet_du_groupe(tous_les_groupes, annee_debut):
    """Tous les groupes réglés ensemble, hypothèses comprises, mode historique et mode cadre : chaque année, la
    somme des montants vaut l'effet publié du groupe à TOLERANCE_MD près."""
    _, _, rapport = _simuler(tous_les_groupes, annee_debut)
    # Chaque groupe à détail publié au moins de 2028 à 2035 (le programme entre en 2028 en mode cadre).
    assert _verifier_sommes(rapport, f'cadre {annee_debut}') >= 8 * len(ATTENDU)


def test_groupes_et_cles_publies(tous_les_groupes):
    """Mode historique : les groupes qui publient le détail et leurs clés, exactement ; aucun autre groupe."""
    _, _, rapport = _simuler(tous_les_groupes)
    publies = {}
    for _annee, g, d in _groupes_avec_detail(rapport):
        publies.setdefault(g, set()).update(d[CLE])
    assert publies == ATTENDU


def test_groupes_sans_detail_absents(tous_les_groupes):
    """Les groupes qui ne se découpent pas sans règle arbitraire ne publient jamais ``par_levier``, ni seuls ni
    avec les autres, dans les deux modes ; leur raison est écrite (GROUPES_SANS_DETAIL)."""
    assert set(SANS_DETAIL) == set(pl.GROUPES_SANS_DETAIL)
    assert all(pl.GROUPES_SANS_DETAIL[g].strip() for g in SANS_DETAIL)
    assert not set(pl.GROUPES_SANS_DETAIL) & set(ATTENDU)
    for annee_debut in (None, 2028):
        _, _, rapport = _simuler(tous_les_groupes, annee_debut)
        publies = {g for _a, g, _d in _groupes_avec_detail(rapport)}
        assert not publies & set(SANS_DETAIL), annee_debut
        for g, v in SANS_DETAIL.items():
            _, _, seul = _simuler({g: v}, annee_debut)
            assert any(g in ligne for ligne in seul['measure_impacts_by_year']), (g, 'groupe non publié')
            # En mode cadre, les groupes du droit en vigueur (santé, collectivités…) publient le leur.
            assert g not in {x for _a, x, _d in _groupes_avec_detail(seul)}, (g, annee_debut)


def test_groupes_a_un_seul_levier_sans_detail():
    """Un groupe à un seul réglage n'a rien à découper : pas de ``par_levier``."""
    _, _, rapport = _simuler({'tva_rate': {'taux': 0.21}, 'defense': {'budget': 63},
                              'recherche_publique': {'budget': 12}, 'smic': {'montant_brut': 1900}})
    assert not _groupes_avec_detail(rapport)


def _cas_seuls():
    for g, valeurs in VALEURS.items():
        for cle, v in valeurs.items():
            # Retraites : durée ou indexation seules avec l'âge à la loi (clé « la loi ») ; re-déclaré le 23/11/2026,
            # sans âge le bloc porte le gel de 62,75, publié sous `age_depart`.
            loi = {'age_suit_la_loi': 1} if g == 'retraites' and cle != 'age_depart' else {}
            yield g, {cle: v, **loi}, cle
    # Modes montant : la clé suit le paramètre envoyé.
    yield 'chomage_alloc', {'montant': 30.0}, 'montant'
    yield 'multinationales', {'rendement_tsn_md': 2.0}, 'rendement_tsn_md'
    yield 'operations_financieres', {'rendement_ttf_md': 3.0}, 'rendement_ttf_md'


@pytest.mark.parametrize('groupe,reglage,cle', list(_cas_seuls()),
                         ids=[f'{g}.{c}' for g, _r, c in _cas_seuls()])
def test_levier_tire_seul_redonne_son_montant(groupe, reglage, cle):
    """Mode historique, le levier seul : son montant vaut l'effet du groupe à TOLERANCE_MD près, chaque année, et
    les autres leviers du groupe valent 0,0 exactement."""
    _, _, rapport = _simuler({groupe: reglage})
    lignes = [(a, d) for a, g, d in _groupes_avec_detail(rapport) if g == groupe]
    assert lignes, f"{groupe}.{cle} : groupe jamais publié avec son détail"
    for annee, d in lignes:
        detail = d[CLE]
        assert cle in detail, (annee, detail)
        assert abs(detail[cle] - _net(d)) <= pl.TOLERANCE_MD, (annee, detail[cle], _net(d))
        autres = {k: v for k, v in detail.items() if k != cle}
        assert all(v == 0.0 for v in autres.values()), (annee, autres)
    assert any(abs(d[CLE][cle]) > 0.1 for _a, d in lignes), f"{groupe}.{cle} : montant nul partout"


@pytest.mark.parametrize('groupe', sorted(HYPOTHESES))
def test_hypothese_seule_sans_cle(groupe):
    """Une hypothèse ou une option réglée avec les leviers : pas de clé à son nom ; la somme tient."""
    reglage = {**VALEURS[groupe], **HYPOTHESES[groupe]}
    _, _, rapport = _simuler({groupe: reglage})
    lignes = [d for _a, g, d in _groupes_avec_detail(rapport) if g == groupe]
    assert lignes
    for d in lignes:
        assert set(d[CLE]) == ATTENDU[groupe]
    assert _verifier_sommes(rapport, groupe)


def test_sante_coherente_avec_ses_composantes():
    """La santé publie déjà ses composantes (dépenses) : ``par_levier`` en est l'opposé exact, levier par levier."""
    _, _, rapport = _simuler({'sante': VALEURS['sante']})
    composantes = {'effort_hopital': 'hopital', 'effort_ambu': 'ambulatoire',
                   'effort_prev_org': 'prevention_organisation',
                   'franchise_participation_taux': 'franchise_forfaits', 'prevention_budget': 'prevention_budget'}
    lignes = [d for _a, g, d in _groupes_avec_detail(rapport) if g == 'sante']
    assert lignes
    for d in lignes:
        assert d[CLE] == {k: 0.0 - d[c] for k, c in composantes.items()}


def _sans_detail(monkeypatch):
    """Retire la publication à la source : handlers et décomposition des formules."""
    origine = BudgetSimulatorV45._apply_complex_measure

    def _apply(self, *a, **k):
        dep, rec, impacts = origine(self, *a, **k)
        impacts = {c: v for c, v in impacts.items() if c != CLE}
        return dep, rec, impacts

    monkeypatch.setattr(BudgetSimulatorV45, '_apply_complex_measure', _apply)
    monkeypatch.setattr(BudgetSimulatorV45, '_par_levier_formule', lambda self, *a, **k: None)


def _programmes():
    from tests.snapshots.run_scenarios_full import PROFILS, SCENARIOS
    progs = {f'site:{sid}': (m, PROFILS.get(sid) or None) for sid, m in SCENARIOS.items()}
    tous = {g: dict(v) for g, v in VALEURS.items()}
    progs['tous_les_leviers'] = (tous, None)
    progs['hypotheses'] = ({g: {**VALEURS[g], **h} for g, h in HYPOTHESES.items()}, None)
    return progs


@pytest.mark.parametrize('annee_debut', [None, 2028])
def test_publication_ne_change_aucun_resultat(monkeypatch, annee_debut):
    """Les deux tableaux et tout ``measure_impacts`` hors ``par_levier`` sont identiques au bit, arrondis de
    publication retirés, avec et sans la publication du détail (dix scénarios du site quand ``scenarios.json`` est
    disponible, plus deux programmes qui règlent tous les leviers à détail)."""
    from tests.snapshots.run_scenarios_full import pour_le_mode
    monkeypatch.setattr(orch, 'round', lambda x, n=None: float(x), raising=False)
    progs = _programmes()
    avec = {n: _simuler(pour_le_mode(m, annee_debut), annee_debut, p if annee_debut else None)
            for n, (m, p) in progs.items()}
    _sans_detail(monkeypatch)
    for nom, (m, p) in progs.items():
        df_a, det_a, rap_a = avec[nom]
        df_s, det_s, rap_s = _simuler(pour_le_mode(m, annee_debut), annee_debut, p if annee_debut else None)
        assert df_a.equals(df_s) and list(df_a.columns) == list(df_s.columns), nom
        assert det_a.equals(det_s) and list(det_a.columns) == list(det_s.columns), nom
        epure = [{g: ({c: v for c, v in d.items() if c != CLE} if isinstance(d, dict) else d)
                  for g, d in ligne.items()} for ligne in rap_a['measure_impacts_by_year']]
        assert epure == rap_s['measure_impacts_by_year'], nom
        assert not _groupes_avec_detail(rap_s), nom


# --- Plafonds -------------------------------------------------------------------------------------------------

def test_raboter_et_plafond_par_mesure_unitaires():
    detail = {'a': -6.0, 'b': -2.0}
    assert pl.raboter(detail, 0.5) == {'a': -3.0, 'b': -1.0}
    assert all(type(v) is float for v in pl.raboter(detail, np.float64(0.5)).values())
    # Rien de raboté : le même dictionnaire.
    assert pl.au_plafond_par_mesure(detail, 8.0, 0.0, 8.0, 0.0) is detail
    # Dépenses seules rabotées : même rapport que le total.
    assert pl.au_plafond_par_mesure(detail, 8.0, 0.0, np.float64(4.0), np.float64(0.0)) == {'a': -3.0, 'b': -1.0}
    # Recettes seules rabotées.
    assert pl.au_plafond_par_mesure({'a': 6.0, 'b': 2.0}, 0.0, 8.0, 0.0, 4.0) == {'a': 3.0, 'b': 1.0}
    # Dépenses ET recettes non nulles, un côté raboté : pas de découpage sans règle inventée.
    assert pl.au_plafond_par_mesure({'a': -6.0, 'b': 3.0}, 6.0, 3.0, 4.0, 3.0) is None


def _apply(simulator, mesures, gdp):
    simulator.mesures = mesures
    _, _, impacts = simulator.apply_measures(2027, 1698, 1545, gdp, 0.01, 0.076)
    return impacts


def test_plafond_5_pct_rabote_le_detail(simulator):
    """Plafond de 5 % du PIB par mesure (non atteint par les curseurs : PIB réduit pour le faire mordre) : un groupe
    d'un seul côté garde un détail raboté du même rapport que son total ; la somme tient."""
    for g in ('depenses_publiques', 'fiscalite_indirecte'):
        reglage = {'depenses_publiques': {'credits_etat': 20, 'ondam': 10, 'transferts_capital': 10},
                   'fiscalite_indirecte': {'tva_ciblee': 15, 'accises_energie': 15}}[g]
        normal = _apply(simulator, {g: reglage}, 2994)[g]
        plafonne = _apply(simulator, {g: reglage}, 300)[g]
        assert abs(_net(plafonne)) == pytest.approx(15.0) and abs(_net(normal)) > 15.0
        rapport = _net(plafonne) / _net(normal)
        for cle, v in normal[CLE].items():
            assert plafonne[CLE][cle] == pytest.approx(v * rapport, rel=1e-12)
        assert abs(sum(plafonne[CLE].values()) - _net(plafonne)) <= pl.TOLERANCE_MD


def test_plafond_5_pct_groupe_mixte_sans_detail(simulator, caplog):
    """Groupe à dépenses ET recettes dont un seul côté est raboté : le détail est retiré (aucun partage inventé),
    et le retrait est journalisé."""
    reglage = {'investissement': 50, 'renovation': 20, 'taxe_carbone': 150}
    normal = _apply(simulator, {'transition_ecologique': reglage}, 2994)['transition_ecologique']
    assert CLE in normal
    with caplog.at_level('WARNING'):
        plafonne = _apply(simulator, {'transition_ecologique': reglage}, 600)['transition_ecologique']
    assert CLE not in plafonne
    assert any('par_levier' in r.getMessage() and 'transition_ecologique' in r.getMessage() for r in caplog.records)


def test_plafond_10_pct_en_reduction_rabote_le_detail(monkeypatch, tous_les_groupes):
    """Plafond de l'impact total en mode 'reduction' (non par défaut) : chaque détail est multiplié par le même
    facteur que le groupe ; la somme tient."""
    monkeypatch.setattr(orch, 'PLAFOND_TOTAL_MODE', 'reduction')
    monkeypatch.setattr(orch, 'PLAFOND_IMPACT_TOTAL_PIB', 0.02)
    sim = BudgetSimulatorV45(periods=10, mesures=copy.deepcopy(tous_les_groupes))
    _, _, rapport = sim.simulate()
    assert sim._annees_plafond_total, "le plafond n'a pas mordu"
    assert _verifier_sommes(rapport, 'plafond 10 %') >= 10 * len(ATTENDU)
