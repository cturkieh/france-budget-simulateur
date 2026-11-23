"""Rabot uniforme : assiette « en attente » (adaptateur unique ``assiettes_rabot_en_attente``).

En attendant l'arbitrage du mainteneur sur l'assiette du rabot (question Q2 du plan de la vague du moteur du
23/11/2026 : couper les lignes du nouveau découpage, ou garder l'ancien), le rabot lit ses lignes par UN adaptateur :
base de la ligne × facteur ORGANIQUE de la ligne (son rythme) × indice de prix des dépenses de l'année, SANS la
composante votée de la ligne (``depense/trajectoires.py`` : loi de programmation militaire, contribution à l'Union
européenne). C'est la vue « facteur organique » du banc qui a chiffré la base B18 (``b18._vue``) : un montant fixé
par une loi n'entre pas dans l'assiette d'un rabot, et la défense comme la contribution européenne exclues le sont
sur leur seul chemin organique.

Depuis le nouveau découpage des lignes (arbitrages du mainteneur des 22 et 23/11/2026), les lignes que coupe le
rabot sont, en attendant Q2, les treize lignes de la version 0.9.1 (``ASSIETTES_RABOT_V091_2025_EN_ATTENTE``),
chacune sur le facteur organique de la ligne homonyme du découpage.

Tables de trajectoires votées : chaque test dit la sienne — vide (``()``, explicitement), LIVRÉE
(``data/trajectoires_votees.json`` : loi de programmation militaire et contribution à l'Union européenne, depuis le
lot de la défense et de la contribution européenne de la vague), ou d'essai, chargée d'un fichier TEMPORAIRE.
Re-déclaré le 24/11/2026 : un test supposait la table livrée vide, ce qu'elle n'est plus ; il la vide désormais
lui-même, et son jumeau porte la même propriété sur la table livrée.
"""
import json

import pytest

from budget_simulator.constants import AAH_2025_MD_EUR, CONTRIBUTION_UE_2025_MD, MONTAIGNE_DEFENSE_PART_PIB
from budget_simulator.depense import trajectoires as T
from budget_simulator.depense.lignes import ASSIETTES_RABOT_V091_2025_EN_ATTENTE as ASSIETTES
from budget_simulator.simulator import BudgetSimulatorV45

# Formules de la loi de programmation militaire (loi n° 2026-791, art. 3) et de la contribution à l'UE (loi
# n° 2026-103, art. 143 ; annexe du projet de loi de finances pour 2027), comme tests/test_depense_trajectoires.py ;
# plus une trajectoire SYNTHÉTIQUE sur une ligne jamais exclue du rabot (les investissements), pour que l'effet ne
# se cache derrière aucune exclusion.
DEFENSE = {
    'id': 'defense_essai', 'ligne': 'defense_equipement', 'mode': 'hausses_sur_2025',
    'montants_md_eur_courants': {'2025': 50.5, '2026': 57.1, '2027': 63.3, '2028': 69.5, '2029': 72.6,
                                 '2030': 75.7},
    'apres': 'volume_stable', 'source': 'essai : loi n° 2026-791, art. 3',
}
CONTRIBUTION_UE = {
    'id': 'ue_essai', 'ligne': 'autres', 'mode': 'niveau_sous_masse', 'sous_masse': 'contribution_ue',
    'montants_md_eur_courants': {'2026': 28.44, '2027': 30.9}, 'apres': 'prix',
    'source': 'essai : loi n° 2026-103, art. 143 ; annexe du projet de loi de finances pour 2027',
}
INVESTISSEMENTS = {
    'id': 'investissements_essai', 'ligne': 'investissements', 'mode': 'hausses_sur_2025',
    'montants_md_eur_courants': {'2025': 10.0, '2026': 14.0, '2027': 18.0}, 'apres': 'volume_stable',
    'source': 'essai synthétique (aucune loi)',
}
TAUX = 0.08


@pytest.fixture(scope='module')
def trois_lois(tmp_path_factory):
    chemin = tmp_path_factory.mktemp('traj') / 'trajectoires.json'
    chemin.write_text(json.dumps({'description': 'essai', 'remplacement': 'essai',
                                  'trajectoires': [DEFENSE, CONTRIBUTION_UE, INVESTISSEMENTS]},
                                 ensure_ascii=False), encoding='utf-8')
    return T.lire_trajectoires(chemin)


