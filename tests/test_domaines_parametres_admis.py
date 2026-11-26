"""Tout paramètre admis a un domaine, ou une exception motivée (contre-vérification D du 26/11/2026, constat M4).

Huit paramètres admis par le moteur (``NOMS_PARAMETRES_ADMIS``) n'avaient aucune borne : « 1 000 % d'effort à
l'hôpital » rendait 129,66 Md€ d'économies, résultat valide, sans avis, y compris en mode strict ; un booléen y
valait 1 %. Les trois efforts de santé reçoivent le domaine de leurs curseurs, [0 ; 100] : le handler les lit en
pour cent (``handlers/depenses.py``, « les sliders sont maintenant en % (0-100) », divisés par 100 : 100 = tout le
potentiel), les curseurs du site vont de 0 à 100 (``tests/snapshots/measure_registry.json``, relu du site), le
budget voté pose 15, 20 et 10. Le taux d'exonération hérité d'``exonerations_salaires`` reçoit [0 ; 1] : c'est la
part des cotisations exonérée, que le mode à curseur unique pose égale à l'intensité, elle-même bornée à [0 ; 1]
(``_resolve_intensite_or_legacy``, ``lambda i: (i, 0.01)`` ; ``INTENSITE_DOMAINS``).

Quatre clés héritées restent sans domaine, faute d'une borne que le code dise sans ambiguïté : elles sont listées
ci-dessous avec leur motif (``EXCEPTIONS``). La garde : tout paramètre admis a un domaine (``PARAM_DOMAINS``), ou
est l'intensité d'un levier d'``INTENSITE_DOMAINS``, ou un booléen déclaré (``PARAM_BOOLEENS``), ou une exception
motivée ; une exception couverte par ailleurs est périmée et rougit.
"""
import copy
import os
from unittest.mock import patch

import pytest

from budget_simulator.constants import INTENSITE_DOMAINS, PARAM_BOOLEENS, PARAM_DOMAINS
from budget_simulator.engine._noms_parametres import NOMS_PARAMETRES_ADMIS
from budget_simulator.engine._param_domain import validate_param_domains
from budget_simulator.simulator import BudgetSimulatorV45

# Paramètres admis sans domaine, avec la raison (26/11/2026, lot de corrections, partie 3). Tous sont des clés du
# mode hérité de deux leviers, lues seulement sans ``intensite`` (modes exclusifs) ; aucun écran ni aucun scénario
# publié ne les pose (les dix envoient ``intensite: 0``).
EXCEPTIONS = {
    ('taxe_superprofits', 'taux'): (
        "taux de la taxe : le mode à curseur unique le pose à 0,25 × intensité, soit [0 ; 0,25], mais le mode "
        "hérité ne dit pas si un taux au-delà de 25 % est admis (un taux est au plus 1) ; les deux lectures "
        "donnent deux domaines, aucune n'est écrite dans le code"),
    ('taxe_superprofits', 'seuil_hausse'): (
        "seuil de hausse des profits : le mode à curseur unique le pose à 1 + 0,20 × intensité, [1,0 ; 1,2] ; "
        "le mode hérité réduit l'assiette au-delà de 1,20 avec un commentaire « 30 % de hausse max » (1,50 ?) "
        "sans le borner, et ne dit rien en dessous"),
    ('taxe_superprofits', 'tous_secteurs'): (
        "interrupteur lu comme vrai ou faux (« if tous_secteurs ») : un domaine numérique ne le décrit pas ; le "
        "déclarer booléen demande de l'écrire au registre public (policy_measures.json), que lisent les écrans"),
    ('exonerations_salaires', 'seuil_hausse'): (
        "seuil de hausse des salaires au-delà duquel l'exonération joue (1 % par défaut, fixe dans le mode à "
        "curseur unique) : le code ne dit ni minimum ni maximum"),
}

SANTE = ('effort_hopital', 'effort_ambu', 'effort_prev_org')
BUDGET_VOTE = {'retraites': {'age_suit_la_loi': 1}}


