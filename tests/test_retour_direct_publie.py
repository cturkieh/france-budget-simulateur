"""Retour direct publié dans chaque groupe de mesures (clé ``retour_direct`` de ``measure_impacts``).

Constat M1 de la contre-vérification D du 26/11/2026 : la paie publique et les prestations en espèces rendent aux
recettes, l'année même, une part de leur montant (cotisations des employeurs publics et retenues des agents,
``engine/paie_publique.py`` ; CSG, CRDS et Casa sur les prestations, ``engine/prelevements_prestations.py``). Le
moteur ajoute ce retour aux recettes HORS des groupes : ``recettes``, ``depenses`` et ``par_levier`` d'un groupe sont
les montants AVANT ce retour, et rien ne publiait le retour de la paie en Md€.

Contrat : chaque groupe publié porte ``retour_direct``, le retour de l'année en Md€ signés (positif = recette en plus,
négatif = recette en moins ; 0,0 pour un groupe sans paie publique ni prestation en espèces). L'effet du groupe sur le
solde, avant toute réaction de l'économie, vaut ``recettes − depenses + retour_direct``. La publication ne change
aucun résultat : ``recettes``, ``depenses``, ``par_levier`` et toutes les sorties restent identiques au bit (preuve sur
les dix scénarios et le budget voté dans le dossier du lot de la nuit du 25 au 26/11/2026).

Oracle indépendant de la clé : l'effort que le calcul applique, lu là où il sert. ``calculate_interest_rate`` reçoit
l'effort de l'année (recettes − dépenses des mesures, retours compris, sur le PIB nominal du moteur) ; ce PIB est le
quatrième terme rendu par ``_demande_de_l_annee`` (dernier appel de l'année : la passe « hors de l'effet propre »
tourne avant, sur une copie de l'état), et ses impacts (dixième terme) donnent les leviers que le rapport ne publie
pas. Contre-épreuves sur deux colonnes publiées, à leur arrondi : ``Effort_Budgétaire %`` (0,01 point de PIB) et
``Recettes_Totales`` (0,1 Md€).

Leviers non publiés : un levier n'entre dans ``measure_impacts`` qu'à partir de la première année où l'un de ses
montants dépasse 0,1 Md€ (ou qu'il a un effet sur les ménages, l'inégalité ou la compétitivité) ; avant, le calcul le
compte, le rapport ne le montre pas. Mesuré le 26/11/2026 : budget voté, 2028, la fonction publique (dépense
−0,065 Md€, retour −0,030) manque à la somme des groupes publiés, soit 0,035 Md€ (0,053 en 2029 ; au plus 0,053 sur les
dix scénarios, rien à partir de 2030). Les identités ci-dessous comptent ces leviers à part, et bornent leur somme.
"""
import copy
import json
import math
import os
from pathlib import Path

import pytest

from budget_simulator import constants as C
from budget_simulator.simulator import BudgetSimulatorV45