def _releve(params, trajectoires=None):
    """Simulation (mode historique) avec un rabot ; relevé de chaque année où il coupe : coupe et Gini du
    handler, assiettes ORGANIQUES du rabot (base d'avant × f de la ligne homonyme × indice), volumes organiques
    des lignes du découpage, composantes votées, PIB et phasage. ``trajectoires`` : table posée sur le simulateur
    (``()`` = vide) ; ``None`` = la table LIVRÉE."""
    sim = BudgetSimulatorV45(periods=10, mesures={'rabot_uniforme': dict(params)})
    if trajectoires is not None:
        sim._trajectoires_votees = trajectoires
    releve = {}
    original = sim._apply_rabot_uniforme

    def espion(measure, p, year, gdp, inflation, unemployment):
        out = original(measure, p, year, gdp, inflation, unemployment)
        if out[2]:
            indice = sim.indice_prix_depenses()
            releve[year] = {
                'coupe': out[2]['rabot_details']['total_coupe'], 'gini': out[2]['gini'],
                'prestations': out[2]['menages']['prestations'],
                'phasing': out[2]['rabot_details']['phasing'], 'gdp': gdp, 'indice': indice,
                'f': dict(sim._spending_factors), 'S': dict(sim._composantes_votees),
                'organique': {c: b * sim._spending_factors[c] * indice for c, b in ASSIETTES.items()},
                'lignes': {c: b * sim._spending_factors[c] * indice
                           for c, b in sim.spending_categories_base.items()},
                'masses': {c: sim.masse_categorie_nominale(c) for c in sim.spending_categories_base}}
        return out

    sim.measure_handlers['rabot_uniforme'] = espion
    sim._apply_rabot_uniforme = espion
    sim.simulate()
    return releve


def test_avec_la_table_vide_l_adaptateur_lit_les_lignes_d_avant_sur_le_chemin_organique():
    """Table de trajectoires VIDÉE par le test : l'assiette de l'adaptateur est la base de la version 0.9.1 ×
    facteur organique de la ligne homonyme × indice de prix de l'année, dans l'ordre des lignes d'avant ; les
    bases du Gini sont celles d'avant. (Avant le découpage, ces lignes étaient celles du moteur : assiette égale
    au bit à la masse de la ligne, tests/test_depense_decoupage.py.) Re-déclaré le 24/11/2026 : la table vide
    était celle du fichier livré, qui porte désormais la loi militaire et la contribution européenne."""
    sim = BudgetSimulatorV45(periods=3, mesures={})
    sim._trajectoires_votees = ()
    sim.simulate()
    assert all(s == 0.0 for s in sim._composantes_votees.values())
    assiettes, bases = sim.assiettes_rabot_en_attente()
    assert list(assiettes) == list(ASSIETTES)
    assert dict(bases) == dict(ASSIETTES)
    indice = sim.indice_prix_depenses()
    for c, b in ASSIETTES.items():
        assert assiettes[c] == pytest.approx(b * sim._spending_factors[c] * indice, rel=1e-15), c


@pytest.mark.parametrize('periods', [1, 2, 5, 7, 10], ids=lambda n: str(2025 + n))
def test_avec_la_table_livree_l_assiette_ne_voit_ni_la_loi_militaire_ni_la_contribution_ue(periods):
    """Jumeau sur la table LIVRÉE (loi de programmation militaire sur la ligne de défense, contribution à
    l'Union européenne sur « autres ») : l'état porte bien ces composantes votées, et l'assiette du rabot reste
    la base de la version 0.9.1 × facteur organique × indice, sans elles — 2026, 2027 (années votées de la
    contribution), 2030 (dernière année de la loi militaire), 2032 et 2035 (après les années votées)."""
    ids = {t.id: t.ligne for t in T.trajectoires_en_vigueur()}
    assert set(ids.values()) >= {'defense_equipement', 'autres'}, ids
    sim = BudgetSimulatorV45(periods=periods, mesures={})
    sim.simulate()
    S = sim._composantes_votees
    assert S['defense_equipement'] > 1.0 and S['autres'] > 1.0, S   # loi et contribution dans l'état
    indice = sim.indice_prix_depenses()
    assiettes, bases = sim.assiettes_rabot_en_attente()
    assert dict(bases) == dict(ASSIETTES)
    for c, b in ASSIETTES.items():
        assert assiettes[c] == pytest.approx(b * sim._spending_factors[c] * indice, rel=1e-15), c
    for c in ('defense_equipement', 'autres'):          # la masse de la ligne, elle, porte la loi
        assert sim.masse_categorie_nominale(c) == pytest.approx(
            (sim.spending_categories_base[c] * sim._spending_factors[c] + S[c]) * indice, rel=1e-12), c


@pytest.mark.parametrize('annee', [2027, 2030, 2032])
def test_avec_la_table_livree_la_coupe_porte_sur_le_seul_chemin_organique(annee):
    """Jumeau, au niveau du rabot, sur la table LIVRÉE, sans exclusion : la coupe vaut taux × phasage × Σ des
    assiettes organiques ; les montants votés (défense, contribution européenne) restent hors de l'assiette."""
    rel = _releve({'taux_reduction': TAUX, 'exclure_defense': 0, 'exclure_ue': 0})[annee]
    votee = sum(s for s in rel['S'].values()) * rel['indice']
    assert votee > 5.0, votee
    assert sum(rel['masses'].values()) == pytest.approx(sum(rel['lignes'].values()) + votee, rel=1e-12)
    assert rel['coupe'] == pytest.approx(TAUX * rel['phasing'] * sum(rel['organique'].values()), rel=1e-12)


