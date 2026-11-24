"""Calendrier « valeurs » sur le taux des cotisations patronales (décision du mainteneur du 24/11/2026).

``cotisations_patronales.taux`` admet, en plus de « plein » et « rampe », la forme « valeurs » : le niveau de CHAQUE
année, du début à une année ≤ 2032, sans lacune, dans le domaine du curseur ; ensuite la valeur du programme. Motif :
une baisse dont une part s'applique en entier dès la première année et l'autre au rythme d'autres mesures n'est ni
« plein » ni une rampe régulière (cas et source : docs/METHODOLOGIE.md, « Calendrier du taux des cotisations
patronales »). Les trois autres clés
de la famille (``PROFILS_TAUX_ET_NIVEAUX``) restent en « plein » et « rampe ».

Aucune équation ne change : les mesures de chaque année passent par le chemin des autres calendriers
(``_mesures_profilees``), d'où l'égalité AU BIT avec une rampe aux mêmes valeurs. Les effets ponctuels du handler
(``handlers/competitivite.py``) sont émis en incréments (``simulator._effet_ponctuel``) :
- chômage et emploi ne lisent que le taux : leur cumul vaut l'effet du palier, quel que soit le chemin ;
- compétitivité lit aussi la masse salariale nominale de l'année : chaque pas est pesé par la masse de son année,
  le cumul dépend du chemin (limite « Effets ponctuels sous un calendrier » de METHODOLOGIE). Sur un chemin
  monotone, l'écart reste entre celui de « plein » et celui du pas le plus tardif ; un aller-retour laisserait un effet
  sans mesure. D'où la règle propre à cette clé : le chemin droit en vigueur → valeurs → valeur du programme va dans un
  seul sens (paliers égaux admis), sinon 422 en strict, entrée ignorée et correction tracée en tolérant.

Données : ``P`` et ``VALEURS`` reprennent le calendrier du cas qui a motivé la décision (docs/METHODOLOGIE.md,
« Calendrier du taux des cotisations patronales ») ; toutes les autres valeurs sont des données de test.
"""
import copy

import pytest

import budget_simulator.engine.cadre as cadre
from budget_simulator.simulator import BudgetSimulatorV45

from cadre_harness import egalite_bit_a_bit, impacts_par_annee, simuler

CLE = 'cotisations_patronales.taux'
LEVIER, PARAM = CLE.split('.')
DEBUT = 2028
DROIT = 0.27
# Calendrier du cas qui a motivé la décision : baisse de 0,0162 point de taux, 13/25 de l'écart la première année,
# puis 3/25 par an jusqu'en 2032.
P = 0.2538
VALEURS = {'2028': 0.261576, '2029': 0.259632, '2030': 0.257688, '2031': 0.255744, '2032': 0.2538}
# Les trois autres clés de la famille, à une valeur de leur domaine (données de la release E).
AUTRES = {'cotisations_salariales.baisse_points': 6.0, 'education.salaires': 12.0, 'chomage_alloc.montant': 30.0}
CANAUX_DU_TAUX_SEUL = ('chomage', 'emploi')


def _programme(cle=CLE, valeur=P):
    levier, param = cle.split('.')
    return {levier: {param: valeur}}


def _preparer(profil, valeur=P, debut=DEBUT, strict=True, corrections=None, avis=None, cle=CLE):
    return cadre.CadreTemporel.preparer(_programme(cle, valeur), debut, profils={cle: copy.deepcopy(profil)},
                                        strict=strict, warned=set(), corrections=corrections, avis=avis)


def _taux(c, annee):
    return c.mesures_de_l_annee(annee)[LEVIER][PARAM]


def _valeurs(valeurs=VALEURS):
    return {'forme': 'valeurs', 'valeurs': dict(valeurs)}