def _couvert(mesure, param):
    return (param in PARAM_DOMAINS.get(mesure, {})
            or (param == 'intensite' and mesure in INTENSITE_DOMAINS)
            or param in PARAM_BOOLEENS.get(mesure, ()))


def test_tout_parametre_admis_a_un_domaine_ou_une_exception_motivee():
    sans = sorted((m, p) for m, ps in NOMS_PARAMETRES_ADMIS.items() for p in ps
                  if not _couvert(m, p) and (m, p) not in EXCEPTIONS)
    assert not sans, f"paramètres admis sans domaine ni exception motivée : {sans}"
    perimees = sorted(k for k in EXCEPTIONS if _couvert(*k))
    assert not perimees, f"exceptions couvertes par un domaine (à retirer de la liste) : {perimees}"
    inconnues = sorted(k for k in EXCEPTIONS if k[1] not in NOMS_PARAMETRES_ADMIS.get(k[0], ()))
    assert not inconnues, f"exceptions qui ne sont pas des paramètres admis : {inconnues}"
    assert all(len(motif) > 40 for motif in EXCEPTIONS.values()), EXCEPTIONS


@pytest.mark.parametrize('param', SANTE)
def test_les_efforts_de_sante_ont_le_domaine_de_leurs_curseurs(param):
    assert PARAM_DOMAINS['sante'][param] == (0.0, 100.0)
    assert validate_param_domains('sante', {param: 150.0}, strict=False)[param] == 100.0
    assert validate_param_domains('sante', {param: -5.0}, strict=False)[param] == 0.0
    dans = {param: 100.0}
    assert validate_param_domains('sante', dans, strict=True) is dans
    with pytest.raises(ValueError, match='hors domaine'):
        validate_param_domains('sante', {param: 1000.0}, strict=True)
    with pytest.raises(TypeError, match='booléen'):
        validate_param_domains('sante', {param: True}, strict=True)


def test_le_taux_d_exoneration_herite_est_une_part():
    assert PARAM_DOMAINS['exonerations_salaires']['taux_exoneration'] == (0.0, 1.0)
    assert validate_param_domains('exonerations_salaires', {'taux_exoneration': 1.5},
                                  strict=False)['taux_exoneration'] == 1.0
    with pytest.raises(ValueError, match='hors domaine'):
        validate_param_domains('exonerations_salaires', {'taux_exoneration': -0.25}, strict=True)


def _simuler(mesures):
    with patch.dict(os.environ, {'BUDGETLAB_STRICT': ''}):
        return BudgetSimulatorV45(periods=10, mesures=copy.deepcopy(mesures), annee_debut=2028).simulate()


def test_mille_pour_cent_d_effort_a_l_hopital_est_ramene_a_cent_et_signale():
    """Le cas du constat M4, au contrat du site : 1 000 est ramené à 100 (même trajectoire qu'à 100), le résultat
    est déclaré non valide et l'écrêtage figure dans ``report.leviers_ecretes`` ; en mode strict, refus."""
    trop = dict(BUDGET_VOTE, sante={'effort_hopital': 1000, 'effort_ambu': 20, 'effort_prev_org': 10})
    plein = dict(BUDGET_VOTE, sante={'effort_hopital': 100, 'effort_ambu': 20, 'effort_prev_org': 10})
    df_trop, _, rep_trop = _simuler(trop)
    df_plein, _, rep_plein = _simuler(plein)
    assert rep_plein['valid'] is True
    assert rep_trop['valid'] is False
    ecrete = [e for e in rep_trop['leviers_ecretes'] if e.get('levier') == 'sante.effort_hopital']
    assert ecrete and ecrete[0]['demande'] == 1000 and ecrete[0]['applique'] == 100.0, rep_trop['leviers_ecretes']
    assert ecrete[0]['borne'] == [0.0, 100.0] and ecrete[0]['motif'] == 'domaine', ecrete
    assert df_trop['Dette/PIB %'].tolist() == df_plein['Dette/PIB %'].tolist()
    with patch.dict(os.environ, {'BUDGETLAB_STRICT': '1'}), pytest.raises(ExceptionGroup):
        BudgetSimulatorV45(periods=10, mesures=copy.deepcopy(trop), annee_debut=2028).simulate()