@pytest.mark.parametrize('annee', [2027, 2029, 2032, 2035])
def test_sans_exclusion_la_coupe_porte_sur_le_seul_chemin_organique(trois_lois, annee):
    """Sans exclusion : coupe = taux × phasage × Σ (base × f × indice), la composante votée hors de l'assiette."""
    rel = _releve({'taux_reduction': TAUX, 'exclure_defense': 0, 'exclure_ue': 0}, trois_lois)[annee]
    votee = sum(s for s in rel['S'].values()) * rel['indice']
    assert votee > 5.0, votee                     # l'état porte bien des montants votés cette année
    assert sum(rel['masses'].values()) == pytest.approx(sum(rel['lignes'].values()) + votee, rel=1e-12)
    organique = sum(rel['organique'].values())
    assert rel['coupe'] == pytest.approx(TAUX * rel['phasing'] * organique, rel=1e-12)


@pytest.mark.parametrize('annee', [2027, 2029, 2032, 2035])
def test_defense_et_contribution_europeenne_exclues_sur_leur_chemin_organique(trois_lois, annee):
    """Avec les exclusions de l'Institut Montaigne : la défense exclue (2,7 % du PIB, dont la ligne d'équipement
    entière) et la contribution à l'UE retirée de « autres » se lisent sur le chemin organique ; ni la loi de
    programmation militaire ni la contribution votée ne déplacent la coupe."""
    rel = _releve({'taux_reduction': TAUX, 'exclure_defense': 1, 'exclure_ue': 1}, trois_lois)[annee]
    a = dict(rel['organique'])
    a['autres'] -= min(a['autres'], CONTRIBUTION_UE_2025_MD * rel['f']['autres'] * rel['indice'])
    surplus = max(0.0, MONTAIGNE_DEFENSE_PART_PIB * rel['gdp'] - a['defense_equipement'])
    hors_defense = sum(v for c, v in a.items() if c != 'defense_equipement')
    attendu = hors_defense * (1.0 - surplus / hors_defense) * TAUX * rel['phasing']
    assert rel['coupe'] == pytest.approx(attendu, rel=1e-12)


def test_le_gini_du_rabot_ne_lit_que_les_bases_de_2025(trois_lois):
    """Le Gini du rabot porte sur les bases de 2025 (montant d'année pleine que fixe le taux) : les trajectoires
    votées ne le changent pas."""
    params = {'taux_reduction': TAUX, 'exclure_defense': 1, 'exclure_ue': 1}
    sans = _releve(params, ())                          # table vidée par le test (re-déclaré le 24/11/2026)
    for avec in (_releve(params, trois_lois), _releve(params)):     # table d'essai, table livrée
        assert set(sans) == set(avec)
        for annee in sans:
            assert avec[annee]['gini'] == sans[annee]['gini'], annee


@pytest.mark.parametrize('annee', [2027, 2030, 2035])
def test_l_aah_du_rabot_suit_le_facteur_de_la_dependance(annee):
    """Assiette EN ATTENTE (Q2), limite déclarée : l'AAH (15,9 Md€ de 2025, part en espèces de la ligne
    « dépendance » de 35 Md€ d'avant le découpage) est coupée sur le facteur de la ligne « dependance »
    (personnes âgées), comme avant le découpage et comme le banc B18, et NON sur celui de la ligne « handicap »,
    dont elle est pourtant une sous-masse (depense/lignes.py). Garde ajoutée le 24/11/2026 (réfutation du lot L8,
    m1 : la mutation « AAH sur le facteur de handicap » n'était vue ni par les tests ni par le gabarit) : sans
    exclusion, le canal « prestations » du rabot vaut −(assiettes organiques des pensions, du chômage et des aides
    sociales + AAH × facteur de la dépendance × indice) × taux × phasage, une année où les deux facteurs
    diffèrent (rythmes 2,1 % et 1,9 %)."""
    rel = _releve({'taux_reduction': TAUX, 'exclure_defense': 0, 'exclure_ue': 0})[annee]
    assert abs(rel['f']['dependance'] - rel['f']['handicap']) > 1e-3, rel['f']      # non-vacuité
    aah = AAH_2025_MD_EUR * rel['f']['dependance'] * rel['indice']
    especes = sum(rel['organique'][c] for c in ('retraites', 'chomage', 'minima_sociaux'))
    assert rel['prestations'] == pytest.approx(-(especes + aah) * TAUX * rel['phasing'], rel=1e-12)
