"""Nouveau découpage des lignes de la dépense de base (arbitrages du mainteneur des 22 et 23/11/2026).

Chaque ligne est une somme de cases du tableau croisé « fonction × nature » de l'Insee (tableau 3.301, Cofog 2024,
porté en 2025 nature par nature sur le tableau 3.201) ; salaires des hôpitaux dans la santé, salaires militaires dans
la défense ; dépendance réduite aux personnes âgées et ligne nouvelle « handicap » (invalidité, handicap, arrêts
maladie) ; plus de ligne « collectivités » (un transfert entre administrations n'est pas une dépense consolidée) ;
total inchangé, 1 649,3 Md€.

Les leviers qui lisent une ligne gardent, EN ATTENTE des arbitrages du mainteneur (questions Q2 et Q3 du plan de la
vague du 23/11/2026), leur assiette d'avant le découpage : le rabot uniforme coupe les treize lignes de la version
0.9.1, la désindexation des aides sociales porte sur 90 Md€ ; chaque assiette suit le facteur ORGANIQUE de la ligne
homonyme (sans composante votée) et l'indice de prix des dépenses de l'année.
"""
import math

import pytest

import budget_simulator.handlers.depenses as depenses_mod
from budget_simulator.constants import (
    AAH_2025_MD_EUR,
    ASU_PERIMETRE_MD_EUR,
    CHARGES_INTERET_MD_EUR,
    CONTRIBUTION_UE_2025_MD,
    DEPENSES_BASE_MD_EUR,
    GINI_SOLIDARITE_PAR_MD,
    REMUNERATIONS_APU_2025_MD_EUR,
)
from budget_simulator.depense import lignes, rythmes
from budget_simulator.simulator import BudgetSimulatorV45

# Bases décidées (Md€ de 2025), dans l'ordre du moteur ; « autres » est le reste calculé.
BASES_DECIDEES = {'retraites': 416.0, 'sante': 256.4, 'chomage': 43.2, 'dependance': 12.6, 'handicap': 79.4,
                  'minima_sociaux': 109.3, 'masse_salariale': 276.4, 'education_fonct': 33.6,
                  'defense_equipement': 55.3, 'collectivites': 0.0, 'investissements': 125.9,
                  'aides_entreprises': 78.2, 'transition_eco': 16.3}
# Lignes de la version 0.9.1 (simulator.py au tag v0.9.1), assiettes « en attente » du rabot.
LIGNES_V091 = {'retraites': 380, 'sante': 250, 'chomage': 40, 'dependance': 35, 'minima_sociaux': 90,
               'masse_salariale': 490, 'education_fonct': 25, 'defense_equipement': 25, 'collectivites': 120,
               'investissements': 60, 'aides_entreprises': 35, 'transition_eco': 15}


# --- Les lignes ---------------------------------------------------------------------------------------------

def test_les_lignes_du_decoupage_et_leur_somme():
    assert dict(lignes.LIGNES_IDENTIFIEES_2025) == BASES_DECIDEES
    assert list(lignes.LIGNES_IDENTIFIEES_2025) == list(BASES_DECIDEES)          # ordre des sommes du moteur
    assert list(lignes.BASES_LIGNES_2025) == [*BASES_DECIDEES, 'autres']
    assert abs(sum(lignes.BASES_LIGNES_2025.values()) - 1649.3) <= 1e-9
    assert abs(lignes.AUTRES_2025 - 146.7) <= 1e-9


def test_collectivites_a_base_nulle_garde_son_rythme():
    """La ligne « collectivités » n'a plus aucune case (base 0) ; elle reste dans les lignes avec son rythme, dont
    le facteur ne sert qu'à l'assiette en attente du rabot (ligne « Dotations » de 120 Md€ de l'ancien découpage)."""
    assert lignes.BASES_LIGNES_2025['collectivites'] == 0.0
    assert rythmes.RYTHMES_HORS_PRIX['collectivites'][0][1] == 0.008
    sim = BudgetSimulatorV45(periods=3, mesures={})
    sim.simulate()
    assert sim._spending_factors['collectivites'] > 1.0


