"""Loi militaire et contribution à l'Union européenne DANS la dépense de base ; curseur défense en écart à la loi.

Décisions du mainteneur des 22 et 23/11/2026 (plan de la vague du moteur, § 2.2 et § 2.3) :
- la ligne ``defense_equipement`` suit la loi n° 2026-791 du 16 août 2026 actualisant la programmation militaire,
  art. 3 (crédits de paiement de la mission « Défense », trajectoire actualisée, Md€ courants : 50,5 en 2025, puis
  57,1 / 63,3 / 69,5 / 72,6 / 75,7 de 2026 à 2030) : composante votée S_t = LPM_t / I_t − LPM_2025 jusqu'en 2030,
  puis volume stable ; rythme organique de la ligne 0 ; 2026 à l'exécuté, 57,8 = 57,1 + 0,7 Md€ de crédits de
  paiement ouverts sur la mission « Défense » par le projet de loi de finances de fin de gestion pour 2026, n° 3434
  (04/11/2026, état B) : le dépassement de 2026 est compté en 2026 seulement, la loi dès 2027 (arbitrage du
  mainteneur du 23/11/2026) ;
- la contribution à l'UE (sous-masse de « autres ») vaut 28,44 Md€ en 2026 (loi n° 2026-103 du 19 février 2026 de
  finances pour 2026, art. 143 : 28 439 880 549 €), 30,9 en 2027 (annexe « Relations financières avec l'Union
  européenne » du projet de loi de finances pour 2027), puis suit l'indice de prix des dépenses ;
- le curseur ``defense.budget`` se lit en écart à la loi votée : 58 (droit en vigueur 2026 réajusté,
  data/atterrissage_observe.json) = suivre la loi ; chaque Md€ au-dessus s'ajoute à la loi, chaque année.

``I_t`` : indice de prix des dépenses de l'année (``indice_prix_depenses`` après ``calculate_expenditures``).
Le « budget voté » est le droit en vigueur réajusté : programme vide en mode cadre (il en hérite), droit réajusté de
2026 posé tel quel en mode historique.
"""
import re

import pytest

from budget_simulator.config import load_default_values, load_policy_config
from budget_simulator.constants import CONTRIBUTION_UE_2025_MD
from budget_simulator.depense import trajectoires as T
from budget_simulator.depense.lignes import BASES_LIGNES_2025, SOUS_MASSES_2025
from budget_simulator.depense.rythmes import RYTHMES_HORS_PRIX
from budget_simulator.engine import cadre
from budget_simulator.simulator import BudgetSimulatorV45

# Loi n° 2026-791, art. 3 (tableau de l'article 4 de la loi n° 2023-703, trajectoire actualisée).
LOI = {2025: 50.5, 2026: 57.1, 2027: 63.3, 2028: 69.5, 2029: 72.6, 2030: 75.7}
# 2026 à l'exécuté : la loi plus les crédits de paiement ouverts en fin de gestion (projet de loi de finances de fin de
# gestion pour 2026, n° 3434, état B, mission « Défense » : 700 000 000 €).
OUVERTURE_FIN_DE_GESTION_2026 = 0.7
EXECUTE_2026 = LOI[2026] + OUVERTURE_FIN_DE_GESTION_2026
LPM = {**LOI, 2026: EXECUTE_2026}   # table livrée (data/trajectoires_votees.json)
UE_VOTEE = {2026: 28.44, 2027: 30.9}
PIVOT_LOI = 58          # valeur du curseur qui suit la loi (droit en vigueur 2026 réajusté)


def _budget_vote_historique():
    droit = cadre.charger_droit_en_vigueur()
    return cadre.droit_de_l_annee(droit.mesures, cadre.charger_atterrissage(), 2026, droit.valeurs_datees)


CAS = {
    'budget vote, cadre 2028': (lambda: {}, 2028),
    'budget vote, historique': (_budget_vote_historique, None),
    'statu quo sans mesure, historique': (lambda: {}, None),
}