class _ReleveDuTaux(BudgetSimulatorV45):
    """Relève, à chaque appel du handler dans le monde du programme de la composition, l'année, le taux reçu et les
    impacts rendus (simulation principale seulement : la simulation de référence est une autre instance)."""

    def _apply_cotisations_patronales(self, measure, params, year, *args):
        sortie = super()._apply_cotisations_patronales(measure, params, year, *args)
        if self._monde_actif == 'programme' and not getattr(self, '_est_reference', False):
            self.__dict__.setdefault('releves', []).append((year, params['taux'], copy.deepcopy(sortie[2])))
        return sortie


# --- 1. Forme admise pour cette clé seulement -----------------------------------------------------------------------

def test_valeurs_admise_pour_le_taux_des_cotisations_patronales_seulement():
    assert CLE in cadre.PROFILS_TAUX_ET_NIVEAUX
    assert cadre.PROFILS_TAUX_A_VALEURS == {CLE}
    assert cadre.FORMES_ADMISES[CLE] == ('plein', 'rampe', 'valeurs')
    assert set(AUTRES) == cadre.PROFILS_TAUX_ET_NIVEAUX - {CLE}
    for cle in AUTRES:
        assert cadre.FORMES_ADMISES[cle] == ('plein', 'rampe'), cle


@pytest.mark.parametrize('strict', [True, False], ids=['strict', 'tolerant'])
def test_valeurs_acceptee_en_strict_et_en_tolerant(strict):
    corrections, avis = {}, {}
    c = _preparer(_valeurs(), strict=strict, corrections=corrections, avis=avis)
    assert not corrections and not avis, (corrections, avis)
    assert c.etat.profils[CLE].forme == 'valeurs'
    publie = c.rapport_profils()[CLE]
    assert publie['forme'] == 'valeurs' and publie['valeurs'] == VALEURS and publie['origine'] == DEBUT


@pytest.mark.parametrize('cle', sorted(AUTRES))
def test_valeurs_refusee_pour_les_trois_autres_cles_avec_le_message_existant(cle):
    message = (f"{cle} : forme « valeurs » non admise pour un taux ou un niveau (admises : plein, rampe ; une "
               f"réforme de niveau ne s'annule pas l'année suivante)")
    profil = {'forme': 'valeurs', 'valeurs': {'2028': AUTRES[cle]}}
    with pytest.raises(cadre.ProfilInvalide) as refus:
        _preparer(profil, valeur=AUTRES[cle], cle=cle)
    assert message in str(refus.value)
    corrections = {}
    c = _preparer(profil, valeur=AUTRES[cle], cle=cle, strict=False, corrections=corrections)
    assert any(message in texte for texte in corrections.values()), corrections
    assert cle not in c.etat.profils


# --- 2. Égalité au bit avec une rampe aux mêmes valeurs -----------------------------------------------------------

@pytest.mark.parametrize('debut', [2027, 2028, 2030])
def test_valeurs_d_une_rampe_egales_au_bit_a_la_rampe(debut):
    """Aucune équation nouvelle : « valeurs » aux valeurs appliquées par une rampe donne les mêmes sorties AU BIT
    (deux tableaux et ``measure_impacts`` de chaque année)."""
    programme = _programme()
    rampe = simuler(programme, annee_debut=debut, profils={CLE: {'forme': 'rampe'}}, strict=True)
    appliquees = rampe[2]['cadre']['profils'][CLE]['valeurs']
    assert len(set(appliquees.values())) == 2032 - debut + 1, ('NON_VACUITE', appliquees)
    datees = simuler(programme, annee_debut=debut, strict=True, profils={CLE: _valeurs(appliquees)})
    assert datees[2]['valid'] is True, datees[2]['warnings']
    assert datees[2]['cadre']['profils'][CLE]['valeurs'] == appliquees
    egalite_bit_a_bit(rampe, datees, libelle=f'{CLE} {debut}')


# --- 3. Le cas qui a motivé la décision ---------------------------------------------------------------------------

def test_le_niveau_de_chaque_annee_est_la_valeur_donnee_puis_celle_du_programme():
    c = _preparer(_valeurs())
    for an in range(DEBUT, 2038):
        assert _taux(c, an) == (VALEURS[str(an)] if an <= 2032 else P), an