CLE = 'retour_direct'
BUDGET_VOTE = {'retraites': {'age_suit_la_loi': 1}}
# Un réglage à la fois par-dessus le budget voté ; la défense est le témoin sans retour.
REGLAGES = {
    'point_indice_plus_3': {'fonction_publique': {'point_indice': 3}},
    'point_indice_moins_2': {'fonction_publique': {'point_indice': -2}},
    'postes_plus_50000': {'fonction_publique': {'effectifs': 50000}},
    'postes_moins_50000': {'fonction_publique': {'effectifs': -50000}},
    'salaires_enseignants_plus_10': {'education': {'salaires': 10}},
    'enseignants_plus_20000': {'education': {'enseignants': 20000}},
    'pensions_moins_10': {'prestations_menages': {'pensions': -10}},
    'pensions_plus_10': {'prestations_menages': {'pensions': 10}},
    'defense_plus_5_temoin': {'defense': {'budget': 63}},
}
# Groupe qui porte le réglage, signe attendu de son retour (+ : la dépense de paie ou de prestation augmente) et taux
# de retour de sa dépense (toute la dépense de ces groupes est de la paie publique, ou des pensions).
GROUPE_SIGNE_TAUX = {
    'point_indice_plus_3': ('fonction_publique', +1, 'TAUX_RETOUR_PAIE_PUBLIQUE'),
    'point_indice_moins_2': ('fonction_publique', -1, 'TAUX_RETOUR_PAIE_PUBLIQUE'),
    'postes_plus_50000': ('fonction_publique', +1, 'TAUX_RETOUR_PAIE_PUBLIQUE'),
    'postes_moins_50000': ('fonction_publique', -1, 'TAUX_RETOUR_PAIE_PUBLIQUE'),
    'salaires_enseignants_plus_10': ('education', +1, 'TAUX_RETOUR_PAIE_ENSEIGNANTS'),
    'enseignants_plus_20000': ('education', +1, 'TAUX_RETOUR_PAIE_ENSEIGNANTS'),
    'pensions_moins_10': ('prestations_menages', -1, 'TAUX_PRELEVEMENTS_PENSIONS'),
    'pensions_plus_10': ('prestations_menages', +1, 'TAUX_PRELEVEMENTS_PENSIONS'),
    'defense_plus_5_temoin': ('defense', 0, None),
}
ANNEES = range(2028, 2036)
# Groupes publiés + leviers non publiés contre l'effort appliqué : mêmes termes additionnés dans un autre ordre, puis
# multipliés et divisés par le PIB (quelques unités du dernier chiffre, ~1e-13 Md€). 1e-6 Md€ = 1 000 €.
TOLERANCE_MD = 1e-6
# Borne d'un levier non publié : |recettes| ≤ 0,1, |dépenses| ≤ 0,1 et retour ≤ 0,6 × 0,2 (seuils du filtre de
# publication, engine/orchestrator.py, « has_budget_impact » et « has_macro_impact »).
BORNE_NON_PUBLIE_MD = 0.35


def _avec(reglage):
    mesures = copy.deepcopy(BUDGET_VOTE)
    for levier, bloc in reglage.items():
        mesures[levier] = {**mesures.get(levier, {}), **bloc}
    return mesures


def _simuler(mesures, profils=None):
    """Simulation au contrat du site ; rend la réponse, l'effort appliqué et l'état de la demande de chaque année
    (passe réelle : dernier appel de l'année). Seul le simulateur de la requête est lu (la simulation de référence de
    la recherche publique est une autre instance)."""
    kw = dict(periods=10, mesures=copy.deepcopy(mesures), annee_debut=2028)
    if profils:
        kw['profils'] = copy.deepcopy(profils)
    sim = BudgetSimulatorV45(**kw)
    vrai_taux, vraie_demande = BudgetSimulatorV45.calculate_interest_rate, BudgetSimulatorV45._demande_de_l_annee
    effort, demande = {}, {}

    def taux(self, debt_ratio, year_idx, budget_effort=0):
        if self is sim:
            effort[self.annee_base + year_idx] = float(budget_effort)
        return vrai_taux(self, debt_ratio, year_idx, budget_effort)

    def dem(self, year, *args, **kwargs):
        rendu = vraie_demande(self, year, *args, **kwargs)
        if self is sim:
            demande[year] = rendu
        return rendu
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(BudgetSimulatorV45, 'calculate_interest_rate', taux)
        mp.setattr(BudgetSimulatorV45, '_demande_de_l_annee', dem)
        df, detail, rapport = sim.simulate()
    return df, detail, rapport, effort, demande


def _groupes(rapport, annee):
    entree = next(e for e in rapport['measure_impacts_by_year'] if e['Année'] == annee)
    return {k: v for k, v in entree.items() if isinstance(v, dict)}


def _non_publies(demande, annee, publies):
    """(recettes − dépenses, retours, nombre) des leviers que le calcul compte et que le rapport ne publie pas cette
    année ; chaque retour pris aux deux fonctions de la trajectoire."""
    from budget_simulator.engine import paie_publique, prelevements_prestations
    solde, retours, n = 0.0, 0.0, 0
    for levier, impact in demande[annee][9].items():
        if not isinstance(impact, dict) or levier in publies:
            continue
        solde += float(impact.get('recettes', 0) or 0) - float(impact.get('depenses', 0) or 0)
        retours += (prelevements_prestations.retour_direct({levier: impact})
                    + paie_publique.retour_direct({levier: impact})[0])
        n += 1
    return solde, retours, n