class _Releve(BudgetSimulatorV45):
    """Relève, après chaque appel DÉFINITIF de ``calculate_expenditures`` (hors passe « hors effet propre »), l'état
    des lignes, et chaque évaluation du levier défense du chemin principal (hors décomposition isolée des
    réajustements de l'atterrissage)."""

    def _niveaux_hors_effet_propre(self, *args):
        self.__dict__['_hors'] = True
        try:
            return super()._niveaux_hors_effet_propre(*args)
        finally:
            self.__dict__['_hors'] = False

    def _solde_isole(self, *args, **kwargs):
        self.__dict__['_isole'] = True
        try:
            return super()._solde_isole(*args, **kwargs)
        finally:
            self.__dict__['_isole'] = False

    def calculate_expenditures(self, gdp, inflation, inflation_prev, unemployment, year, output_gap):
        out = super().calculate_expenditures(gdp, inflation, inflation_prev, unemployment, year, output_gap)
        if not self.__dict__.get('_hors'):
            self.__dict__.setdefault('_lignes', []).append({
                'annee': self.annee_base + year, 'I': self.indice_prix_depenses(), 'pib': gdp,
                'niveau': self.depenses_primaires_precedentes, 'f': dict(self._spending_factors),
                'S': dict(self._composantes_votees),
                'masse_defense': self.masse_categorie_nominale('defense_equipement')})
        return out

    def _evaluer_formule(self, measure, parameters, year, gdp, inflation, unemployment):
        out = super()._evaluer_formule(measure, parameters, year, gdp, inflation, unemployment)
        if measure.get('id') == 'defense' and not self.__dict__.get('_isole'):
            self.__dict__.setdefault('_defense', {}).setdefault(year, []).append(out[0])
        return out


def _simuler(mesures, annee_debut):
    sim = _Releve(periods=10, mesures=mesures, annee_debut=annee_debut)
    sim.simulate()
    lignes = sim.__dict__['_lignes']
    assert [r['annee'] for r in lignes] == list(range(2026, 2036))
    return sim, lignes


@pytest.fixture(scope='module', params=list(CAS))
def deroule(request):
    fabrique, annee_debut = CAS[request.param]
    return (request.param,) + _simuler(fabrique(), annee_debut)


def test_rythme_organique_de_la_defense_nul():
    assert [r[1] for r in RYTHMES_HORS_PRIX['defense_equipement']] == [0.0]


def test_la_defense_de_base_suit_la_loi(deroule):
    """Masse de la ligne = base × I + LPM_t − LPM_2025 × I jusqu'en 2030 (défense 2030 du budget voté :
    base × I + 75,7 − 50,5 × I), puis volume stable ; facteur organique 1 chaque année (rythme 0)."""
    nom, _sim, lignes = deroule
    base = BASES_LIGNES_2025['defense_equipement']
    s2030 = None
    for r in lignes:
        a, I = r['annee'], r['I']
        assert r['f']['defense_equipement'] == 1.0, (nom, a)
        if a <= 2030:
            attendu = base * I + LPM[a] - LPM[2025] * I
            if a == 2030:
                s2030 = r['S']['defense_equipement']
        else:
            assert r['S']['defense_equipement'] == s2030, (nom, a)
            attendu = (base + s2030) * I
        assert abs(r['masse_defense'] - attendu) <= 1e-9, (nom, a, r['masse_defense'], attendu)


def test_le_plafond_de_60_pourcent_du_pib_ne_mord_pas(deroule):
    nom, _sim, lignes = deroule
    assert max(r['niveau'] / r['pib'] for r in lignes) < 0.60, nom


def test_la_table_livree_porte_la_loi_militaire_et_la_contribution_ue():
    # Loi de programmation de la recherche ajoutée à la table (arbitrage du mainteneur du 23/11/2026, sujet 4 ;
    # tests/test_loi_programmation_recherche.py).
    par_ligne = {(t.ligne, t.mode, t.apres, t.sous_masse) for t in T.trajectoires_en_vigueur()}
    assert par_ligne == {('defense_equipement', 'hausses_sur_2025', 'volume_stable', None),
                         ('autres', 'niveau_sous_masse', 'prix', 'contribution_ue'),
                         ('investissements', 'hausses_sur_2025', 'volume_stable', None)}
    assert SOUS_MASSES_2025['contribution_ue'] == ('autres', CONTRIBUTION_UE_2025_MD)