def test_le_handler_lit_la_valeur_de_chaque_annee():
    """Taux reçu par le handler, année par année, dans le monde du programme : la valeur donnée, puis celle du
    programme ; une seule lecture par année."""
    _, _, rapport, sim = simuler(_programme(), strict=True, classe=_ReleveDuTaux, annee_debut=DEBUT,
                                 profils={CLE: _valeurs()})
    assert rapport['valid'] is True, rapport['warnings']
    lus = {}
    for an, taux, _ in sim.releves:
        assert an not in lus, ('deux lectures', an)
        lus[an] = taux
    assert lus == {an: VALEURS[str(an)] if an <= 2032 else P for an in range(DEBUT, DEBUT + 10 - 2)}, lus


def _cumul(rapport, canal):
    return sum((i.get(LEVIER) or {}).get(canal, 0.0) for i in impacts_par_annee(rapport).values())


def test_effets_ponctuels_du_taux_seul_cumul_egal_a_plein():
    """Chômage et emploi ne lisent que le taux : sous « valeurs » (pas inégaux), leurs incréments ont pour somme
    l'effet du palier qu'émet « plein » de la valeur finale ; un incrément chaque année de 2028 à 2032, rien
    ensuite."""
    plein = simuler(_programme(), annee_debut=DEBUT, strict=True)
    datees = simuler(_programme(), annee_debut=DEBUT, strict=True, profils={CLE: _valeurs()})
    imp = impacts_par_annee(datees[2])
    for canal in CANAUX_DU_TAUX_SEUL:
        cumul_plein, cumul_valeurs = _cumul(plein[2], canal), _cumul(datees[2], canal)
        assert cumul_plein != 0.0, ('NON_VACUITE', canal)
        assert cumul_valeurs == pytest.approx(cumul_plein, rel=1e-12, abs=1e-15), (canal, cumul_valeurs, cumul_plein)
        emis = [(imp.get(a, {}).get(LEVIER) or {}).get(canal, 0.0) for a in range(DEBUT, 2036)]
        assert all(x != 0.0 for x in emis[:5]) and all(x == 0.0 for x in emis[5:]), (canal, emis)
        # Premier pas = 13/25 de l'effet du palier, chacun des suivants 3/25.
        assert emis[0] == pytest.approx(cumul_plein * 13 / 25, rel=1e-9), (canal, emis)
        for x in emis[1:5]:
            assert x == pytest.approx(cumul_plein * 3 / 25, rel=1e-9), (canal, emis)


def test_effet_ponctuel_de_competitivite_pese_chaque_pas_a_la_masse_de_son_annee():
    """Compétitivité : chaque année, −0,020 × masse salariale de l'année × (taux de l'année − taux de l'année
    précédente), la masse étant celle que lit le handler (recette = (taux − 0,27) × masse). Le cumul dépend donc du
    chemin : sous « valeurs », plus haut que « plein » (les pas tardifs sont pesés par une masse plus grande) et plus
    bas que la rampe (52 % du pas dès la première année contre 20 %). Écart mesuré le 24/11/2026, moteur de la vague
    de novembre : +3,1 % (rampe : +5,1 %), dit dans METHODOLOGIE."""
    _, _, rapport, sim = simuler(_programme(), strict=True, classe=_ReleveDuTaux, annee_debut=DEBUT,
                                 profils={CLE: _valeurs()})
    precedent = DROIT
    for an, taux, impacts in sim.releves:
        masse = impacts['recettes'] / (taux - DROIT)
        assert impacts['competitivite'] == pytest.approx(-0.020 * masse * (taux - precedent), rel=1e-9, abs=1e-15), an
        precedent = taux
    plein = simuler(_programme(), annee_debut=DEBUT, strict=True)
    rampe = simuler(_programme(), annee_debut=DEBUT, strict=True, profils={CLE: {'forme': 'rampe'}})
    cumuls = {nom: _cumul(sortie[2], 'competitivite')
              for nom, sortie in (('plein', plein), ('valeurs', (None, None, rapport)), ('rampe', rampe))}
    assert 0.0 < cumuls['plein'] < cumuls['valeurs'] < cumuls['rampe'], cumuls
    assert cumuls['valeurs'] / cumuls['plein'] - 1 == pytest.approx(0.031, abs=0.005), cumuls
    assert cumuls['rampe'] / cumuls['plein'] - 1 == pytest.approx(0.051, abs=0.005), cumuls