def _verifier(df, detail, rapport, effort, demande, nom):
    """Identités année par année ; rend, par année, (Σ groupes avant retour, Σ retours, non publiés, effort appliqué
    en Md€)."""
    assert rapport['valid'] is True, (nom, rapport.get('corrections'))
    det = detail.set_index('Année')
    sommes = {}
    for annee in ANNEES:
        groupes = _groupes(rapport, annee)
        for g, bloc in groupes.items():
            assert CLE in bloc, (nom, annee, g, sorted(bloc))
            assert isinstance(bloc[CLE], float) and math.isfinite(bloc[CLE]), (nom, annee, g, bloc[CLE])
        avant = sum(b['recettes'] - b['depenses'] for b in groupes.values())
        retours = sum(b[CLE] for b in groupes.values())
        solde_np, retours_np, n = _non_publies(demande, annee, groupes)
        non_publies = solde_np + retours_np
        assert abs(non_publies) <= BORNE_NON_PUBLIE_MD * n, (nom, annee, non_publies, n)
        pib_nominal = float(demande[annee][3])
        applique = effort[annee] * pib_nominal
        # 1. Ce que le calcul applique : groupes publiés + leur retour + leviers non publiés.
        assert abs(avant + retours + non_publies - applique) <= TOLERANCE_MD, (
            nom, annee, avant, retours, non_publies, applique)
        # 2. Colonne publiée « Effort_Budgétaire % » (arrondie à 0,01 point de PIB).
        publie = float(det.loc[annee, 'Effort_Budgétaire %']) / 100 * pib_nominal
        assert abs(avant + retours + non_publies - publie) <= 0.00005 * pib_nominal + 1e-9, (
            nom, annee, avant + retours + non_publies, publie)
        # 3. Colonne publiée « Recettes_Totales » (arrondie à 0,1 Md€) : recettes de base, moins la part des recettes
        #    organiques que le PIB porte sur les postes en volume, plus les recettes des mesures et les retours.
        revenues_base = float(demande[annee][5])
        tous = [i for i in demande[annee][9].values() if isinstance(i, dict)]
        postes_volume = sum(float(i.get('emplois_publics', 0) or 0) for i in tous)
        correction = revenues_base / pib_nominal * postes_volume if postes_volume else 0.0
        recettes_mesures = sum(float(i.get('recettes', 0) or 0) for i in tous)
        recettes = revenues_base - correction + recettes_mesures + retours + retours_np
        assert abs(float(det.loc[annee, 'Recettes_Totales']) - recettes) <= 0.05 + 1e-6, (nom, annee, recettes)
        # Sans les retours, cette identité casse dès qu'ils dépassent l'arrondi (contre-épreuve du constat M1).
        if abs(retours + retours_np) > 0.1:
            assert abs(float(det.loc[annee, 'Recettes_Totales']) - (recettes - retours - retours_np)) > 0.05, (
                nom, annee)
        sommes[annee] = (avant, retours, non_publies, applique)
    return sommes


@pytest.fixture(scope='module')
def reference():
    return _simuler(BUDGET_VOTE)


def test_le_budget_vote_publie_la_cle_et_retrouve_l_effort_applique(reference):
    _verifier(*reference, 'budget voté')


@pytest.mark.parametrize('nom', list(REGLAGES))
def test_un_reglage_a_la_fois(nom, reference):
    """Le retour se lit dans le groupe qui le produit, avec le bon signe ; groupes + retours = effort appliqué ; en
    écart au budget voté, la somme des groupes SANS les retours manque l'effort appliqué de plus de 0,1 Md€ dès que
    le réglage a un retour. Le témoin (défense) publie 0,0 ; les retours des autres groupes peuvent bouger un peu
    avec l'économie (prestations indexées), d'où un écart total qui n'est pas exactement celui du groupe réglé."""
    resultat = _simuler(_avec(REGLAGES[nom]))
    sommes = _verifier(*resultat, nom)
    sommes_ref = _verifier(*reference, 'budget voté')
    groupe, signe, _ = GROUPE_SIGNE_TAUX[nom]
    for annee in ANNEES:
        bloc = _groupes(resultat[2], annee)[groupe]
        if signe == 0:
            assert bloc[CLE] == 0.0, (nom, annee, bloc[CLE])
            continue
        (avant, _, non_pub, applique), (avant_ref, _, non_pub_ref, applique_ref) = sommes[annee], sommes_ref[annee]
        manque = (applique - non_pub - avant) - (applique_ref - non_pub_ref - avant_ref)
        assert bloc[CLE] * signe > 0.1, (nom, annee, bloc[CLE])
        assert manque * signe > 0.1, (nom, annee, manque)