def test_contribution_ue_votee_puis_les_prix(deroule):
    """Sous-masse de « autres » = 22,983 × f_autres × I + S_autres × I : 28,44 en 2026, 30,9 en 2027, puis
    30,9 × I_t / I_2027 (2032 compris)."""
    nom, _sim, lignes = deroule
    i2027 = next(r['I'] for r in lignes if r['annee'] == 2027)
    for r in lignes:
        a, I = r['annee'], r['I']
        sous_masse = (CONTRIBUTION_UE_2025_MD * r['f']['autres'] + r['S']['autres']) * I
        attendu = UE_VOTEE[a] if a in UE_VOTEE else UE_VOTEE[2027] * I / i2027
        assert abs(sous_masse - attendu) <= 1e-9, (nom, a, sous_masse, attendu)


def test_le_budget_vote_ne_porte_aucun_supplement_de_curseur(deroule):
    """Le budget voté suit la loi : le curseur défense (droit réajusté, 58) n'ajoute rien, chaque année, dans les deux
    modes ; le statu quo sans mesure n'a pas de curseur."""
    nom, sim, _lignes = deroule
    appels = sim.__dict__.get('_defense', {})
    if nom.startswith('statu quo'):
        assert appels == {}
        return
    assert sorted(appels) == list(range(2026, 2036)), nom
    assert all(v == 0.0 for vs in appels.values() for v in vs), (nom, appels)


@pytest.mark.parametrize('budget,supplement', [(PIVOT_LOI, 0.0), (58.1, 0.1), (65, 7.0), (40, -18.0)])
def test_le_curseur_se_lit_en_ecart_a_la_loi(budget, supplement):
    """Formule du registre (policy_measures.json) : budget − 58 Md€ de dépense en plus de la loi."""
    sim = BudgetSimulatorV45(periods=1)
    dep, rec, _ = sim._evaluer_formule(sim.measure_registry['defense'], {'budget': budget}, 2026, 3000.0, 0.02,
                                       0.075)
    assert abs(dep - supplement) <= 1e-12 and rec == 0
    dep, _rec, _ = sim._evaluer_formule(sim.measure_registry['defense'], {}, 2026, 3000.0, 0.02, 0.075)
    assert dep == 0.0


@pytest.mark.parametrize('budget,supplement', [(PIVOT_LOI, 0.0), (58.1, 0.1)])
def test_un_programme_qui_suit_la_loi_n_ajoute_rien(budget, supplement):
    """Mode cadre : un programme à 58 n'ajoute rien à la loi, LR à 58,1 garde son +0,1, chaque année du mandat
    (avant le début, le droit réajusté : 0)."""
    sim, _lignes = _simuler({'defense': {'budget': budget}}, 2028)
    appels = sim.__dict__['_defense']
    for annee in range(2026, 2036):
        attendu = 0.0 if annee < 2028 else supplement
        assert all(abs(v - attendu) <= 1e-12 for v in appels[annee]), (annee, appels[annee])


def test_en_mode_historique_un_levier_a_65_ajoute_7():
    sim, lignes = _simuler({'defense': {'budget': 65}}, None)
    appels = sim.__dict__['_defense']
    assert sorted(appels) == list(range(2026, 2036))
    assert all(v == 7.0 for vs in appels.values() for v in vs), appels
    base = BASES_LIGNES_2025['defense_equipement']
    r2030 = next(r for r in lignes if r['annee'] == 2030)
    # la loi reste entière dans la base : le levier s'y ajoute, il ne la remplace pas
    assert abs(r2030['masse_defense'] - (base * r2030['I'] + LPM[2030] - LPM[2025] * r2030['I'])) <= 1e-9