# --- 4. Validation : strict 422, tolérant entrée ignorée et tracée --------------------------------------------------

DEFAUTS = {
    'année manquante': {'2028': 0.26, '2030': 0.255},
    'première année après le début': {'2029': 0.26},
    'année après 2032': {str(a): 0.26 for a in range(2028, 2034)},
    'valeur au-dessus du domaine': {'2028': 0.36},
    'valeur sous le domaine': {'2028': 0.10},
    'valeur texte': {'2028': '0.26'},
    'valeur booléenne': {'2028': True},
    'valeurs non objet': [0.26, 0.255],
    # Chemin qui ne va pas dans un seul sens du droit en vigueur (0,27) à la valeur du programme (0,2538) :
    'pas qui recule': {'2028': 0.26, '2029': 0.265, '2030': 0.255},
    'retour au droit en vigueur': {'2028': 0.26, '2029': 0.27},
    'valeur au-delà de celle du programme': {'2028': 0.26, '2029': 0.25},
    'première valeur du mauvais côté du droit': {'2028': 0.28, '2029': 0.26},
}
MOTS = {'pas qui recule': 'sens', 'retour au droit en vigueur': 'sens',
        'valeur au-delà de celle du programme': 'sens', 'première valeur du mauvais côté du droit': 'sens',
        'valeur au-dessus du domaine': 'hors du domaine', 'valeur sous le domaine': 'hors du domaine'}


def _profil_brut(nom):
    return {'forme': 'valeurs', 'valeurs': copy.deepcopy(DEFAUTS[nom])}


@pytest.mark.parametrize('nom', sorted(DEFAUTS))
def test_defaut_refuse_en_strict(nom):
    with pytest.raises(cadre.ProfilInvalide, match=CLE.replace('.', r'\.')) as refus:
        _preparer(_profil_brut(nom))
    if nom in MOTS:
        assert MOTS[nom] in str(refus.value), str(refus.value)


@pytest.mark.parametrize('nom', sorted(DEFAUTS))
def test_defaut_ignore_et_trace_en_tolerant_le_programme_s_applique_chaque_annee(nom):
    corrections = {}
    c = _preparer(_profil_brut(nom), strict=False, corrections=corrections)
    assert any(CLE in texte for texte in corrections.values()), corrections
    assert CLE not in c.etat.profils and CLE not in c.rapport_profils()
    assert [_taux(c, a) for a in range(DEBUT, 2036)] == [P] * 8


@pytest.mark.parametrize('valeurs, p', [
    ({'2028': 0.27, '2029': 0.26, '2030': 0.26, '2031': 0.2538}, P),     # départ au droit, palier, cible avant 2032
    ({'2028': 0.26, '2029': 0.26}, P),                                    # palier, puis la valeur du programme
    ({'2028': 0.28, '2029': 0.29, '2030': 0.30}, 0.30),                   # hausse, un seul sens
    ({'2028': 0.28, '2029': 0.29}, 0.31),                                 # hausse, la valeur du programme ensuite
], ids=['baisse-palier-cible-2031', 'baisse-palier', 'hausse', 'hausse-puis-programme'])
def test_chemins_dans_un_seul_sens_admis(valeurs, p):
    corrections = {}
    c = _preparer(_valeurs(valeurs), valeur=p, strict=True, corrections=corrections)
    assert not corrections
    for an in range(DEBUT, 2036):
        assert _taux(c, an) == valeurs.get(str(an), p), an