@pytest.mark.parametrize('nom', [n for n, (_, s, _) in GROUPE_SIGNE_TAUX.items() if s])
def test_le_retour_du_groupe_vaut_son_taux_fois_sa_depense(nom):
    """Toute la dépense de ces groupes est de la paie publique (agents en place et postes) ou des pensions : leur
    retour vaut le taux de la source × la dépense du groupe, chaque année."""
    groupe, _, taux = GROUPE_SIGNE_TAUX[nom]
    _, _, rapport, _, _ = _simuler(_avec(REGLAGES[nom]))
    for annee in ANNEES:
        bloc = _groupes(rapport, annee)[groupe]
        assert bloc[CLE] == pytest.approx(getattr(C, taux) * bloc['depenses'], rel=1e-9, abs=1e-12), (
            nom, annee, bloc[CLE], bloc['depenses'])


def test_un_groupe_sans_paie_ni_prestation_publie_zero(reference):
    _, _, rapport, _, _ = reference
    vus = 0
    for annee in ANNEES:
        groupes = _groupes(rapport, annee)
        for g in ('fraude_fiscale', 'niches_fiscales_tge', 'is_exceptionnel_tge'):
            if g in groupes:
                assert groupes[g][CLE] == 0.0, (annee, g, groupes[g][CLE])
                vus += 1
    assert vus, "aucun groupe témoin publié"


def _scenarios():
    racine = Path(__file__).resolve().parent.parent
    env = (os.environ.get('BUDGETLAB_SCENARIOS_JSON') or '').strip()
    for chemin in ([Path(env)] if env else []) + [racine / '..' / '..' / 'frontend-react' / 'src' / 'data' /
                                                  'scenarios.json']:
        if chemin.exists():
            return json.loads(chemin.read_text(encoding='utf-8'))
    return None


def test_les_dix_scenarios_groupes_plus_retours_egalent_l_effort_applique():
    scenarios = _scenarios()
    if scenarios is None:
        pytest.skip("fichier des scénarios introuvable (moteur seul)")
    n = 0
    for sid, sc in scenarios.items():
        if 'apiMeasures' not in sc:
            continue
        _verifier(*_simuler(sc['apiMeasures'], sc.get('profils')), sid)
        n += 1
    assert n >= 10, n


def test_aucun_handler_n_emet_la_cle_du_rapport():
    """La clé est posée par l'orchestrateur sur la copie publiée : un handler qui l'émettrait serait écrasé sans
    bruit. Aucun des handlers livrés ne l'émet (scénarios de couverture de tests/test_handler_impact_contract.py,
    impacts lus à la sortie de ``apply_measures``, avant la publication)."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tests.snapshots.coverage_scenarios import annee_debut_mini, build_standalone_scenarios
    vus = {}

    class _Capture(BudgetSimulatorV45):
        def apply_measures(self, year, *args):
            sp, rv, imp = super().apply_measures(year, *args)
            for levier, impact in imp.items():
                if isinstance(impact, dict):
                    vus.setdefault(levier, set()).update(impact)
            return sp, rv, imp
    scenarios = build_standalone_scenarios()
    for hid, mesures in scenarios.items():
        _Capture(periods=10, mesures=copy.deepcopy(mesures), annee_debut=annee_debut_mini(hid)).simulate()
    assert len(vus) >= 40, sorted(vus)
    assert not [levier for levier, cles in vus.items() if CLE in cles], vus