def _formule_defense():
    """(défaut lu, pivot soustrait) de la formule du registre, « p.get('budget', d) - k », lus dans le fichier."""
    formule = next(m for m in load_policy_config()['mesures'] if m['id'] == 'defense')['formule']
    lu = re.fullmatch(r"p\.get\('budget', *([0-9.]+)\) *- *([0-9.]+)", formule.strip())
    assert lu, f"forme inattendue de la formule défense : {formule!r}"
    return float(lu.group(1)), float(lu.group(2))


def test_un_seul_pivot_pour_le_curseur_defense():
    """Défaut du code (``config.load_default_values``) = ``valeur_defaut`` du registre = défaut lu par la formule =
    pivot qu'elle soustrait = défense du droit en vigueur réajusté de 2026 (le budget voté suit la loi). Un défaut
    écarté du pivot ferait retirer ou ajouter, chaque année, l'écart à tout appelant « par défaut » (le statu quo de
    ``/scenarios`` de l'API, par exemple)."""
    defaut_formule, pivot = _formule_defense()
    registre = next(m for m in load_policy_config()['mesures'] if m['id'] == 'defense')
    valeur_defaut = registre['parametres']['budget']['valeur_defaut']
    code = load_default_values()['defense']['budget']
    droit_reajuste = _budget_vote_historique()['defense']['budget']
    assert code == valeur_defaut == defaut_formule == pivot == droit_reajuste, (
        code, valeur_defaut, defaut_formule, pivot, droit_reajuste)


def test_simuler_les_defauts_n_ajoute_aucune_defense():
    """Les défauts du code simulés tels quels (mode historique) : le curseur défense n'ajoute rien, chaque année."""
    sim, _lignes = _simuler(load_default_values(), None)
    appels = sim.__dict__['_defense']
    assert sorted(appels) == list(range(2026, 2036))
    assert all(v == 0.0 for vs in appels.values() for v in vs), appels


def test_defense_2026_a_l_execute_puis_la_loi(deroule):
    """Défense de 2026 (périmètre de la loi : masse de la ligne − (base − 50,5) × I) à l'exécuté, 57,8 Md€ (57,1 de la
    loi + 0,7 ouverts en fin de gestion) ; la loi dès 2027 (63,3) ; le curseur du budget voté n'ajoute rien. Dans les
    deux modes et au statu quo."""
    nom, _sim, lignes = deroule
    base = BASES_LIGNES_2025['defense_equipement']
    perimetre_loi = {r['annee']: r['masse_defense'] - (base - LOI[2025]) * r['I'] for r in lignes}
    assert abs(EXECUTE_2026 - 57.8) <= 1e-12
    assert abs(perimetre_loi[2026] - EXECUTE_2026) <= 1e-9, (nom, perimetre_loi[2026])
    assert abs(perimetre_loi[2027] - LOI[2027]) <= 1e-9, (nom, perimetre_loi[2027])


def test_le_droit_en_vigueur_porte_la_loi_de_finances_initiale_sur_l_echelle_du_curseur():
    """Défense de 2026, trois fichiers, une seule lecture (arbitrage du mainteneur du 23/11/2026, suite de la lecture
    B) : la trajectoire porte l'exécuté (57,8 = 57,1 de la loi + 0,7 du projet de loi de finances de fin de gestion
    n° 3434) ; le droit en vigueur NON réajusté porte la loi de finances initiale, 57,1, sur l'échelle « budget − 58 »
    du curseur : 57,1 − 57,8 + 58 = 57,3 ; le réajustement de l'atterrissage (58, le pivot) ajoute donc exactement les
    0,7 Md€ de fin de gestion."""
    trajectoire = next(tr for tr in T.trajectoires_en_vigueur() if tr.ligne == 'defense_equipement')
    assert abs(dict(trajectoire.montants)[2026] - EXECUTE_2026) <= 1e-12
    droit = cadre.charger_droit_en_vigueur().mesures['defense']['budget']
    assert abs(droit - (LOI[2026] - EXECUTE_2026 + PIVOT_LOI)) <= 1e-9, droit
    reajuste = cadre.charger_atterrissage().annees[2026].reajustements['defense']['budget']
    assert reajuste == PIVOT_LOI
    assert abs((reajuste - droit) - OUVERTURE_FIN_DE_GESTION_2026) <= 1e-9