def test_hausse_qui_recule_refusee():
    with pytest.raises(cadre.ProfilInvalide, match='sens'):
        _preparer(_valeurs({'2028': 0.29, '2029': 0.28}), valeur=0.30)


# Clés JSON dans un ordre qui n'est pas celui des années : dans l'ordre des clés, 0,26 → 0,255 → 0,2538 va dans un
# seul sens ; dans l'ordre des années, 0,255 (2028) → 0,26 (2029) recule. La règle suit les années (contre-vérification
# du lot : un contrôle dans l'ordre des clés laissait passer ce chemin).
CLES_NON_TRIEES = {'2029': 0.26, '2028': 0.255, '2030': 0.2538}


def test_cles_non_triees_le_sens_se_lit_dans_l_ordre_des_annees_strict():
    assert list(CLES_NON_TRIEES) != sorted(CLES_NON_TRIEES)
    with pytest.raises(cadre.ProfilInvalide, match='sens') as refus:
        _preparer(_valeurs(CLES_NON_TRIEES))
    assert '0.255 (2028) à 0.26 (2029)' in str(refus.value), str(refus.value)


def test_cles_non_triees_le_sens_se_lit_dans_l_ordre_des_annees_tolerant():
    corrections = {}
    c = _preparer(_valeurs(CLES_NON_TRIEES), strict=False, corrections=corrections)
    assert any(CLE in texte and 'sens' in texte for texte in corrections.values()), corrections
    assert CLE not in c.etat.profils and CLE not in c.rapport_profils()
    assert [_taux(c, a) for a in range(DEBUT, 2036)] == [P] * 8


def test_cles_non_triees_dans_le_bon_ordre_des_annees_admises_et_appliquees_par_annee():
    """Mêmes années, clés dans le désordre, chemin qui ne recule pas dans l'ordre des années : admis, et chaque année
    reçoit SA valeur ; publié dans l'ordre des années."""
    valeurs = {'2030': 0.255, '2028': 0.26, '2029': 0.258}
    c = _preparer(_valeurs(valeurs))
    assert [_taux(c, a) for a in range(DEBUT, 2034)] == [0.26, 0.258, 0.255, P, P, P]
    assert list(c.rapport_profils()[CLE]['valeurs']) == [str(a) for a in range(DEBUT, 2033)]


def test_recul_refuse_avec_un_debut_en_2030():
    with pytest.raises(cadre.ProfilInvalide, match='sens'):
        _preparer(_valeurs({'2030': 0.26, '2031': 0.265}), debut=2030)


def test_premiere_valeur_au_droit_origine_publiee_et_cumuls_exacts():
    """Première valeur égale au droit en vigueur : l'origine publiée est la première année qui s'en écarte ; les
    incréments de chômage et d'emploi partent de cette année-là, et leur cumul vaut toujours l'effet du palier."""
    profil = _valeurs({'2028': DROIT, '2029': 0.26, '2030': 0.26})
    datees = simuler(_programme(), annee_debut=DEBUT, strict=True, profils={CLE: profil})
    plein = simuler(_programme(), annee_debut=DEBUT, strict=True)
    assert datees[2]['valid'] is True, datees[2]['warnings']
    assert datees[2]['cadre']['profils'][CLE]['origine'] == 2029
    imp = impacts_par_annee(datees[2])
    for canal in CANAUX_DU_TAUX_SEUL:
        assert (imp.get(2028, {}).get(LEVIER) or {}).get(canal, 0.0) == 0.0, canal
        assert (imp.get(2029, {}).get(LEVIER) or {}).get(canal, 0.0) != 0.0, canal
        assert _cumul(datees[2], canal) == pytest.approx(_cumul(plein[2], canal), rel=1e-12, abs=1e-15), canal


GEANT = '1' + '0' * 400   # entier JSON trop grand pour un flottant


