"""Calendrier du point d'indice de la fonction publique (décision du mainteneur du 18/11/2026).

``fonction_publique.point_indice`` devient éligible à un calendrier : montée (« rampe ») ou valeurs par année
(« valeurs »), en plus de « plein » ; « une seule année » reste refusée, comme pour tout niveau (une hausse du point
qui s'annule l'année suivante n'est pas un calendrier de programme). Le point est un niveau en %, appliqué chaque
année à la masse salariale de l'année, sans effet ponctuel (``handlers/efficience.py``).

Anti-double compte du SMIC (``handlers/additionnels.py``, règle ``max(0, s − p)`` inchangée) : la hausse du SMIC
facturée à la paie publique est diminuée du point d'indice DE L'ANNÉE, lu dans les mesures de l'année (point unique
du cadre, ``engine/cadre.py``). Sous un calendrier, elle suit donc chaque année : un agent ne cumule pas les deux
hausses, il touche la plus forte (décret n° 91-769, art. 2 : l'indemnité différentielle est la différence entre le
SMIC brut et le traitement indiciaire brut, aux valeurs en vigueur).

Ce que les tests gardent : l'éligibilité (et elle seule) ; l'égalité au bit sans calendrier ; le cas « SMIC en 2028,
point en 2030 » (complément entier deux ans, puis réduit) ; l'anti-double compte, année par année, sous chaque forme ;
le domaine du point appliqué à chaque valeur datée. Données de test : aucune n'est un programme publié.
"""
import pytest

import budget_simulator.constants as C
import budget_simulator.engine.cadre as cadre
from budget_simulator.simulator import BudgetSimulatorV45

from cadre_harness import egalite_bit_a_bit, impacts_par_annee, simuler

CLE = 'fonction_publique.point_indice'
DEBUT = 2028
SMIC = 2010.0      # € bruts par mois, programme de test (≈ +4,7 % sur la référence portée en 2028)
POINT = 3.0        # % de hausse du point d'indice, programme de test
PROGRAMME = {'smic': {'montant_brut': SMIC}, 'fonction_publique': {'point_indice': POINT}}


def _sim(profils, programme=PROGRAMME, strict=True):
    return simuler(programme, strict=strict, annee_debut=DEBUT, profils=profils)


def _paie_publique_attendue(sim, annee, point):
    """Paie publique d'une hausse du SMIC, selon la règle du handler : poste du Trésor par point × échelle de
    l'année × max(0, hausse du SMIC − point d'indice de l'année)."""
    ref = (C.SMIC_BRUT_MENSUEL_REFERENCE_EUR * sim._indice_prix_par_annee[DEBUT]
           / sim._indice_prix_par_annee[C.SMIC_ANNEE_DE_REFERENCE])
    points = 100.0 * (SMIC - ref) / ref
    echelle = (C.SALAIRES_BRUTS_2025_MD / C.SALAIRES_BRUTS_2017_MD
               * sim._pib_nominal_par_annee[annee] / C.PIB_BASE_2025_MD_EUR / 1000.0)
    return -C.SMIC_TRESOR_SOLDE_PAR_POINT_M_EUR_2017['paie_publique'] * echelle * max(0.0, points - point), points


def _point_de_l_annee(sim, annee):
    return sim._cadre.mesures_de_l_annee(annee)['fonction_publique']['point_indice']


def test_point_indice_eligible_avec_ses_formes():
    assert CLE in cadre.PROFILS_ELIGIBLES
    assert cadre.FORMES_ADMISES[CLE] == ('plein', 'rampe', 'valeurs')


def test_forme_une_seule_annee_refusee():
    with pytest.raises(cadre.ProfilInvalide, match='non admise'):
        _sim({CLE: {'forme': 'annee', 'annee': 2030}})


@pytest.mark.parametrize('valeur', [10.5, -2.5])
def test_valeur_datee_hors_du_domaine_du_point_refusee(valeur):
    """Une valeur datée ne contourne jamais la borne du curseur : domaine du moteur [−2 ; 10] (``PARAM_DOMAINS``)."""
    assert C.PARAM_DOMAINS['fonction_publique']['point_indice'] == (-2.0, 10.0)
    with pytest.raises(cadre.ProfilInvalide, match='hors du domaine'):
        _sim({CLE: {'forme': 'valeurs', 'valeurs': {'2028': valeur}}})


def test_sans_calendrier_egalite_au_bit():
    """« plein » posé sur le point = la requête sans calendrier, au bit (strict : la clé est acceptée)."""
    egalite_bit_a_bit(_sim({CLE: {'forme': 'plein'}}), _sim(None))