def test_la_ligne_handicap_au_rythme_de_la_sante():
    """Ligne nouvelle « handicap » (79,4) : au rythme de la santé (1,9 %), arbitrage du mainteneur du 23/11/2026
    (le bloc relève de l'assurance maladie ; aucune source ne donne un rythme propre au bloc). Re-déclaré le
    23/11/2026 : le test figeait le rythme provisoire de la dépendance (2,1 %) en attendant ce commit."""
    assert 'handicap' in lignes.BASES_LIGNES_2025
    assert rythmes.RYTHMES_HORS_PRIX['handicap'] == ((rythmes.PREMIERE_ANNEE_SIMULEE, 0.019,
                                                      rythmes.RYTHMES_HORS_PRIX['handicap'][0][2]),)
    assert rythmes.RYTHMES_HORS_PRIX['handicap'][0][1] == rythmes.RYTHMES_HORS_PRIX['sante'][0][1]
    assert rythmes.RYTHMES_HORS_PRIX['dependance'][0][1] == 0.021
    sim = BudgetSimulatorV45(periods=1, mesures={})
    assert sim.spending_growth_rates['handicap'] == 0.019


# --- Sous-masses déclarées ----------------------------------------------------------------------------------

SOUS_MASSES_ATTENDUES = {
    'contribution_ue': ('autres', CONTRIBUTION_UE_2025_MD),
    'pensions_gelables': ('retraites', 301.8),
    'aah': ('handicap', AAH_2025_MD_EUR),
    'asu': ('minima_sociaux', ASU_PERIMETRE_MD_EUR),
    'desindexation_minima_en_attente': ('minima_sociaux', 90.0),
    'salaires_sante': ('sante', 71.6),
    'salaires_defense': ('defense_equipement', 22.0),
}


def test_les_sous_masses_declarees():
    assert dict(lignes.SOUS_MASSES_2025) == SOUS_MASSES_ATTENDUES


@pytest.mark.parametrize('nom', sorted(SOUS_MASSES_ATTENDUES))
def test_la_sous_masse_reste_dans_sa_ligne(nom):
    ligne, montant = lignes.SOUS_MASSES_2025[nom]
    assert 0 < montant <= lignes.BASES_LIGNES_2025[ligne], (nom, ligne)


def test_les_salaires_publics_restent_entiers():
    """370 Md€ de rémunérations publiques (Insee, tableau 3.201) = masse salariale + salaires de la santé +
    salaires de la défense, à l'arrondi près des bases."""
    somme = (lignes.BASES_LIGNES_2025['masse_salariale'] + lignes.SOUS_MASSES_2025['salaires_sante'][1]
             + lignes.SOUS_MASSES_2025['salaires_defense'][1])
    assert abs(REMUNERATIONS_APU_2025_MD_EUR - somme) <= 0.05


# --- Assiettes en attente -------------------------------------------------------------------------------------

def test_les_assiettes_du_rabot_sont_les_lignes_de_la_version_0_9_1():
    table = lignes.ASSIETTES_RABOT_V091_2025_EN_ATTENTE
    assert list(table) == [*LIGNES_V091, 'autres']
    assert {c: table[c] for c in LIGNES_V091} == LIGNES_V091
    reste = math.fsum([DEPENSES_BASE_MD_EUR, -CHARGES_INTERET_MD_EUR, *(-v for v in LIGNES_V091.values())])
    assert table['autres'] == reste == 84.3
    assert set(table) <= set(lignes.BASES_LIGNES_2025)              # chaque assiette a sa ligne homonyme


def _etat_synthetique(bases):
    """Simulateur posé sur ``bases`` avec des facteurs organiques, des composantes votées et un niveau chaîné
    SYNTHÉTIQUES (aucune simulation)."""
    sim = BudgetSimulatorV45(periods=1, mesures={})
    sim.spending_categories_base = dict(bases)
    sim._spending_factors = {c: 1.0 + 0.013 * k for k, c in enumerate(bases)}
    sim._composantes_votees = {c: 0.0 for c in bases}
    sim.depenses_primaires_precedentes = 1.0731 * sum(b * sim._spending_factors[c] for c, b in bases.items())
    return sim


def test_la_vue_du_rabot_redonne_au_bit_l_ancienne_assiette():
    """Sur un état synthétique posé sur les lignes de la version 0.9.1 (sans composante votée), l'assiette de
    l'adaptateur est, au bit, la masse de chaque ligne que lisait le rabot avant le découpage."""
    ancien = _etat_synthetique(lignes.ASSIETTES_RABOT_V091_2025_EN_ATTENTE)
    assiettes, bases = ancien.assiettes_rabot_en_attente()
    assert list(assiettes) == list(lignes.ASSIETTES_RABOT_V091_2025_EN_ATTENTE)
    assert dict(bases) == dict(lignes.ASSIETTES_RABOT_V091_2025_EN_ATTENTE)
    for c, m in assiettes.items():
        assert m == ancien.masse_categorie_nominale(c), c