def test_entier_geant_en_valeur_du_programme_laisse_a_la_porte_d_entree(monkeypatch):
    """La règle du sens ne lit pas une valeur du programme non finie (``_est_fini``) : un entier JSON de 401 chiffres
    n'y lève plus OverflowError (HTTP 500) ; la porte d'entrée des valeurs le traite comme tout nombre non fini :
    422 en strict, valeur retirée et ``report.valid = false`` en tolérant."""
    assert cadre._valeurs_qui_reviennent({CLE: cadre.Profil('valeurs', valeurs=((2028, 0.26),))},
                                         _programme(valeur=int(GEANT)), {LEVIER: {PARAM: DROIT}}) == {}
    corps = ('{"periods":10,"annee_debut":%d,"mesures":{"%s":{"%s":%s}},"profils":{"%s":{"forme":"valeurs",'
             '"valeurs":{"2028":0.26}}}}' % (DEBUT, LEVIER, PARAM, GEANT, CLE))
    client = _client()
    monkeypatch.setenv('BUDGETLAB_STRICT', '1')
    r = client.post('/simulate', content=corps, headers={'content-type': 'application/json'})
    assert r.status_code == 422, r.text[:300]
    monkeypatch.setenv('BUDGETLAB_STRICT', '')
    r = client.post('/simulate', content=corps, headers={'content-type': 'application/json'})
    assert r.status_code == 200, r.text[:300]
    assert r.json()['report']['valid'] is False


def _client():
    import importlib.util
    from pathlib import Path
    from fastapi.testclient import TestClient
    spec = importlib.util.spec_from_file_location('api_calendrier_patronales',
                                                  Path(__file__).absolute().parent.parent / 'api.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return TestClient(module.app, raise_server_exceptions=False)


def _corps(profil):
    return {'periods': 10, 'annee_debut': DEBUT, 'mesures': _programme(), 'profils': {CLE: profil}}


def test_api_accepte_et_publie_les_valeurs(monkeypatch):
    monkeypatch.setenv('BUDGETLAB_STRICT', '1')
    r = _client().post('/simulate', json=_corps(_valeurs()))
    assert r.status_code == 200, r.text[:500]
    assert r.json()['report']['valid'] is True
    publie = r.json()['cadre']['profils'][CLE]
    assert publie['forme'] == 'valeurs' and publie['valeurs'] == VALEURS


@pytest.mark.parametrize('nom', ['année manquante', 'année après 2032', 'valeur au-dessus du domaine',
                                 'valeur texte', 'pas qui recule', 'retour au droit en vigueur'])
def test_api_422_en_strict_valid_false_en_tolerant(nom, monkeypatch):
    client = _client()
    monkeypatch.setenv('BUDGETLAB_STRICT', '1')
    r = client.post('/simulate', json=_corps(_profil_brut(nom)))
    assert r.status_code == 422, r.text[:500]
    monkeypatch.setenv('BUDGETLAB_STRICT', '')
    r = client.post('/simulate', json=_corps(_profil_brut(nom)))
    if r.status_code == 422:
        # Forme mal écrite (type) : refusée par le schéma de la requête dans les deux modes, comme pour tout profil.
        assert nom == 'valeur texte', r.text[:500]
        return
    assert r.status_code == 200, r.text[:500]
    rapport = r.json()['report']
    assert rapport['valid'] is False
    assert any(CLE in str(w) for w in rapport['warnings']), rapport['warnings']
    assert CLE not in r.json()['cadre']['profils']


# --- 5. Mode historique : inchangé ----------------------------------------------------------------------------------

def test_mode_historique_refuse_le_calendrier_et_reste_inchange_au_bit():
    """Sans année de début (mode historique), aucun calendrier : strict, refus ; tolérant, calendrier ignoré et
    sorties identiques AU BIT à la même requête sans calendrier."""
    with pytest.raises(cadre.ProfilInvalide):
        cadre.CadreTemporel.preparer(_programme(), None, strict=True, profils={CLE: _valeurs()})
    sans = simuler(_programme())
    avec = simuler(_programme(), profils={CLE: _valeurs()})
    assert avec[2]['valid'] is False and sans[2]['valid'] is True
    egalite_bit_a_bit(sans, avec, libelle='historique')