def test_smic_en_2028_point_en_2030_complement_entier_deux_ans_puis_reduit():
    """Le SMIC monte dès 2028 ; le point d'indice, en 2030 seulement. 2028 et 2029 : la paie publique paie la
    hausse entière du SMIC (le point n'a pas bougé) ; à partir de 2030, la hausse moins le point."""
    _, _, rapport, sim = _sim({CLE: {'forme': 'valeurs', 'valeurs': {'2028': 0.0, '2029': 0.0}}})
    impacts = impacts_par_annee(rapport)
    for annee in range(DEBUT, 2036):
        point = 0.0 if annee < 2030 else POINT
        assert _point_de_l_annee(sim, annee) == point, annee
        attendu, points = _paie_publique_attendue(sim, annee, point)
        assert points > POINT
        assert impacts[annee]['smic']['fp'] == pytest.approx(attendu, rel=1e-9), annee
    entier = impacts[2029]['smic']['fp'] / impacts[2029]['smic']['aides_sociales']
    reduit = impacts[2030]['smic']['fp'] / impacts[2030]['smic']['aides_sociales']
    assert reduit == pytest.approx(entier * (points - POINT) / points, rel=1e-9)


@pytest.mark.parametrize('profil, points_par_annee', [
    (None, {a: POINT for a in range(DEBUT, 2036)}),
    ({'forme': 'plein'}, {a: POINT for a in range(DEBUT, 2036)}),
    # Montée de 0 (droit en vigueur) à 6 en 2032 : 1,2 / 2,4 / 3,6 / 4,8 / 6 ; le SMIC (≈ +4,7 %) est couvert
    # en partie, puis en entier dès 2031.
    ({'forme': 'rampe'}, {**{a: 6.0 * (a - DEBUT + 1) / 5 for a in range(DEBUT, 2032)},
                          **{a: 6.0 for a in range(2032, 2036)}}),
    ({'forme': 'valeurs', 'valeurs': {'2028': 1.0, '2029': 5.0, '2030': -1.0}},
     {2028: 1.0, 2029: 5.0, 2030: -1.0, **{a: POINT for a in range(2031, 2036)}}),
], ids=['sans', 'plein', 'rampe', 'valeurs'])
def test_anti_double_compte_suit_le_point_de_chaque_annee(profil, points_par_annee):
    """Chaque année, sous chaque forme : paie publique = −poste × échelle × max(0, s − point de l'année). Aucun
    calendrier ne contourne l'anti-double compte une année ; la règle reste celle du handler, point en baisse
    compris (2030 de la forme « valeurs »)."""
    programme = {**PROGRAMME, 'fonction_publique': {'point_indice': 6.0 if profil and profil['forme'] == 'rampe'
                                                    else POINT}}
    _, _, rapport, sim = _sim(None if profil is None else {CLE: profil}, programme=programme)
    impacts = impacts_par_annee(rapport)
    for annee, point in points_par_annee.items():
        assert _point_de_l_annee(sim, annee) == pytest.approx(point, rel=1e-12), annee
        attendu, _ = _paie_publique_attendue(sim, annee, point)
        assert impacts[annee]['smic']['fp'] == pytest.approx(attendu, rel=1e-9, abs=1e-12), annee


class _ReleveDuPoint(BudgetSimulatorV45):
    """Relève la SORTIE du handler ``fonction_publique`` à chacun de ses appels dans le monde du programme de la
    composition : (année, dépense rendue, indice de prix des dépenses de l'appel)."""

    def _apply_fonction_publique(self, measure, params, year, *args):
        sortie = super()._apply_fonction_publique(measure, params, year, *args)
        if self._monde_actif == 'programme':
            self.__dict__.setdefault('releves', []).append((year, sortie[0], self.indice_prix_depenses()))
        return sortie


@pytest.mark.parametrize('profil, points_par_annee', [
    ({'forme': 'rampe'}, {**{a: 6.0 * (a - DEBUT + 1) / 5 for a in range(DEBUT, 2032)},
                          **{a: 6.0 for a in range(2032, 2036)}}),
    ({'forme': 'valeurs', 'valeurs': {'2028': 1.0, '2029': 4.0, '2030': 2.5}},
     {2028: 1.0, 2029: 4.0, 2030: 2.5, **{a: 6.0 for a in range(2031, 2036)}}),
], ids=['rampe', 'valeurs'])
def test_le_handler_applique_le_point_de_l_annee(profil, points_par_annee):
    """Dépense de masse salariale rendue par le handler du point d'indice, année par année : point DE L'ANNÉE × 330
    Md€ (masse de 2025 du handler) × indice de prix des dépenses de l'année. Effectifs du programme nuls : la dépense
    du monde du programme est celle du seul point. Calendriers choisis pour que le point de l'année diffère, de 2028 à
    2030 au moins, du point final ET du point de l'année précédente (deux mutations qui doivent rougir)."""
    programme = {'fonction_publique': {'effectifs': 0, 'point_indice': 6.0}}
    _, _, _, sim = simuler(programme, strict=True, classe=_ReleveDuPoint, annee_debut=DEBUT,
                           profils={CLE: profil})
    vus = set()
    for annee, depense, indice in sim.releves:
        point = points_par_annee[annee]
        assert depense == pytest.approx(point / 100 * 330 * indice, rel=1e-12), (annee, point)
        vus.add(annee)
    assert vus == set(points_par_annee)