def test_sur_le_decoupage_le_rabot_lit_les_lignes_d_avant_sur_le_chemin_organique():
    """Sur le nouveau découpage : base de la version 0.9.1 × facteur organique de la ligne homonyme × indice de
    prix des dépenses, sans composante votée (celles posées ici n'y entrent pas)."""
    sim = _etat_synthetique(lignes.BASES_LIGNES_2025)
    sim._composantes_votees.update(defense_equipement=12.0, autres=6.0)
    indice = sim.indice_prix_depenses()
    assiettes, bases = sim.assiettes_rabot_en_attente()
    assert dict(bases) == dict(lignes.ASSIETTES_RABOT_V091_2025_EN_ATTENTE)
    for c, b in lignes.ASSIETTES_RABOT_V091_2025_EN_ATTENTE.items():
        assert assiettes[c] == pytest.approx(b * sim._spending_factors[c] * indice, rel=1e-15), c


# --- Leviers qui lisent une ligne : gel des pensions et désindexation des aides sociales ----------------------

def _appel(nom, params, annee=2028, ecart=0.01):
    """Appel direct d'un handler en fin de simulation du statu quo (facteurs et indice de ``annee``), écart de
    revalorisation fixé ; relevé du montant d'année pleine passé au Gini (``versement``)."""
    sim = BudgetSimulatorV45(periods=annee - 2025, mesures={})
    sim.simulate()
    vus = {}
    sim._ecart_revalorisations = lambda *a, **k: ecart
    original = sim._effet_ponctuel

    def espion(cle, p, effet):
        vus[cle] = dict(p)
        return original(cle, p, effet)

    sim._effet_ponctuel = espion
    dep, _rec, imp = getattr(sim, nom)({}, params, annee, 3200.0, 0.015, 0.075)
    return sim, dep, imp, vus


def test_la_desindexation_des_aides_sociales_garde_son_assiette_de_90():
    """Assiette EN ATTENTE (question Q3) : 90 Md€ de 2025 (l'ancienne ligne, sans source : limite déclarée) ×
    facteur organique des aides sociales × indice de prix ; Gini sur 90 Md€."""
    sim, dep, imp, vus = _appel('_apply_prestations_indexation', {'taux_indexation': 0.0})
    base = lignes.SOUS_MASSES_2025['desindexation_minima_en_attente'][1]
    masse = base * sim._spending_factors['minima_sociaux'] * sim.indice_prix_depenses()
    assert dep == pytest.approx(-masse * 0.01, rel=1e-13)
    assert vus['prestations_indexation']['versement'] == pytest.approx(-base * 0.01, rel=1e-15)
    assert imp['gini'] == pytest.approx(GINI_SOLIDARITE_PAR_MD * -base * 0.01, rel=1e-13)


def test_le_gel_des_pensions_porte_sur_les_pensions_que_la_loi_peut_geler():
    """Arbitrage du mainteneur du 23/11/2026 : l'assiette d'un gel des pensions est la part des pensions dont la
    loi fixe la revalorisation, 301,8 Md€ en 2025 (COR, juin 2026, figure 2.6 ; hors régimes complémentaires) ×
    facteur organique des retraites × indice de prix ; Gini sur 301,8. Plus de part indexée (0,86) ni de ligne.
    Âge à la loi (clé « la loi », re-déclaré le 23/11/2026) : le montant est celui du gel des pensions seul."""
    sim, dep, _imp, vus = _appel('_apply_retraites', {'indexation': 0.0, 'age_suit_la_loi': 1})
    assert lignes.SOUS_MASSES_2025['pensions_gelables'] == ('retraites', 301.8)
    masse = 301.8 * sim._spending_factors['retraites'] * sim.indice_prix_depenses()
    assert dep == pytest.approx(-masse * 0.01, rel=1e-13)
    assert vus['retraites_gini_indexation']['versement'] == pytest.approx(-301.8 * 0.01, rel=1e-15)
    assert sim.assiette_gel_pensions()[1] == lignes.PENSIONS_GELABLES_2025 == 301.8


def test_aucun_lecteur_de_ligne_ne_lit_la_ligne_recalee():
    """Les deux leviers d'indexation ne lisent plus ``masse_categorie_nominale`` ni la base de leur ligne : leur
    assiette passe par une sous-masse ou une assiette déclarée."""
    import inspect
    for nom in ('_apply_prestations_indexation', '_apply_retraites'):
        source = inspect.getsource(getattr(depenses_mod.DepensesMixin, nom))
        assert 'masse_categorie_nominale' not in source, nom
        assert 'spending_categories_base' not in source, nom
