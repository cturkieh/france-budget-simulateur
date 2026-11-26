"""Âge de la retraite au rythme qu'un programme écrit : part « tout de suite » et durée de la montée.

Décision du mainteneur du 26/11/2026 : chaque programme reçoit le rythme qu'il écrit ; quand rien n'est écrit, la
règle commune (l'écart à la loi de l'année compté par cinquièmes : 20 % l'année de début, en entier la cinquième) ;
aucun bouton ni mode en plus pour le visiteur du simulateur, dont le curseur garde la règle commune. Le moteur sait
désormais faire deux choses de plus, que seul l'encodage d'un programme pose :

1. ``retraites.age_immediat`` (A1) : l'écart à la loi de l'année jusqu'à cet âge compte EN ENTIER dès l'année de
   début (pensions : effet plein ; offre de travail et chômage : profils du COR sans délai de progressivité,
   ``ABSORPTION_OFFRE_SENIORS`` et ``RESORPTION_CHOMAGE_SENIORS``) ; le reste, ``age_depart − A1``, suit la montée.
   Seulement pour une BAISSE : A1 au plus égal à la loi de l'année de début, au moins égal à l'âge posé ; exige un
   âge posé (Cour des comptes, février 2025, annexe n° 3 : un trimestre retiré d'un coup, effet entier dès la
   première année ; pour une hausse d'un coup, les sources divergent et aucun programme ne l'écrit : refusée).
2. ``retraites.age_annees_montee`` (N, 2 à 10) : la partie progressive de l'écart d'âge atteint son plein effet en N
   années (un N-ième par an) au lieu de cinq ; ``retraites.duree_annees_montee`` fait de même pour la durée de
   cotisation. N REMPLACE les cinquièmes, il ne s'y multiplie jamais (erreur du lot écarté du 25/11/2026 : deux
   montées empilées). Absent ou 5 : la règle commune, au bit.

Les valeurs attendues sont recalculées ici depuis les tables publiées de ``constants.py`` et la loi de l'année, par
une formule écrite indépendamment de ``_seniors`` ; jamais recopiées du moteur.
"""
import copy
import importlib.util
import math
import re
from pathlib import Path

import pytest

from budget_simulator import _seniors
from budget_simulator.constants import (
    ABSORPTION_OFFRE_SENIORS,
    CHOMAGE_SENIORS_PIC,
    FUITE_SOCIALE_RESIDUELLE,
    OFFRE_SENIORS_PIB_NIVEAU_LT,
    PARAM_DOMAINS,
    PHASING_CHOMAGE_SENIORS,
    PHASING_OFFRE_SENIORS,
    PHASING_RETRAITES_5ANS,
    POLICY_START_YEAR,
    RESORPTION_CHOMAGE_SENIORS,
    RETRAITES_COEFF_AGE_MD_EUR,
    RETRAITES_COEFF_DUREE_MD_EUR,
    RETRAITES_REF_DUREE_ANS,
    retraites_ref_age_ans,
)
from budget_simulator.engine._param_domain import EntreeInvalide, ParametreIgnore, ValeurInvalide
from budget_simulator.simulator import BudgetSimulatorV45

from cadre_harness import egalite_bit_a_bit, simuler

RACINE = Path(__file__).resolve().parent.parent
DEBUT = 2028
ANNEES = tuple(range(DEBUT, 2036))
LOI = {'age_suit_la_loi': 1}
CORRIGEE = 'Entrée ou sortie corrigée'
NOUVELLES = ('age_immediat', 'age_annees_montee', 'duree_annees_montee')
CLES_AGE = ('age_immediat', 'age_annees_montee')
GEANT = 10 ** 400
# Un an d'écart d'âge, net de la fuite vers les autres prestations (Md€) : le montant publié sous `age_depart`.
NET = RETRAITES_COEFF_AGE_MD_EUR * (1 - FUITE_SOCIALE_RESIDUELLE)
REGLE_COMMUNE = PHASING_RETRAITES_5ANS.index(1.0) + 1  # 5 ans, lu dans la table publiée
# Dernière année de début où un rythme écrit est compté tel qu'écrit (dérivée du droit en vigueur : 2028).
LIMITE = _seniors.annee_debut_max_du_rythme_de_l_age()


# --- Formule attendue, écrite indépendamment du moteur ------------------------------------------------------------

def _table(table, k):
    return 0.0 if k < 0 else table[min(k, len(table) - 1)]


def _generations(k, n):
    """Part des générations entrées k années après l'année de début : cinquièmes (table publiée) ou N-ièmes."""
    if n is None or n == REGLE_COMMUNE:
        return _table(PHASING_RETRAITES_5ANS, k)
    return 0.0 if k < 0 else min(1.0, (k + 1) / n)


def _part(canal, k, n, immediate):
    if immediate:
        return {'pensions': 0.0 if k < 0 else 1.0,
                'offre': _table(ABSORPTION_OFFRE_SENIORS, k),
                'chomage': _table(RESORPTION_CHOMAGE_SENIORS, k)}[canal]
    if n is None or n == REGLE_COMMUNE:
        return _table({'pensions': PHASING_RETRAITES_5ANS, 'offre': PHASING_OFFRE_SENIORS,
                       'chomage': PHASING_CHOMAGE_SENIORS}[canal], k)
    g = _generations(k, n)
    return {'pensions': g, 'offre': _table(ABSORPTION_OFFRE_SENIORS, k) * g,
            'chomage': _table(RESORPTION_CHOMAGE_SENIORS, k) * g}[canal]


def ecart_compte(canal, age, annee, debut, immediat=None, n=None):
    """Écart d'âge compté l'année ``annee`` pour un canal (années) : (A1 − loi) × part pleine + (âge − A1) × montée."""
    k = annee - debut
    loi = retraites_ref_age_ans(annee)
    if immediat is None:
        return (age - loi) * _part(canal, k, n, False)
    return (immediat - loi) * _part(canal, k, None, True) + (age - immediat) * _part(canal, k, n, False)


def _bloc(age=None, immediat=None, n=None, **autres):
    bloc = dict(autres)
    if age is not None:
        bloc['age_depart'] = age
    if immediat is not None:
        bloc['age_immediat'] = immediat
    if n is not None:
        bloc['age_annees_montee'] = n
    return bloc


def _groupe(rapport, annee, groupe='retraites'):
    for ligne in rapport['measure_impacts_by_year']:
        if ligne['Année'] == annee:
            return ligne.get(groupe) or {}
    raise AssertionError(f"année {annee} absente des impacts")


def _age_publie(rapport, annee):
    """Montant publié sous `age_depart` (Md€, positif = économie, net de la fuite)."""
    return _groupe(rapport, annee).get('par_levier', {}).get('age_depart', 0.0)


def _tableaux(sortie):
    df, det = sortie[0], sortie[1]
    return ({c: list(df[c]) for c in df.columns}, {c: list(det[c]) for c in det.columns})


def _handler(params, annee, debut=DEBUT):
    """(Δ dépenses, impacts) du handler retraites seul, horloge du levier à ``debut``."""
    sim = BudgetSimulatorV45(mesures={})
    sim._origines_courantes = {} if debut == POLICY_START_YEAR else {'retraites': debut}
    delta, _, impacts = sim._apply_retraites({}, dict(params), annee, 3000.0, 0.015, 0.075)
    return delta, impacts


# Cas couverts par les propriétés : (âge posé, part tout de suite, durée de la montée), tous admis au début 2028.
CAS = [
    (62.0, 62.0, None),     # baisse tout de suite
    (60.0, 62.0, None),     # deux marches : 62 tout de suite, puis 60 par cinquièmes
    (61.5, 62.75, None),    # part tout de suite non ronde, sous la loi de 2028
    (65.0, None, 4),        # hausse en quatre ans
    (65.0, None, 10),       # hausse en dix ans
    (67.0, None, 2),        # bornes du domaine
    (60.0, 62.0, 10),       # tout de suite, puis le reste en dix ans
    (62.0, 63.0, 3),        # part tout de suite égale à la loi de 2028
]
IDS = [f"{a}-{i}-{n}" for a, i, n in CAS]


# --- 1. Clés absentes : la règle d'aujourd'hui, au bit --------------------------------------------------------------

@pytest.mark.parametrize('canal', ['pensions', 'offre', 'chomage'])
def test_sans_rythme_un_seul_terme_celui_de_la_regle_commune(canal):
    """Sans clé de rythme, la fonction unique rend UN terme : l'écart de l'année et la part de la table publiée, au
    bit (ce sont les termes que les quatre canaux multipliaient avant ce lot)."""
    tables = {'pensions': PHASING_RETRAITES_5ANS, 'offre': PHASING_OFFRE_SENIORS, 'chomage': PHASING_CHOMAGE_SENIORS}
    for ouverture in (POLICY_START_YEAR, 2027, DEBUT, 2030):
        for annee in range(POLICY_START_YEAR, 2041):
            for ecart in (-4.0, -1.25, 0.0, 0.3, 2.0, 63.123 - 64.0):
                for rythme in (None, _seniors.RythmeAge(None, None, None), _seniors.RythmeAge(65.0, None, None),
                               _seniors.RythmeAge(65.0, None, REGLE_COMMUNE)):
                    termes = _seniors.termes_ecart_age(canal, ecart, annee, ouverture, rythme)
                    assert termes == ((ecart, _table(tables[canal], annee - ouverture)),), (annee, ouverture)


@pytest.mark.parametrize('strict', [False, True], ids=['tolerant', 'strict'])
@pytest.mark.parametrize('debut', [None, 2027, DEBUT, 2030, 2032], ids=['historique', '2027', '2028', '2030', '2032'])
def test_cinq_ans_ecrits_identiques_au_bit_a_l_absence(debut, strict):
    """N = 5 est la règle commune : âge et durée, mêmes tableaux au bit que les clés absentes."""
    for age in (60.0, 62.0, 64.25, 65.0, 67.0):
        bloc = {'age_depart': age, 'duree_cotisation': 44.0, 'indexation': 0.9}
        avec = simuler({'retraites': {**bloc, 'age_annees_montee': 5, 'duree_annees_montee': 5.0}},
                       strict=strict, annee_debut=debut)
        sans = simuler({'retraites': dict(bloc)}, strict=strict, annee_debut=debut)
        assert avec[2]['valid'] is True, avec[2]['warnings']
        egalite_bit_a_bit(avec, sans, libelle=f"{age} {debut}")


def test_la_regle_commune_vaut_cinq_ans():
    assert REGLE_COMMUNE == 5
    assert _seniors.RETRAITES_ANNEES_MONTEE_REGLE_COMMUNE == REGLE_COMMUNE


# --- 2 à 4. Formules : tout de suite, deux marches, durée de la montée ----------------------------------------------

@pytest.mark.parametrize('age,immediat,n', CAS, ids=IDS)
def test_pensions_publiees_suivent_la_formule_chaque_annee(age, immediat, n):
    """Mode cadre 2028 (contrat du site) : le montant publié sous `age_depart` vaut, chaque année,
    6,0 Md€ × (1 − fuite) × [(A1 − loi) + (âge − A1) × montée] (ou (âge − loi) × montée sans A1)."""
    _, _, rapport, _ = simuler({'retraites': _bloc(age, immediat, n)}, annee_debut=DEBUT)
    assert rapport['valid'] is True, rapport['warnings']
    for annee in ANNEES:
        attendu = NET * ecart_compte('pensions', age, annee, DEBUT, immediat, n)
        assert _age_publie(rapport, annee) == pytest.approx(attendu, abs=1e-9), annee


@pytest.mark.parametrize('age', [60.0, 61.5, 62.0, 62.75, 63.0])
def test_tout_de_suite_l_ecart_entier_des_l_annee_de_debut(age):
    """A1 = âge posé (≤ loi de 2028) : l'écart à la loi de chaque année compte en entier dès 2028, sans montée."""
    _, _, rapport, _ = simuler({'retraites': _bloc(age, age)}, annee_debut=DEBUT)
    assert rapport['valid'] is True, rapport['warnings']
    for annee in ANNEES:
        assert _age_publie(rapport, annee) == pytest.approx(NET * (age - retraites_ref_age_ans(annee)), abs=1e-9)


def test_deux_marches_rejoignent_la_regle_commune_a_la_fin_de_la_montee():
    """60 ans dont 62 tout de suite : plus coûteux que la règle commune de 2028 à 2031, égal dès 2032 (la montée de
    la seconde marche est alors pleine, comme celle de la règle commune)."""
    _, _, deux, _ = simuler({'retraites': _bloc(60.0, 62.0)}, annee_debut=DEBUT)
    _, _, commun, _ = simuler({'retraites': _bloc(60.0)}, annee_debut=DEBUT)
    for annee in range(DEBUT, 2032):
        assert _age_publie(deux, annee) < _age_publie(commun, annee) - 0.5, annee
    for annee in range(2032, 2036):
        assert _age_publie(deux, annee) == pytest.approx(_age_publie(commun, annee), abs=1e-9), annee


@pytest.mark.parametrize('n', [2, 3, 4, 6, 7, 10])
def test_montee_en_n_annees_remplace_les_cinquiemes(n):
    """65 ans en N années : un N-ième par an, en entier la N-ième (2027 + N), jamais un produit avec les cinquièmes."""
    _, _, rapport, _ = simuler({'retraites': _bloc(65.0, None, n)}, annee_debut=DEBUT)
    for annee in ANNEES:
        k = annee - DEBUT
        attendu = NET * (65.0 - retraites_ref_age_ans(annee)) * min(1.0, (k + 1) / n)
        assert _age_publie(rapport, annee) == pytest.approx(attendu, abs=1e-9), (n, annee)
        empile = NET * (65.0 - retraites_ref_age_ans(annee)) * min(1.0, (k + 1) / n) * _table(PHASING_RETRAITES_5ANS, k)
        if k < 4 and n < 9:
            assert abs(_age_publie(rapport, annee) - empile) > 0.05, (n, annee)


# --- 5. Les quatre canaux alignés chaque année ---------------------------------------------------------------------

@pytest.mark.parametrize('debut', [POLICY_START_YEAR, 2027, DEBUT, 2030], ids=['historique', '2027', '2028', '2030'])
@pytest.mark.parametrize('age,immediat,n', CAS, ids=IDS)
def test_quatre_canaux_alignes_chaque_annee(age, immediat, n, debut):
    """Pensions, fuite sociale (handler), offre de travail et chômage (moteur) partent des MÊMES composantes de
    l'année : même âge posé, même part tout de suite, même montée, même horloge (l'année de début). Après 2028, les
    quatre ignorent ensemble le rythme écrit (règle commune ; cinq ans écrits sont la règle commune)."""
    if immediat is not None and immediat > retraites_ref_age_ans(debut):
        immediat = retraites_ref_age_ans(debut)  # même cas, admis à cette année de début aussi
    params = _bloc(age, immediat, n, indexation=1.0)
    mesures = {'retraites': dict(params)}
    if debut > LIMITE:
        immediat, n = None, None
    for annee in range(debut, debut + 10):
        delta, impacts = _handler(params, annee, debut)
        brut = RETRAITES_COEFF_AGE_MD_EUR * ecart_compte('pensions', age, annee, debut, immediat, n)
        assert impacts['par_levier']['age_depart'] == pytest.approx(brut * (1 - FUITE_SOCIALE_RESIDUELLE), abs=1e-9)
        assert delta == pytest.approx(-brut + brut * FUITE_SOCIALE_RESIDUELLE, abs=1e-9)
        assert _seniors.offre_seniors_niveau_pib(mesures, annee, debut) == pytest.approx(
            OFFRE_SENIORS_PIB_NIVEAU_LT * ecart_compte('offre', age, annee, debut, immediat, n), abs=1e-15)
        assert _seniors.chomage_seniors_ecart(mesures, annee, debut) == pytest.approx(
            CHOMAGE_SENIORS_PIC * ecart_compte('chomage', age, annee, debut, immediat, n), abs=1e-15)


def test_une_seule_fonction_rend_les_termes_de_chaque_canal():
    """Source unique : le handler et les deux canaux macro appellent `termes_ecart_age` (la même fonction), et le
    handler ne recalcule pas lui-même une montée de l'âge."""
    import inspect
    from budget_simulator.handlers.depenses import DepensesMixin
    sources = {
        'handler': inspect.getsource(DepensesMixin._apply_retraites),
        'offre': inspect.getsource(_seniors.offre_seniors_niveau_pib),
        'chomage': inspect.getsource(_seniors.chomage_seniors_ecart),
    }
    for nom, source in sources.items():
        assert 'termes_ecart_age(' in source, nom
    assert 'PHASING_RETRAITES_5ANS' not in sources['handler']


@pytest.mark.parametrize('debut', [None, DEBUT], ids=['historique', '2028'])
def test_simulation_complete_offre_publiee_suit_la_formule(debut):
    """Bout en bout : la somme des incréments d'offre de travail publiés (`Bonus_Offre_Travail %`) redonne, chaque
    année, le niveau de la formule : 0,80 % × [(A1 − loi) × absorption + (âge − A1) × absorption × montée]."""
    origine = POLICY_START_YEAR if debut is None else debut
    immediat = 62.75 if debut is None else 62.0
    df, det, rapport, _ = simuler({'retraites': _bloc(60.0, immediat, 10)}, annee_debut=debut)
    assert rapport['valid'] is True, rapport['warnings']
    table = df if 'Bonus_Offre_Travail %' in df.columns else det
    increments = table.set_index('Année')['Bonus_Offre_Travail %']
    niveau = 0.0
    for annee in range(POLICY_START_YEAR, 2036):
        niveau += increments[annee] / 100
        attendu = OFFRE_SENIORS_PIB_NIVEAU_LT * ecart_compte('offre', 60.0, annee, origine, immediat, 10)
        assert niveau == pytest.approx(attendu, abs=1e-12), annee


# --- 6. Ordre : tout de suite ≥ règle commune ≥ dix ans, dans le sens de chaque mesure ------------------------------

def test_ordre_des_rythmes_pour_une_baisse():
    """Baisse à 62 ans : le coût compté chaque année est le plus grand tout de suite, puis par cinquièmes, puis en dix
    ans ; égal dès que chaque montée est pleine."""
    sorties = {nom: simuler({'retraites': bloc}, annee_debut=DEBUT)[2] for nom, bloc in (
        ('tout_de_suite', _bloc(62.0, 62.0)), ('commune', _bloc(62.0)), ('dix_ans', _bloc(62.0, None, 10)))}
    for annee in ANNEES:
        a, b, c = (_age_publie(sorties[n], annee) for n in ('tout_de_suite', 'commune', 'dix_ans'))
        assert a <= b + 1e-9 and b <= c + 1e-9, (annee, a, b, c)
        if annee >= DEBUT + 4:
            assert a == pytest.approx(b, abs=1e-9)
        else:
            assert a < b - 0.5 and b < c - 0.1, (annee, a, b, c)


def test_ordre_des_rythmes_pour_une_hausse():
    """Hausse à 65 ans : l'économie comptée est la plus grande en quatre ans, puis par cinquièmes, puis en dix ans ;
    égale entre quatre et cinq ans dès 2032."""
    sorties = {n: simuler({'retraites': _bloc(65.0, None, n)}, annee_debut=DEBUT)[2] for n in (4, None, 10)}
    for annee in ANNEES:
        a, b, c = (_age_publie(sorties[n], annee) for n in (4, None, 10))
        assert a >= b - 1e-9 and b >= c - 1e-9, (annee, a, b, c)
        if annee >= DEBUT + 4:
            assert a == pytest.approx(b, abs=1e-9)
    assert _age_publie(sorties[10], 2035) < _age_publie(sorties[None], 2035) - 1.0


# --- Année de début autre que 2028, mode historique ------------------------------------------------------------------

def test_rangs_relatifs_a_l_annee_de_debut():
    """Début 2027 (simulation complète, montants publiés) : la part tout de suite compte en entier dès 2027 (pas
    2028), la montée en quatre ans est pleine en 2030 ; la loi de l'année de début est celle de 2027 (62,75 ans)."""
    debut = 2027
    for bloc, immediat, n in ((_bloc(62.0, 62.5), 62.5, None), (_bloc(65.0, None, 4), None, 4)):
        _, _, rapport, _ = simuler({'retraites': dict(bloc)}, annee_debut=debut)
        assert rapport['valid'] is True, rapport['warnings']
        for annee in range(debut, 2036):
            attendu = NET * ecart_compte('pensions', bloc['age_depart'], annee, debut, immediat, n)
            assert _age_publie(rapport, annee) == pytest.approx(attendu, abs=1e-9), (bloc, annee)
        for annee in range(2026, 2036):
            for canal, fonction, coef in (('offre', _seniors.offre_seniors_niveau_pib, OFFRE_SENIORS_PIB_NIVEAU_LT),
                                          ('chomage', _seniors.chomage_seniors_ecart, CHOMAGE_SENIORS_PIC)):
                assert fonction({'retraites': dict(bloc)}, annee, debut) == pytest.approx(
                    coef * ecart_compte(canal, bloc['age_depart'], annee, debut, immediat, n), abs=1e-15)
    # 2027, tapé à la main : (62,5 − 62,75) en entier + (62 − 62,5) × un cinquième = −0,35 an (la règle commune : −0,15).
    assert _age_publie(simuler({'retraites': _bloc(62.0, 62.5)}, annee_debut=debut)[2], debut) == pytest.approx(
        NET * -0.35, abs=1e-9)


# --- Début après 2028 : un rythme écrit n'est compté que s'il l'est tel qu'écrit (contre-vérification, A2) ---------
#
# En mode cadre, le levier vaut droit (horloge 2026) + [programme − droit] (horloge du début). Le droit en vigueur ne pose
# aucun âge : 62 ans et 9 mois, dont l'écart à la loi s'ouvre en 2028. Pour un début jusqu'en 2028, ses deux termes
# s'annulent ; après, leur différence s'ajoute au rythme écrit (« 62 ans tout de suite » compté de 61,2 à 61,9 ans pour un
# début en 2029 à 2032, mesure de la contre-vérification). Décision : le moteur ne rend pas un chiffre qu'il sait faux en
# le déclarant valide ; au-delà de 2028, le rythme écrit est refusé en strict, ignoré et signalé sinon.

# Les quatre formes écrites : (nom, âge posé, part tout de suite, durée de la montée).
FORMES = [('62_tout_de_suite', 62.0, 62.0, None), ('60_dont_62_tout_de_suite', 60.0, 62.0, None),
          ('65_en_quatre_ans', 65.0, None, 4), ('65_en_dix_ans', 65.0, None, 10)]
IDS_FORMES = [f[0] for f in FORMES]


def _age_ecrit(age, immediat, n, annee, origine):
    """Âge que le programme écrit pour l'année (tapé ici, sans le moteur) : la part tout de suite en entier dès
    l'origine, puis le reste par cinquièmes ou en N années ; sans part tout de suite, la loi plus l'écart monté."""
    k = annee - origine
    def montee(m):
        return min(1.0, (k + 1) / m) if m is not None else (0.2, 0.4, 0.6, 0.8, 1.0)[min(k, 4)]
    if immediat is not None:
        return immediat + (age - immediat) * montee(n)
    return retraites_ref_age_ans(annee) + (age - retraites_ref_age_ans(annee)) * montee(n)


def test_la_limite_est_derivee_du_droit_en_vigueur(monkeypatch):
    """2028 n'est écrit nulle part dans le moteur : c'est l'année où s'ouvre l'écart à la loi du droit en vigueur (qui
    ne pose aucun âge), comptée depuis 2026 ; sans bloc retraites dans le droit, aucune limite."""
    from budget_simulator.constants import RETRAITES_AGE_STATU_QUO_ANS
    from budget_simulator.engine import cadre
    assert LIMITE == _seniors.retraites_annee_debut_ecart_age(cadre.charger_droit_en_vigueur().mesures,
                                                              POLICY_START_YEAR)
    assert LIMITE == min(a for a in range(POLICY_START_YEAR, 2040)
                         if retraites_ref_age_ans(a) != RETRAITES_AGE_STATU_QUO_ANS) == 2028
    vrai = cadre.charger_droit_en_vigueur

    def sans_retraites():
        droit = vrai()
        droit.mesures.pop('retraites')
        return droit
    monkeypatch.setattr(cadre, 'charger_droit_en_vigueur', sans_retraites)
    assert _seniors.annee_debut_max_du_rythme_de_l_age() is None
    import ast
    import inspect
    for fonction in (_seniors.regles_du_rythme_age, _seniors.annee_debut_max_du_rythme_de_l_age):
        arbre = ast.parse(inspect.getsource(fonction))
        assert not [n.value for n in ast.walk(arbre) if isinstance(n, ast.Constant) and n.value == LIMITE], \
            f"{fonction.__name__} : année limite saisie au lieu d'être dérivée"


@pytest.mark.parametrize('strict', [False, True], ids=['tolerant', 'strict'])
@pytest.mark.parametrize('debut', [None, 2027, LIMITE], ids=['historique', '2027', str(LIMITE)])
@pytest.mark.parametrize('nom,age,immediat,n', FORMES, ids=IDS_FORMES)
def test_jusqu_a_la_limite_l_age_compte_publie_est_celui_ecrit(nom, age, immediat, n, debut, strict):
    """Simulation complète, montant publié sous `age_depart` : l'âge compté (loi + montant / 5,424 Md€) vaut chaque
    année l'âge que le programme écrit, en mode historique et pour un début en 2027 et 2028 ; résultat valide."""
    origine = POLICY_START_YEAR if debut is None else debut
    _, _, rapport, _ = simuler({'retraites': _bloc(age, immediat, n, indexation=1.0)}, strict=strict,
                               annee_debut=debut)
    assert rapport['valid'] is True, rapport['warnings']
    for annee in range(origine, POLICY_START_YEAR + 10):
        compte = retraites_ref_age_ans(annee) + _age_publie(rapport, annee) / NET
        assert compte == pytest.approx(_age_ecrit(age, immediat, n, annee, origine), abs=1e-9), annee


APRES_LA_LIMITE = list(range(LIMITE + 1, 2033))


@pytest.mark.parametrize('debut', APRES_LA_LIMITE)
@pytest.mark.parametrize('nom,age,immediat,n', FORMES, ids=IDS_FORMES)
def test_apres_la_limite_rythme_refuse_en_strict(nom, age, immediat, n, debut):
    with pytest.raises(ExceptionGroup) as excinfo:
        simuler({'retraites': _bloc(age, immediat, n, indexation=0.9)}, strict=True, annee_debut=debut)
    erreurs = excinfo.value.exceptions
    assert all(isinstance(e, ValeurInvalide) for e in erreurs), erreurs
    assert any(f"jusqu'en {LIMITE}" in str(e) for e in erreurs), erreurs


@pytest.mark.parametrize('debut', APRES_LA_LIMITE)
@pytest.mark.parametrize('nom,age,immediat,n', FORMES, ids=IDS_FORMES)
def test_apres_la_limite_rythme_ignore_et_signale_en_tolerant(nom, age, immediat, n, debut):
    """Tolérant : la trajectoire est celle du même bloc sans le rythme, au bit (tableaux, détail, impacts) ; le
    rythme est signalé (une correction par clé écrite, avec la limite) ; `valid` faux."""
    sortie = simuler({'retraites': _bloc(age, immediat, n, indexation=0.9)}, annee_debut=debut)
    ref = simuler({'retraites': _bloc(age, indexation=0.9)}, annee_debut=debut)
    assert sortie[2]['valid'] is False and ref[2]['valid'] is True
    egalite_bit_a_bit(sortie, ref, libelle=f"{nom} {debut}")
    signalements = [w for w in sortie[2]['warnings'] if w.startswith(CORRIGEE)]
    ecrites = [c for c, v in (('age_immediat', immediat), ('age_annees_montee', n)) if v is not None]
    assert len(signalements) == len(ecrites), signalements
    for cle in ecrites:
        assert [w for w in signalements if cle in w and f"jusqu'en {LIMITE}" in w and 'clé ignorée' in w], signalements


@pytest.mark.parametrize('debut', APRES_LA_LIMITE)
@pytest.mark.parametrize('n', [2, 4, 10])
def test_apres_la_limite_la_duree_de_cotisation_est_comptee_selon_la_formule(n, debut):
    """La durée de la montée de la durée de cotisation n'a pas ce défaut (le droit en vigueur pose la durée de
    référence, sa part est nulle sur les deux horloges) : comptée selon la formule à tout début, résultat valide, dans
    les deux modes (simulation complète). Un âge posé sans rythme fait publier le groupe chaque année (le rapport ne
    publie pas un groupe dont l'effet net de l'année est sous 0,1 Md€)."""
    for strict in (False, True):
        _, _, rapport, _ = simuler({'retraites': {'age_depart': 65.0, 'duree_cotisation': 45.0,
                                                  'duree_annees_montee': n}}, strict=strict, annee_debut=debut)
        assert rapport['valid'] is True, rapport['warnings']
        for annee in range(debut, POLICY_START_YEAR + 10):
            attendu = RETRAITES_COEFF_DUREE_MD_EUR * (45.0 - RETRAITES_REF_DUREE_ANS) * min(1.0, (annee - debut + 1) / n)
            assert _groupe(rapport, annee)['par_levier']['duree_cotisation'] == pytest.approx(attendu, abs=1e-9)


def test_limite_36_e_rythme_apres_la_limite_chiffres_recalcules():
    """Limite 36 e : ce qu'un rythme écrit aurait compté après 2028, recalculé depuis le mécanisme qu'elle décrit (la
    part héritée du droit, 62 ans et 9 mois comptés par cinquièmes depuis 2028 plutôt que depuis le début, ajoutée au
    rythme écrit) : « 62 ans tout de suite » de 61,2 à 61,9 ans les quatre premières années pour un début en 2029 à
    2032 ; « 65 ans en quatre ans » atteint en cinq ans pour un début en 2030."""
    from budget_simulator.constants import RETRAITES_AGE_STATU_QUO_ANS
    cinquiemes = lambda k: _table(PHASING_RETRAITES_5ANS, k)  # noqa: E731

    def heritee(annee, debut):
        return (RETRAITES_AGE_STATU_QUO_ANS - retraites_ref_age_ans(annee)) * (
            cinquiemes(annee - LIMITE) - cinquiemes(annee - debut))
    comptes = [62.0 + heritee(debut + k, debut) for debut in APRES_LA_LIMITE for k in range(4)]
    texte = ' '.join(_limite_36().split())
    m = re.search(r"« 62 ans tout de suite » aurait été compté de (\d+,\d+) à (\d+,\d+) ans les quatre premières "
                  r"années pour un début en (\d{4}) à (\d{4}), « 65 ans en quatre ans » atteint en cinq ans pour un "
                  r"début en (\d{4})", texte)
    assert m, "phrase de la limite 36 e introuvable"
    assert (_nombre(m.group(1)), _nombre(m.group(2))) == (round(min(comptes), 2), round(max(comptes), 2))
    assert (int(m.group(3)), int(m.group(4))) == (APRES_LA_LIMITE[0], APRES_LA_LIMITE[-1])
    debut = int(m.group(5))
    age_65 = [retraites_ref_age_ans(a) + (65.0 - retraites_ref_age_ans(a)) * min(1.0, (a - debut + 1) / 4)
              + heritee(a, debut) for a in range(debut, debut + 6)]
    assert [round(x, 9) >= 65.0 for x in age_65].index(True) == 4, age_65
    assert f"n'est compté tel qu'écrit que pour un début jusqu'en {LIMITE}" in texte


@pytest.mark.parametrize('strict', [False, True], ids=['tolerant', 'strict'])
def test_api_apres_la_limite_refus_ou_signalement_jamais_500(client_api, monkeypatch, strict):
    monkeypatch.setenv('BUDGETLAB_STRICT', '1' if strict else '')
    for retraites in ({'age_depart': 62.0, 'age_immediat': 62.0}, {'age_depart': 65.0, 'age_annees_montee': 4}):
        reponse = client_api.post('/simulate', json={'mesures': {'retraites': retraites}, 'annee_debut': LIMITE + 2})
        if strict:
            assert reponse.status_code == 422, reponse.text[:400]
        else:
            assert reponse.status_code == 200, reponse.text[:400]
            assert reponse.json()['report']['valid'] is False


def test_mode_historique_la_loi_de_2026():
    """Mode historique : l'année de début est 2026, sa loi 62,75 ans ; 62 ans tout de suite compte −0,75 an dès 2026."""
    _, _, rapport, _ = simuler({'retraites': _bloc(62.0, 62.0)})
    assert rapport['valid'] is True, rapport['warnings']
    for annee in range(POLICY_START_YEAR, 2036):
        assert _age_publie(rapport, annee) == pytest.approx(NET * (62.0 - retraites_ref_age_ans(annee)), abs=1e-9)
    _, _, refuse, _ = simuler({'retraites': _bloc(62.0, 63.0, indexation=0.9)})
    assert refuse['valid'] is False  # 63 dépasse la loi de 2026 (62,75) : une hausse d'un coup


# --- Durée de cotisation : la même montée, rien d'autre -------------------------------------------------------------

@pytest.mark.parametrize('n', [2, 4, 7, 10])
def test_duree_de_cotisation_en_n_annees(n):
    """`duree_annees_montee` : la durée de cotisation atteint son plein effet en N années, un N-ième par an depuis
    l'année de début (bout en bout, contrat du site) ; au handler, à inflation égale, l'âge et l'indexation des
    pensions n'en sont pas touchés (montants identiques au bit)."""
    base = {'age_depart': 65.0, 'duree_cotisation': 45.0, 'indexation': 0.9}
    _, _, avec, _ = simuler({'retraites': {**base, 'duree_annees_montee': n}}, annee_debut=DEBUT)
    assert avec['valid'] is True, avec['warnings']
    for annee in ANNEES:
        k = annee - DEBUT
        attendu = RETRAITES_COEFF_DUREE_MD_EUR * (45.0 - RETRAITES_REF_DUREE_ANS) * min(1.0, (k + 1) / n)
        assert _groupe(avec, annee)['par_levier']['duree_cotisation'] == pytest.approx(attendu, abs=1e-9)
    for annee in range(DEBUT, DEBUT + 10):
        _, impacts_avec = _handler({**base, 'duree_annees_montee': n}, annee)
        _, impacts_sans = _handler(base, annee)
        for cle in ('age_depart', 'indexation'):
            assert impacts_avec['par_levier'][cle] == impacts_sans['par_levier'][cle], (cle, annee)


@pytest.mark.parametrize('n', [None, 4], ids=['cinquiemes', 'quatre_ans'])
@pytest.mark.parametrize('debut', [None, 2027], ids=['historique', '2027'])
def test_duree_sans_age_pose_compte_depuis_l_annee_de_debut(debut, n):
    """Une durée de cotisation posée sans âge monte depuis l'année de début (horloge du levier), pas depuis l'ouverture
    de l'écart de l'âge figé à 62 ans et 9 mois (2028) : les deux horloges diffèrent ici, en mode historique et pour un
    début en 2027 (au début 2028, elles coïncident). Simulation complète, montant publié (mutation C05 de la
    contre-vérification, non détectée jusque-là)."""
    origine = POLICY_START_YEAR if debut is None else debut
    bloc = {'duree_cotisation': 44.0, 'indexation': 0.9}
    if n is not None:
        bloc['duree_annees_montee'] = n
    _, _, rapport, _ = simuler({'retraites': bloc}, annee_debut=debut)
    assert rapport['valid'] is True, rapport['warnings']
    for annee in range(origine, POLICY_START_YEAR + 10):
        attendu = RETRAITES_COEFF_DUREE_MD_EUR * (44.0 - RETRAITES_REF_DUREE_ANS) * _generations(annee - origine, n)
        assert _groupe(rapport, annee)['par_levier']['duree_cotisation'] == pytest.approx(attendu, abs=1e-9), annee
    assert _groupe(rapport, origine)['par_levier']['duree_cotisation'] != 0.0


def test_part_tout_de_suite_au_dela_de_dix_ans():
    """Horizon de quinze ans (le moteur appelé comme bibliothèque ne borne pas `periods`, l'API le borne à 10) : la part
    tout de suite compte toujours en entier, la onzième année et après (mutation C14 de la contre-vérification)."""
    _, _, rapport, _ = simuler({'retraites': _bloc(60.0, 62.0)}, periods=15)
    assert rapport['valid'] is True, rapport['warnings']
    annees = [l['Année'] for l in rapport['measure_impacts_by_year']]
    assert max(annees) >= POLICY_START_YEAR + 12, annees
    for annee in range(POLICY_START_YEAR, max(annees) + 1):
        attendu = NET * ecart_compte('pensions', 60.0, annee, POLICY_START_YEAR, 62.0, None)
        assert _age_publie(rapport, annee) == pytest.approx(attendu, abs=1e-9), annee


@pytest.mark.parametrize('n', [2, 3, 10])
def test_part_tout_de_suite_egale_a_l_age_pose_avec_une_montee_ecrite(n):
    """Part tout de suite égale à l'âge posé : il ne reste rien à monter, la durée de la montée écrite n'y change rien
    (au bit le bloc sans elle, résultat valide, l'âge écrit chaque année) ; jamais lue comme une montée de tout l'écart
    (mutation C15 de la contre-vérification)."""
    avec = simuler({'retraites': _bloc(62.0, 62.0, n, indexation=0.9)}, annee_debut=DEBUT)
    sans = simuler({'retraites': _bloc(62.0, 62.0, indexation=0.9)}, annee_debut=DEBUT)
    assert avec[2]['valid'] is True, avec[2]['warnings']
    egalite_bit_a_bit(avec, sans, libelle=str(n))
    for annee in ANNEES:
        assert retraites_ref_age_ans(annee) + _age_publie(avec[2], annee) / NET == pytest.approx(62.0, abs=1e-9)


def test_montee_de_l_age_ne_touche_ni_la_duree_ni_l_indexation():
    """À inflation égale (handler seul), la durée de la montée de l'âge et la part tout de suite ne changent que le
    montant de l'âge : durée de cotisation et indexation identiques au bit."""
    base = {'age_depart': 60.0, 'duree_cotisation': 45.0, 'indexation': 0.9}
    for annee in range(DEBUT, DEBUT + 10):
        _, sans = _handler(base, annee)
        for ajout in ({'age_annees_montee': 10}, {'age_immediat': 62.0}, {'age_immediat': 62.0, 'age_annees_montee': 3}):
            _, avec = _handler({**base, **ajout}, annee)
            for cle in ('duree_cotisation', 'indexation'):
                assert avec['par_levier'][cle] == sans['par_levier'][cle], (ajout, cle, annee)
            if annee < DEBUT + 4:
                assert avec['par_levier']['age_depart'] != sans['par_levier']['age_depart'], (ajout, annee)


def test_detail_par_levier_somme_tenue_sans_cle_nouvelle():
    """Les clés de rythme modulent `age_depart` et `duree_cotisation` : aucune clé à leur nom dans `par_levier`, et la
    somme vaut toujours l'effet du groupe."""
    _, _, rapport, _ = simuler({'retraites': {'age_depart': 60.0, 'age_immediat': 62.0, 'age_annees_montee': 10,
                                              'duree_cotisation': 41.0, 'duree_annees_montee': 4,
                                              'indexation': 0.95}}, annee_debut=DEBUT)
    for annee in ANNEES:
        groupe = _groupe(rapport, annee)
        assert set(groupe['par_levier']) == {'age_depart', 'duree_cotisation', 'indexation'}
        net = groupe.get('recettes', 0.0) - groupe.get('depenses', 0.0)
        assert sum(groupe['par_levier'].values()) == pytest.approx(net, abs=1e-9)


# --- 7. Porte d'entrée : domaines, règles croisées, valeurs mal formées ---------------------------------------------

def test_domaines_des_trois_cles():
    """La part tout de suite va de la borne basse de l'âge à la plus haute loi d'une année de début où un rythme écrit
    est admis (63 ans, loi de 2028) : toute valeur du domaine est admise pour un tel début et un âge posé, aucune
    au-dessus ne l'est jamais."""
    from budget_simulator.engine.cadre import ANNEE_DEBUT_MIN
    plus_haute_loi = max(retraites_ref_age_ans(a) for a in range(ANNEE_DEBUT_MIN, LIMITE + 1))
    assert PARAM_DOMAINS['retraites']['age_immediat'] == (PARAM_DOMAINS['retraites']['age_depart'][0],
                                                          plus_haute_loi) == (60.0, 63.0)
    assert PARAM_DOMAINS['retraites']['age_annees_montee'] == (2.0, 10.0)
    assert PARAM_DOMAINS['retraites']['duree_annees_montee'] == (2.0, 10.0)


# (cas, bloc, bloc équivalent, bloc équivalent valide, clé, fragment du motif, ce qui est appliqué) — début 2027, loi
# de l'année de début 62,75 ans : sous la borne haute du domaine (63 ans, la loi de 2028), une part au-dessus de la
# loi de l'année de début reste dans le domaine (au début 2028, la porte des valeurs la bornerait avant).
DEBUT_HORS_REGLES = 2027
HORS_REGLES = [
    ('sans_age_immediat', {'age_immediat': 62.0}, {}, True, 'age_immediat', 'sans âge posé', 'clé ignorée'),
    ('sans_age_montee', {'age_annees_montee': 4}, {}, True, 'age_annees_montee', 'sans âge posé', 'clé ignorée'),
    ('hausse_tout_de_suite', {'age_depart': 65.0, 'age_immediat': 63.0}, {'age_depart': 65.0, 'age_immediat': 62.75},
     False, 'age_immediat', 'seulement une baisse', 'ramenée à 62,75'),
    ('hausse_part_basse', {'age_depart': 65.0, 'age_immediat': 62.0}, {'age_depart': 65.0, 'age_immediat': 62.75},
     False, 'age_immediat', 'seulement une baisse', 'ramenée à 62,75'),
    ('au_dessus_de_la_loi', {'age_depart': 62.0, 'age_immediat': 63.0}, {'age_depart': 62.0, 'age_immediat': 62.75},
     True, 'age_immediat', 'seulement une baisse', 'ramenée à 62,75'),
    ('sous_l_age_pose', {'age_depart': 62.0, 'age_immediat': 61.0}, {'age_depart': 62.0, 'age_immediat': 62.0},
     True, 'age_immediat', "au moins l'âge posé", 'ramenée à 62'),
]
IDS_HORS = [r[0] for r in HORS_REGLES]


@pytest.mark.parametrize('nom,bloc,retenu,retenu_valide,cle,motif,suite', HORS_REGLES, ids=IDS_HORS)
def test_regle_croisee_refusee_en_strict(nom, bloc, retenu, retenu_valide, cle, motif, suite):
    with pytest.raises(ExceptionGroup) as excinfo:
        simuler({'retraites': {**bloc, 'indexation': 0.9}}, periods=4, strict=True, annee_debut=DEBUT_HORS_REGLES)
    erreurs = excinfo.value.exceptions
    assert all(isinstance(e, ValeurInvalide) for e in erreurs), erreurs
    assert any(cle in str(e) and motif in str(e) for e in erreurs), erreurs


@pytest.mark.parametrize('nom,bloc,retenu,retenu_valide,cle,motif,suite', HORS_REGLES, ids=IDS_HORS)
def test_regle_croisee_corrigee_et_signalee_en_tolerant(nom, bloc, retenu, retenu_valide, cle, motif, suite):
    """Tolérant : sans âge posé, la clé est ignorée ; hors de [âge posé ; loi de l'année de début], la part tout de
    suite est ramenée dans l'intervalle (la loi l'emporte si l'âge posé la dépasse). Trajectoire du bloc équivalent,
    au bit ; signalé une fois, avec le motif et ce qui est appliqué ; `valid` faux."""
    sortie = simuler({'retraites': {**bloc, 'indexation': 0.9}}, annee_debut=DEBUT_HORS_REGLES)
    ref = simuler({'retraites': {**retenu, 'indexation': 0.9}}, annee_debut=DEBUT_HORS_REGLES)
    assert sortie[2]['valid'] is False
    signalements = [w for w in sortie[2]['warnings'] if w.startswith(CORRIGEE)]
    assert [w for w in signalements if cle in w and motif in w and suite in w], signalements
    assert len(signalements) == 1, signalements
    assert ref[2]['valid'] is retenu_valide
    assert _tableaux(sortie) == _tableaux(ref)


# Un nombre d'années de montée est entier (contre-vérification, constat M3) : les programmes écrivent des années
# entières, le registre déclare un pas de 1, et un N non entier faisait de N = 5 (la table de la règle commune, arrondie
# au millième) un point isolé, à 0,001 point de dette 2035 de ses voisins. (bloc, bloc arrondi à l'entier le plus
# proche, un demi vers le haut, clé)
NON_ENTIERS = [
    ({'age_depart': 65.0, 'age_annees_montee': 4.4}, {'age_depart': 65.0, 'age_annees_montee': 4}, 'age_annees_montee'),
    ({'age_depart': 65.0, 'age_annees_montee': 4.6}, {'age_depart': 65.0, 'age_annees_montee': 5}, 'age_annees_montee'),
    ({'age_depart': 65.0, 'age_annees_montee': 2.5}, {'age_depart': 65.0, 'age_annees_montee': 3}, 'age_annees_montee'),
    ({'age_depart': 60.0, 'age_immediat': 62.0, 'age_annees_montee': 9.5},
     {'age_depart': 60.0, 'age_immediat': 62.0, 'age_annees_montee': 10}, 'age_annees_montee'),
    ({'duree_cotisation': 45.0, 'duree_annees_montee': 7.5}, {'duree_cotisation': 45.0, 'duree_annees_montee': 8},
     'duree_annees_montee'),
    ({'duree_cotisation': 45.0, 'duree_annees_montee': 3.2}, {'duree_cotisation': 45.0, 'duree_annees_montee': 3},
     'duree_annees_montee'),
]
IDS_NON_ENTIERS = ['age_4_4', 'age_4_6', 'age_2_5', 'age_9_5_avec_part', 'duree_7_5', 'duree_3_2']


@pytest.mark.parametrize('bloc,arrondi,cle', NON_ENTIERS, ids=IDS_NON_ENTIERS)
def test_nombre_d_annees_non_entier_refuse_en_strict(bloc, arrondi, cle):
    with pytest.raises(ExceptionGroup) as excinfo:
        simuler({'retraites': {**bloc, 'indexation': 0.9}}, periods=3, strict=True, annee_debut=DEBUT)
    erreurs = excinfo.value.exceptions
    assert all(isinstance(e, ValeurInvalide) for e in erreurs), erreurs
    assert any(cle in str(e) and 'entier' in str(e) for e in erreurs), erreurs


@pytest.mark.parametrize('bloc,arrondi,cle', NON_ENTIERS, ids=IDS_NON_ENTIERS)
def test_nombre_d_annees_non_entier_arrondi_et_signale_en_tolerant(bloc, arrondi, cle):
    """Tolérant : l'entier le plus proche (un demi vers le haut), au bit le bloc arrondi, pour les quatre canaux ;
    signalé une fois (la valeur reçue, l'entier appliqué) ; `valid` faux."""
    sortie = simuler({'retraites': {**bloc, 'indexation': 0.9}}, annee_debut=DEBUT)
    ref = simuler({'retraites': {**arrondi, 'indexation': 0.9}}, annee_debut=DEBUT)
    assert sortie[2]['valid'] is False and ref[2]['valid'] is True, (sortie[2]['warnings'], ref[2]['warnings'])
    egalite_bit_a_bit(sortie, ref, libelle=str(bloc))
    signalements = [w for w in sortie[2]['warnings'] if w.startswith(CORRIGEE)]
    assert len(signalements) == 1, signalements
    assert cle in signalements[0] and 'entier' in signalements[0] and f"ramenée à {arrondi[cle]}" in signalements[0]
    for annee in ANNEES:
        for fonction in (_seniors.offre_seniors_niveau_pib, _seniors.chomage_seniors_ecart):
            assert fonction({'retraites': bloc}, annee, DEBUT) == fonction({'retraites': arrondi}, annee, DEBUT)


@pytest.mark.parametrize('age', [60.0, 62.0, 62.75, 65.0])
def test_reponse_continue_aux_bornes_de_la_regle(age):
    """La correction est continue : une part tout de suite juste hors de [âge posé ; loi de 2028] donne le montant de
    la borne, à 1e-9 Md€ près pour un écart de 1e-7 an ; un âge posé qui franchit la loi avec une part tout de suite
    aussi. Rien ne saute (garde des discontinuités, scripts/scan_discontinuites.py)."""
    eps = 1e-7
    loi = retraites_ref_age_ans(DEBUT)
    paires = [((age, min(max(age, 60.0), loi) - eps), (age, min(max(age, 60.0), loi))),
              ((age, loi + eps), (age, loi)),
              ((loi - eps, 62.0), (loi + eps, 62.0))]
    for (x1, a1), (x2, a2) in paires:
        for annee in range(DEBUT, DEBUT + 10):
            _, i1 = _handler(_bloc(x1, a1, indexation=1.0), annee)
            _, i2 = _handler(_bloc(x2, a2, indexation=1.0), annee)
            assert abs(i1['par_levier']['age_depart'] - i2['par_levier']['age_depart']) <= 1e-5, (x1, a1, x2, a2)
            for fonction in (_seniors.offre_seniors_niveau_pib, _seniors.chomage_seniors_ecart):
                assert abs(fonction({'retraites': _bloc(x1, a1)}, annee, DEBUT)
                           - fonction({'retraites': _bloc(x2, a2)}, annee, DEBUT)) <= 1e-8


@pytest.mark.parametrize('cle,valeur', [('age_immediat', 62.0), ('age_annees_montee', 4)])
def test_la_cle_la_loi_masque_les_cles_de_l_age(cle, valeur):
    """La clé « la loi » masque la part tout de suite et la durée de la montée de l'âge comme elle masque l'âge :
    strict, refus (ParametreIgnore) ; tolérant, la loi au bit, la clé signalée ; aucune règle croisée en plus."""
    with pytest.raises(ExceptionGroup) as excinfo:
        simuler({'retraites': {**LOI, cle: valeur}}, periods=3, strict=True, annee_debut=DEBUT)
    assert any(isinstance(e, ParametreIgnore) for e in excinfo.value.exceptions), excinfo.value.exceptions
    sortie = simuler({'retraites': {**LOI, cle: valeur, 'indexation': 0.9}}, annee_debut=DEBUT)
    ref = simuler({'retraites': {**LOI, 'indexation': 0.9}}, annee_debut=DEBUT)
    assert sortie[2]['valid'] is False
    signalements = [w for w in sortie[2]['warnings'] if w.startswith(CORRIGEE)]
    assert [w for w in signalements if cle in w and 'age_suit_la_loi' in w], signalements
    assert len(signalements) == 1, signalements
    assert _tableaux(sortie) == _tableaux(ref)


def test_la_cle_la_loi_ne_masque_pas_la_duree():
    sortie = simuler({'retraites': {**LOI, 'duree_cotisation': 45.0, 'duree_annees_montee': 10}}, annee_debut=DEBUT)
    ref = simuler({'retraites': {**LOI, 'duree_cotisation': 45.0}}, annee_debut=DEBUT)
    assert sortie[2]['valid'] is True, sortie[2]['warnings']
    assert _tableaux(sortie) != _tableaux(ref)


@pytest.mark.parametrize('duree,arrondi', [(7.5, 8), (3.2, 3)], ids=['7_5', '3_2'])
def test_la_cle_la_loi_ne_masque_pas_la_porte_de_la_duree(duree, arrondi):
    """Avec la clé « la loi », une durée de montée de la durée de cotisation non entière passe par la même porte que
    sans elle : strict, refus (ValeurInvalide qui nomme la clé et l'entier) ; tolérant, l'entier le plus proche au bit,
    signalé une fois, `valid` faux. Contre-vérification finale (constat M3, mutation K03 : porte muette dès que la clé
    « la loi » est posée, que les tests sans cette clé ne voyaient pas)."""
    bloc = {**LOI, 'duree_cotisation': 45.0, 'indexation': 0.9}
    with pytest.raises(ExceptionGroup) as excinfo:
        simuler({'retraites': {**bloc, 'duree_annees_montee': duree}}, periods=3, strict=True, annee_debut=DEBUT)
    erreurs = excinfo.value.exceptions
    assert all(isinstance(e, ValeurInvalide) for e in erreurs), erreurs
    assert any('duree_annees_montee' in str(e) and 'entier' in str(e) for e in erreurs), erreurs
    sortie = simuler({'retraites': {**bloc, 'duree_annees_montee': duree}}, annee_debut=DEBUT)
    ref = simuler({'retraites': {**bloc, 'duree_annees_montee': arrondi}}, annee_debut=DEBUT)
    assert sortie[2]['valid'] is False and ref[2]['valid'] is True, (sortie[2]['warnings'], ref[2]['warnings'])
    egalite_bit_a_bit(sortie, ref, libelle=f'la loi, durée {duree}')
    signalements = [w for w in sortie[2]['warnings'] if w.startswith(CORRIGEE)]
    assert len(signalements) == 1, signalements
    assert 'duree_annees_montee' in signalements[0] and f'ramenée à {arrondi}' in signalements[0], signalements


@pytest.mark.parametrize('cle', NOUVELLES)
@pytest.mark.parametrize('valeur', [float('nan'), float('inf'), GEANT, True, 'x', [62]],
                         ids=['nan', 'inf', 'geant', 'booleen', 'texte', 'liste'])
def test_valeur_mal_formee_refusee_en_strict_par_la_porte_seulement(cle, valeur):
    """Strict : la porte lève une erreur d'entrée (EntreeInvalide, jamais une autre exception, donc jamais une
    erreur 500) ; rien ne lève avant elle (les canaux macro lisent l'entrée brute en tête d'année)."""
    bloc = {'age_depart': 62.0, cle: valeur}
    with pytest.raises(ExceptionGroup) as excinfo:
        simuler({'retraites': bloc}, periods=3, strict=True, annee_debut=DEBUT)
    assert all(isinstance(e, EntreeInvalide) for e in excinfo.value.exceptions), excinfo.value.exceptions


@pytest.mark.parametrize('cle', NOUVELLES)
@pytest.mark.parametrize('valeur', [float('nan'), float('inf'), GEANT], ids=['nan', 'inf', 'geant'])
def test_non_fini_retire_en_tolerant(cle, valeur):
    """Tolérant : une valeur non finie est retirée (signalé, `valid` faux) ; trajectoire du bloc sans la clé."""
    sortie = simuler({'retraites': {'age_depart': 62.0, 'indexation': 0.9, cle: valeur}}, annee_debut=DEBUT)
    ref = simuler({'retraites': {'age_depart': 62.0, 'indexation': 0.9}}, annee_debut=DEBUT)
    assert sortie[2]['valid'] is False
    assert _tableaux(sortie) == _tableaux(ref)


@pytest.mark.parametrize('strict', [False, True], ids=['tolerant', 'strict'])
@pytest.mark.parametrize('cle', NOUVELLES)
def test_null_vaut_la_cle_absente(cle, strict):
    sortie = simuler({'retraites': {'age_depart': 62.0, 'indexation': 0.9, cle: None}}, strict=strict,
                     annee_debut=DEBUT)
    ref = simuler({'retraites': {'age_depart': 62.0, 'indexation': 0.9}}, strict=strict, annee_debut=DEBUT)
    assert sortie[2]['valid'] is True
    assert _tableaux(sortie) == _tableaux(ref)


@pytest.mark.parametrize('cle', CLES_AGE)
@pytest.mark.parametrize('valeur', [True, 'x'], ids=['booleen', 'texte'])
def test_texte_ou_booleen_levier_en_echec_et_canaux_macro_neutres(cle, valeur):
    """Tolérant : un texte ou un booléen fait échouer le levier des retraites (aucun euro compté) ; l'offre de travail
    et le chômage le lisent neutre, comme un âge illisible (règle d'alignement de `_seniors`)."""
    bloc = {'age_depart': 62.0, cle: valeur}
    _, _, rapport, _ = simuler({'retraites': dict(bloc)}, annee_debut=DEBUT)
    assert rapport['valid'] is False
    for annee in ANNEES:
        groupe = _groupe(rapport, annee)
        assert groupe.get('depenses', 0.0) == 0.0 and groupe.get('recettes', 0.0) == 0.0, annee
        assert _seniors.offre_seniors_niveau_pib({'retraites': bloc}, annee, DEBUT) == 0.0
        assert _seniors.chomage_seniors_ecart({'retraites': bloc}, annee, DEBUT) == 0.0
        assert _seniors.retraites_ecart_age_ans_moteur({'retraites': bloc}, annee) == 0.0


@pytest.mark.parametrize('bloc,borne', [
    ({'age_depart': 60.0, 'age_immediat': 58.0}, {'age_depart': 60.0, 'age_immediat': 60.0}),
    ({'age_depart': 60.0, 'age_immediat': 64.0}, {'age_depart': 60.0, 'age_immediat': 63.0}),
    ({'age_depart': 65.0, 'age_annees_montee': 1}, {'age_depart': 65.0, 'age_annees_montee': 2.0}),
    ({'age_depart': 65.0, 'age_annees_montee': 25}, {'age_depart': 65.0, 'age_annees_montee': 10.0}),
    ({'duree_cotisation': 45.0, 'duree_annees_montee': 0.5}, {'duree_cotisation': 45.0, 'duree_annees_montee': 2.0}),
], ids=['immediat_sous_60', 'immediat_64', 'montee_1', 'montee_25', 'duree_montee_0_5'])
def test_hors_domaine_borne_en_tolerant_refuse_en_strict(bloc, borne):
    sortie = simuler({'retraites': dict(bloc)}, annee_debut=DEBUT)
    ref = simuler({'retraites': dict(borne)}, annee_debut=DEBUT)
    assert sortie[2]['valid'] is False and ref[2]['valid'] is True, (sortie[2]['warnings'], ref[2]['warnings'])
    assert _tableaux(sortie) == _tableaux(ref)
    assert [e for e in sortie[2]['leviers_ecretes'] if e['levier'].startswith('retraites.')], sortie[2]
    with pytest.raises(ExceptionGroup) as excinfo:
        simuler({'retraites': dict(bloc)}, periods=3, strict=True, annee_debut=DEBUT)
    assert all(isinstance(e, ValeurInvalide) for e in excinfo.value.exceptions), excinfo.value.exceptions


@pytest.mark.parametrize('valeur', [None, float('nan'), GEANT, 70.0, 58.0, True, 'x'],
                         ids=['null', 'nan', 'geant', '70', '58', 'booleen', 'texte'])
def test_lecture_macro_suit_la_porte_pour_la_part_tout_de_suite(valeur):
    """Les canaux macro lisent l'entrée telle que la porte la rend au handler : retirée (null, non fini), bornée
    (70 → 63, 58 → 60), puis la règle croisée ; levier en échec (texte, booléen) : neutre."""
    brut = {'retraites': {'age_depart': 60.0, 'age_immediat': valeur}}
    if valeur in (None,) or (isinstance(valeur, float) and math.isnan(valeur)) or valeur is GEANT:
        retenu = {'retraites': {'age_depart': 60.0}}
    elif valeur == 70.0:
        retenu = {'retraites': {'age_depart': 60.0, 'age_immediat': 63.0}}
    elif valeur == 58.0:
        retenu = {'retraites': {'age_depart': 60.0, 'age_immediat': 60.0}}
    else:
        retenu = None
    for annee in range(2026, 2036):
        for fonction in (_seniors.offre_seniors_niveau_pib, _seniors.chomage_seniors_ecart):
            attendu = 0.0 if retenu is None else fonction(retenu, annee, DEBUT)
            assert fonction(brut, annee, DEBUT) == attendu, (fonction.__name__, annee)


# --- Porte de l'API : jamais 500 -------------------------------------------------------------------------------------

@pytest.fixture(scope='module')
def client_api():
    from fastapi.testclient import TestClient
    spec = importlib.util.spec_from_file_location('api_age_rythme', RACINE / 'api.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return TestClient(module.app, raise_server_exceptions=False)


API_REFUS = [
    {'age_depart': 62.0, 'age_immediat': GEANT},
    {'age_depart': 62.0, 'age_immediat': True},
    {'age_depart': 62.0, 'age_immediat': 'x'},
    {'age_immediat': 62.0},
    {'age_depart': 65.0, 'age_immediat': 64.0},
    {'age_depart': 62.0, 'age_immediat': 61.0},
    {**LOI, 'age_immediat': 62.0},
    {**LOI, 'age_annees_montee': 4},
    {'age_annees_montee': 4},
    {'age_depart': 65.0, 'age_annees_montee': 1},
    {'age_depart': 65.0, 'age_annees_montee': GEANT},
    {'age_depart': 65.0, 'age_annees_montee': False},
    {'duree_cotisation': 45.0, 'duree_annees_montee': 'dix'},
    {'duree_cotisation': 45.0, 'duree_annees_montee': 11},
    {'duree_cotisation': 45.0, 'duree_annees_montee': GEANT},
]


@pytest.mark.parametrize('strict', [False, True], ids=['tolerant', 'strict'])
@pytest.mark.parametrize('debut', [DEBUT, None], ids=['cadre2028', 'historique'])
@pytest.mark.parametrize('retraites', API_REFUS, ids=[str(i) for i in range(len(API_REFUS))])
def test_api_refuse_en_strict_signale_en_tolerant_jamais_500(client_api, monkeypatch, retraites, debut, strict):
    monkeypatch.setenv('BUDGETLAB_STRICT', '1' if strict else '')
    corps = {'mesures': {'retraites': retraites}}
    if debut is not None:
        corps['annee_debut'] = debut
    reponse = client_api.post('/simulate', json=corps)
    if strict:
        assert reponse.status_code == 422, reponse.text[:400]
    else:
        assert reponse.status_code == 200, reponse.text[:400]
        assert reponse.json()['report']['valid'] is False


@pytest.mark.parametrize('strict', [False, True], ids=['tolerant', 'strict'])
def test_api_accepte_les_rythmes_ecrits(client_api, monkeypatch, strict):
    monkeypatch.setenv('BUDGETLAB_STRICT', '1' if strict else '')
    for retraites in ({'age_depart': 62.0, 'age_immediat': 62.0}, {'age_depart': 60.0, 'age_immediat': 62.0},
                      {'age_depart': 65.0, 'age_annees_montee': 4},
                      {'age_depart': 65.0, 'duree_cotisation': 45.0, 'age_annees_montee': 10,
                       'duree_annees_montee': 10}):
        reponse = client_api.post('/simulate', json={'mesures': {'retraites': retraites}, 'annee_debut': DEBUT})
        assert reponse.status_code == 200, reponse.text[:400]
        assert reponse.json()['report']['valid'] is True, reponse.json()['report']['warnings']


# --- 8. Droit en vigueur : aucune clé de rythme ----------------------------------------------------------------------

@pytest.mark.parametrize('cle,valeur', [('age_immediat', 62.0), ('age_annees_montee', 4), ('duree_annees_montee', 4)])
def test_le_droit_en_vigueur_ne_peut_porter_aucune_cle_de_rythme(cle, valeur):
    from budget_simulator.engine.cadre import valider_droit_composable
    with pytest.raises(RuntimeError, match=cle):
        valider_droit_composable({'retraites': {'indexation': 1.0, 'duree_cotisation': 42.5, cle: valeur}}, 'test')
    valider_droit_composable({'retraites': {'indexation': 1.0, 'duree_cotisation': 42.5}}, 'test')


def test_le_droit_livre_ne_porte_aucune_cle_de_rythme():
    from budget_simulator.engine.cadre import charger_droit_en_vigueur
    droit = charger_droit_en_vigueur()
    assert not set(NOUVELLES) & set(droit.mesures.get('retraites', {}))


# --- 9. Contrat généré : noms admis, modes exclusifs, registre public -----------------------------------------------

def test_noms_admis_et_modes_exclusifs_generes():
    from budget_simulator.engine._noms_parametres import MODES_EXCLUSIFS, NOMS_PARAMETRES_ADMIS
    assert set(NOUVELLES) <= NOMS_PARAMETRES_ADMIS['retraites']
    assert MODES_EXCLUSIFS['retraites'] == {'age_suit_la_loi': frozenset({'age_depart', *CLES_AGE})}


def test_registre_public_declare_les_trois_cles_apres_les_anciennes():
    """Le registre public publie domaine, pas et infobulle des trois clés, À LA SUITE des paramètres existants : le
    mini-scénario du maître doré standalone prend le premier paramètre numérique (`age_depart`), inchangé."""
    import json
    registre = json.loads((RACINE / 'policy_measures.json').read_text(encoding='utf-8'))
    bloc = next(m for m in registre['mesures'] if m['id'] == 'retraites')['parametres']
    assert list(bloc)[:4] == ['age_depart', 'age_suit_la_loi', 'indexation', 'duree_cotisation']
    assert list(bloc)[4:] == list(NOUVELLES)
    for cle in NOUVELLES:
        spec = bloc[cle]
        assert spec['type'] == 'number' and 'valeur_defaut' not in spec, cle
        assert len(spec['tooltip']) > 80, cle
    assert bloc['age_immediat']['step'] == bloc['age_depart']['step']
    assert bloc['age_annees_montee']['step'] == bloc['duree_annees_montee']['step'] == 1


# --- 10. Documentation : chiffres publiés recalculés ----------------------------------------------------------------

METHODOLOGIE = (RACINE / 'docs' / 'METHODOLOGIE.md').read_text(encoding='utf-8')

# Libellé de la ligne du tableau → requête (budget voté, l'âge remplacé), contrat du site (début 2028).
LIGNES_AGE_COMPTE = {
    'la loi': dict(LOI),
    'aucun âge (62 ans et 9 mois)': {'indexation': 1.0},
    '60 ans': {'age_depart': 60.0},
    '62 ans': {'age_depart': 62.0},
    '64 ans posé': {'age_depart': 64.0},
    '65 ans': {'age_depart': 65.0},
    '62 ans tout de suite': {'age_depart': 62.0, 'age_immediat': 62.0},
    '60 ans, dont 62 ans tout de suite': {'age_depart': 60.0, 'age_immediat': 62.0},
    '65 ans en quatre ans': {'age_depart': 65.0, 'age_annees_montee': 4},
    '65 ans en dix ans': {'age_depart': 65.0, 'age_annees_montee': 10},
}


def _nombre(texte):
    return float(texte.strip().replace('−', '-').replace(',', '.'))


def _tableau_age_compte():
    debut = METHODOLOGIE.index("**L'âge effectivement compté, année par année**")
    lignes = METHODOLOGIE[debut:].split('\n')
    tableau = [l for l in lignes[next(i for i, l in enumerate(lignes) if l.startswith('| Âge demandé')):]]
    tableau = tableau[:next(i for i, l in enumerate(tableau) if not l.startswith('|'))]
    entete = [c.strip() for c in tableau[0].strip('|').split('|')]
    annees = [int(c) for c in entete[1:]]
    valeurs = {}
    for ligne in tableau[2:]:
        cellules = [c.strip() for c in ligne.strip('|').split('|')]
        valeurs[cellules[0]] = dict(zip(annees, (_nombre(c) for c in cellules[1:])))
    return annees, valeurs


def test_tableau_de_l_age_compte_recalcule():
    """Chaque cellule du tableau de l'âge compté (§ Retraites) : loi de l'année + montant publié sous `age_depart` /
    5,424 Md€, à la précision publiée (deux décimales), au contrat du site ; lignes de la règle commune et des deux
    capacités. Une ligne absente du tableau ou de la liste rougit."""
    annees, valeurs = _tableau_age_compte()
    assert annees == list(range(DEBUT, 2036)), annees
    assert set(valeurs) == set(LIGNES_AGE_COMPTE), sorted(set(valeurs) ^ set(LIGNES_AGE_COMPTE))
    for libelle, retraites in LIGNES_AGE_COMPTE.items():
        _, _, rapport, _ = simuler({'retraites': dict(retraites)}, annee_debut=DEBUT)
        assert rapport['valid'] is True, (libelle, rapport['warnings'])
        for annee in annees:
            compte = retraites_ref_age_ans(annee) + _age_publie(rapport, annee) / NET
            assert abs(valeurs[libelle][annee] - compte) <= 0.005 + 1e-6, (libelle, annee, compte)


def _limite_36():
    i = METHODOLOGIE.index('36. **Âge de la retraite**')
    return METHODOLOGIE[i:METHODOLOGIE.index('\n37. ', i)]


def test_limite_36_b_decrit_les_deux_capacites_sans_nommer_de_parti():
    texte = ' '.join(_limite_36().split())
    for attendu in ('`retraites.age_immediat`', '`retraites.age_annees_montee`', '`retraites.duree_annees_montee`',
                    'annexe n° 3', 'graphique n° 32', 'document n° 2', 'symétrie', 'baisse', 'aucun bouton'):
        assert attendu in texte, attendu
    for parti in ('LFI', 'Écologistes', 'Horizons', 'LR ', 'RN', 'PS ', 'Renaissance', 'Nouvelle Énergie',
                  'Montaigne', 'insoumis', 'Républicains'):
        assert parti not in texte, parti
    assert 'ne sont pas encodés' not in texte


def test_limite_36_b_chiffres_publies_recalcules():
    """Les chiffres de la limite 36 b se recalculent : pensions d'un retour à 62 ans tout de suite face à la règle
    commune (2028 à 2031), et dette 2032 et 2035 de 62 et 60 ans tout de suite face à la loi (budget voté, début
    2028)."""
    texte = ' '.join(_limite_36().split())
    tout, _, rapport_t, _ = simuler({'retraites': _bloc(62.0, 62.0)}, annee_debut=DEBUT)
    commun, _, rapport_c, _ = simuler({'retraites': _bloc(62.0)}, annee_debut=DEBUT)
    ecarts = [(_age_publie(rapport_c, a) - _age_publie(rapport_t, a)) / (1 - FUITE_SOCIALE_RESIDUELLE)
              for a in range(DEBUT, 2032)]
    m = re.search(r"compte (\d+,\d) Md€ de pensions de plus de 2028 à 2031 \((\d,\d) \+ (\d,\d) \+ (\d,\d) \+ "
                  r"(\d,\d)[^)]*\) ; (\d+,\d) Md€ après la fuite", texte)
    assert m, "phrase des pensions d'un retour tout de suite introuvable"
    assert _nombre(m.group(1)) == pytest.approx(sum(ecarts), abs=0.05)
    for publie, calcule in zip(m.groups()[1:5], ecarts):
        assert _nombre(publie) == pytest.approx(calcule, abs=0.05)
    assert _nombre(m.group(6)) == pytest.approx(sum(ecarts) * (1 - FUITE_SOCIALE_RESIDUELLE), abs=0.05)
    loi = simuler({'retraites': dict(LOI)}, annee_debut=DEBUT)[0].set_index('Année')['Dette/PIB %']
    for age in (62.0, 60.0):
        d_tout = simuler({'retraites': _bloc(age, age)}, annee_debut=DEBUT)[0].set_index('Année')['Dette/PIB %']
        d_comm = simuler({'retraites': _bloc(age)}, annee_debut=DEBUT)[0].set_index('Année')['Dette/PIB %']
        m = re.search(rf"{int(age)} ans tout de suite, dette 2032 \+(\d,\d\d) point[^,;]* au lieu de \+(\d,\d\d), "
                      rf"2035 \+(\d+,\d\d) au lieu de \+(\d+,\d\d)", texte)
        assert m, f"chiffres de {age} ans introuvables"
        for publie, calcule in zip(m.groups(), (d_tout[2032] - loi[2032], d_comm[2032] - loi[2032],
                                                d_tout[2035] - loi[2035], d_comm[2035] - loi[2035])):
            assert _nombre(publie) == pytest.approx(calcule, abs=0.005 + 1e-9), (age, publie, calcule)


def test_la_methodologie_et_l_api_citent_les_trois_cles():
    spec = importlib.util.spec_from_file_location('api_age_rythme_doc', RACINE / 'api.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for cle in NOUVELLES:
        assert f'retraites.{cle}' in module.simulate.__doc__, cle
    i = METHODOLOGIE.index('**Âge de départ — le point zéro et la loi')
    retraites = METHODOLOGIE[i:METHODOLOGIE.index('**Limites déclarées**', i)]
    for cle in NOUVELLES:
        assert f'`retraites.{cle}`' in retraites, cle


def test_la_description_de_l_api_dit_ce_que_le_moteur_applique_hors_des_regles():
    """Description de `/simulate` (contre-vérification, constat A3) : hors des règles du rythme, la clé est IGNORÉE
    sans âge posé ou pour un début après la limite, la part tout de suite est RAMENÉE dans l'intervalle et appliquée,
    un nombre d'années non entier est ramené à l'entier le plus proche ; chaque correction dans `report.warnings`, pas
    dans `report.leviers_ecretes` (dont la forme est celle d'une borne de domaine ou du vivier). Le contrat est vérifié
    sur la réponse du moteur."""
    spec = importlib.util.spec_from_file_location('api_age_rythme_desc', RACINE / 'api.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    doc = ' '.join(module.simulate.__doc__.split())
    i = doc.index('**Âge de la retraite**')
    age = doc[i:doc.index('- Mode cadre', i)]
    for attendu in ("ignorée sans âge posé ou pour un début après", "ramenée dans cet intervalle et appliquée",
                    "ramené à l'entier le plus proche", "`report.warnings`", "jamais dans `report.leviers_ecretes`"):
        assert attendu in age, attendu
    assert 'clé ignorée et `report.valid` à `false` sinon' not in age
    sortie = simuler({'retraites': {'age_depart': 62.0, 'age_immediat': 61.0, 'age_annees_montee': 3.6}},
                     annee_debut=DEBUT)
    assert sortie[2]['valid'] is False
    assert not [e for e in sortie[2].get('leviers_ecretes', []) if e['levier'].startswith('retraites.')]
    signalements = [w for w in sortie[2]['warnings'] if w.startswith(CORRIGEE)]
    assert [w for w in signalements if 'age_immediat' in w and 'ramenée à 62' in w], signalements
    assert [w for w in signalements if 'age_annees_montee' in w and 'ramenée à 4' in w], signalements


def _fr(x):
    return f"{x:g}".replace('.', ',')


def test_chiffres_des_textes_publics_du_rythme():
    """Chaque chiffre des textes publics du lot hors du tableau et de la limite 36 b déjà gardés (contre-vérification,
    constat M6 : mutations D01 à D06 non détectées), recalculé depuis le registre, la loi, la formule et l'année limite
    dérivée du droit en vigueur : infobulles, description de `/simulate`, § Retraites, limite 36 b, journal."""
    import json
    bloc = next(m for m in json.loads((RACINE / 'policy_measures.json').read_text(encoding='utf-8'))['mesures']
                if m['id'] == 'retraites')['parametres']
    dom = PARAM_DOMAINS['retraites']
    n_min, n_max = (int(x) for x in dom['age_annees_montee'])
    assert dom['duree_annees_montee'] == dom['age_annees_montee']
    bas, haut = dom['age_immediat']
    loi_limite = retraites_ref_age_ans(LIMITE)
    # Infobulles du registre public.
    t = ' '.join(bloc['age_immediat']['tooltip'].split())
    assert f"({_fr(loi_limite)} ans au plus, loi de {LIMITE})" in t and haut == loi_limite
    assert f"au plus tard en {LIMITE}" in t and f"Pour un début après {LIMITE}" in t
    assert f"au plus tard en {LIMITE}" in bloc['age_depart']['tooltip']
    assert f"pour un début après {LIMITE}, une autre durée que {REGLE_COMMUNE}" in bloc['age_annees_montee']['tooltip']
    for cle in ('age_annees_montee', 'duree_annees_montee'):
        assert f"{REGLE_COMMUNE} = la règle commune" in bloc[cle]['tooltip'], cle
        assert 'non entier est lu tel quel' not in bloc[cle]['tooltip'] and 'Un nombre entier' in bloc[cle]['tooltip']
    assert f"celle de référence ({_fr(RETRAITES_REF_DUREE_ANS)} ans" in bloc['duree_annees_montee']['tooltip']
    # Description de /simulate.
    spec = importlib.util.spec_from_file_location('api_age_rythme_chiffres', RACINE / 'api.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    doc = ' '.join(module.simulate.__doc__.split())
    assert f"en {n_min} à {n_max} années au lieu de cinq ; un entier" in doc
    assert doc.count(f"jusqu'en {LIMITE}") >= 3 and f"début après {LIMITE}" in doc
    # § Retraites et limite 36 b.
    i = METHODOLOGIE.index('**Âge de départ — le point zéro et la loi')
    retraites = ' '.join(METHODOLOGIE[i:METHODOLOGIE.index('**Limites déclarées**', i)].split())
    assert f"un entier de {n_min} à {n_max})" in retraites and f"pour un début jusqu'en {LIMITE}" in retraites
    an4, an10 = DEBUT + 4 - 1, DEBUT + 10 - 1
    age_2035 = retraites_ref_age_ans(2035) + (65.0 - retraites_ref_age_ans(2035)) * min(1.0, (2035 - DEBUT + 1) / 10)
    assert f"65 ans en quatre ans est atteint en {an4}, en dix ans en {an10} ({age_2035:.2f} en 2035)".replace(
        '.', ',') in retraites
    limite_36 = ' '.join(_limite_36().split())
    assert (f"{_fr(ABSORPTION_OFFRE_SENIORS[0])} la première année et {_fr(ABSORPTION_OFFRE_SENIORS[1])} la deuxième"
            in limite_36)
    assert f"un entier de {n_min} à {n_max} ;" in limite_36 and f"début jusqu'en {LIMITE}" in limite_36
    assert f"celle de référence ({_fr(RETRAITES_REF_DUREE_ANS)} ans" in limite_36
    # Journal des changements.
    journal = ' '.join((RACINE / 'CHANGELOG.md').read_text(encoding='utf-8').split())
    assert f"`age_immediat` (domaine {_fr(bas)} à {_fr(haut)} ans ;" in journal
    assert journal.count(f"(entier, {n_min} à {n_max} ;") == 2 and f"début jusqu'en {LIMITE} seulement" in journal
    assert f"plein effet en N années ({n_min} à {n_max})" in journal
    # Phrases contradictoires (constat M5) : « rien en entier la première année » ne vaut que sans rythme écrit, et la
    # Cour n'écrit pas le raisonnement « tous ceux qui sont entre les deux âges peuvent partir aussitôt ».
    explication = ' '.join((RACINE / 'docs' / 'EXPLICATION_MODELE_ECONOMIQUE.md').read_text(encoding='utf-8').split())
    for nom, texte in (('METHODOLOGIE', ' '.join(METHODOLOGIE.split())), ('EXPLICATION', explication)):
        for m in re.finditer(r"rien ne s'applique en entier la première année", texte, re.IGNORECASE):
            avant = texte[max(0, m.start() - 60):m.start()].lower()
            assert 'sans rythme écrit' in avant, (nom, texte[m.start() - 80:m.end()])
    assert 'peuvent partir aussitôt (Cour' not in explication


def test_limite_36_g_duree_de_la_montee_illisible_resultat_hybride_declare():
    """Limite 36 g : un texte pour la durée de la montée de la durée de cotisation fait échouer le levier (aucun euro
    compté) quand l'offre de travail et le chômage gardent l'âge posé — résultat hybride, déclaré et signalé non
    valide ; un texte pour la part tout de suite rend au contraire tous les canaux neutres (test plus haut)."""
    bloc = {'age_depart': 62.0, 'duree_cotisation': 44.0, 'duree_annees_montee': 'dix'}
    _, _, rapport, _ = simuler({'retraites': dict(bloc)}, annee_debut=DEBUT)
    assert rapport['valid'] is False
    for annee in ANNEES:
        assert _groupe(rapport, annee).get('depenses', 0.0) == 0.0, annee
        assert _seniors.offre_seniors_niveau_pib({'retraites': bloc}, annee, DEBUT) == pytest.approx(
            OFFRE_SENIORS_PIB_NIVEAU_LT * ecart_compte('offre', 62.0, annee, DEBUT), abs=1e-15)
    assert 'la durée de sa montée' in ' '.join(_limite_36().split())


# Un an d'écart maintenu : âge de 63 ans quand la loi est plate (64 ans dès 2033), écart ouvert en 2033.
_PLATEAU = 2033
assert retraites_ref_age_ans(_PLATEAU) == retraites_ref_age_ans(_PLATEAU + 20) == 64.0


def _increments_d_offre(rythme_age, annees=12):
    """Incréments annuels (points de PIB) du niveau d'offre de travail pour un an d'écart maintenu, lus dans la fonction
    unique des termes."""
    niveaux = [100 * _seniors.somme_des_termes(OFFRE_SENIORS_PIB_NIVEAU_LT * t.part * t.ecart
                                               for t in _seniors.termes_ecart_age('offre', -1.0, _PLATEAU + k, _PLATEAU,
                                                                                  rythme_age)) / -1.0
               for k in range(annees)]
    return [niveaux[0]] + [b - a for a, b in zip(niveaux, niveaux[1:])]


def test_increment_d_offre_par_rythme_publie():
    """§ Canal emploi seniors (contre-vérification, constat A3) : l'incrément annuel du niveau d'offre de travail, pour
    un an d'écart maintenu, recalculé pour la règle commune, la part tout de suite et chaque montée en N années ; le
    texte donne le plus haut de chaque rythme (la phrase « jamais plus de +0,15 » ne vaut que pour la règle commune)."""
    i = METHODOLOGIE.index("**C'est un effet de NIVEAU, pas de TAUX**")
    phrase = ' '.join(METHODOLOGIE[i:i + 1400].split())
    m = re.search(r"avec la règle commune \(montée de cinq ans\), \+(\d,\d\d) point de croissance au maximum, une seule "
                  r"annee \(2030\), et jamais plus de \+(\d,\d\d)\. .*?sans la montée par générations \((\d,\d+) du long "
                  r"terme la première année, (\d,\d+) la deuxième\), d'où (\d,\d\d) point la deuxième année ; une montée "
                  r"en deux ans \(`retraites\.age_annees_montee`\) atteint (\d,\d\d) point la deuxième année, en trois ans "
                  r"(\d,\d\d) ; à partir de quatre ans, jamais plus de (\d,\d\d)\.", phrase)
    assert m, phrase
    commune = _increments_d_offre(None)
    tout_de_suite = _increments_d_offre(_seniors.RythmeAge(63.0, 63.0, None))
    montee = {n: _increments_d_offre(_seniors.RythmeAge(63.0, None, n)) for n in range(2, 11)}
    # Recalcul indépendant des tables publiées : profil du COR × N-ièmes, ou table de la règle commune.
    for n, increments in montee.items():
        niveaux = [100 * OFFRE_SENIORS_PIB_NIVEAU_LT * (_table(PHASING_OFFRE_SENIORS, k) if n == REGLE_COMMUNE else
                                                         _table(ABSORPTION_OFFRE_SENIORS, k) * min(1.0, (k + 1) / n))
                   for k in range(12)]
        assert increments == pytest.approx([niveaux[0]] + [b - a for a, b in zip(niveaux, niveaux[1:])], abs=1e-12)
    assert _nombre(m.group(1)) == pytest.approx(max(commune), abs=0.005)
    assert max(commune) == pytest.approx(commune[4], abs=1e-12)  # la cinquième année : 2030 en mode historique
    assert max(commune) <= _nombre(m.group(2))
    assert _nombre(m.group(3)) == ABSORPTION_OFFRE_SENIORS[0] and _nombre(m.group(4)) == ABSORPTION_OFFRE_SENIORS[1]
    assert _nombre(m.group(5)) == pytest.approx(max(tout_de_suite), abs=0.005) and max(tout_de_suite) == tout_de_suite[1]
    assert _nombre(m.group(6)) == pytest.approx(max(montee[2]), abs=0.005) and max(montee[2]) == montee[2][1]
    assert _nombre(m.group(7)) == pytest.approx(max(montee[3]), abs=0.005)
    assert _nombre(m.group(8)) == pytest.approx(max(max(montee[n]) for n in range(4, 11)), abs=0.005)
    assert max(max(montee[n]) for n in range(4, 11)) < _nombre(m.group(7)) < _nombre(m.group(5)) < _nombre(m.group(6))


def test_la_cle_la_loi_masque_le_rythme_meme_avec_un_age():
    """La clé « la loi » à côté d'un âge ET d'une part tout de suite : la loi seule, au bit (tolérant, signalé) ; au
    handler, aucun euro d'âge même si l'âge masqué et la part tout de suite sont dans le bloc."""
    bloc = {**LOI, 'age_depart': 60.0, 'age_immediat': 62.0}
    sortie = simuler({'retraites': {**bloc, 'indexation': 0.9}}, annee_debut=DEBUT)
    ref = simuler({'retraites': {**LOI, 'indexation': 0.9}}, annee_debut=DEBUT)
    assert sortie[2]['valid'] is False
    assert _tableaux(sortie) == _tableaux(ref)
    for annee in ANNEES:
        _, impacts = _handler({**bloc, 'indexation': 1.0}, annee)
        assert impacts['par_levier']['age_depart'] == 0.0, annee
        assert _seniors.offre_seniors_niveau_pib({'retraites': bloc}, annee, DEBUT) == 0.0


@pytest.mark.parametrize('brut,borne', [
    ({'age_depart': 65.0, 'age_annees_montee': 1}, {'age_depart': 65.0, 'age_annees_montee': 2.0}),
    ({'age_depart': 65.0, 'age_annees_montee': 30}, {'age_depart': 65.0, 'age_annees_montee': 10.0}),
    ({'age_depart': 58.0, 'age_immediat': 60.0}, {'age_depart': 60.0, 'age_immediat': 60.0}),
    ({'age_depart': 70.0, 'age_annees_montee': 4}, {'age_depart': 67.0, 'age_annees_montee': 4}),
], ids=['montee_1', 'montee_30', 'age_58', 'age_70'])
def test_lecture_macro_bornee_comme_la_porte(brut, borne):
    """Entrée brute (celle des canaux macro en mode strict, avant la porte) : âge posé et durée de la montée bornés au
    domaine comme la porte les rend au handler."""
    for annee in range(2026, 2036):
        for fonction in (_seniors.offre_seniors_niveau_pib, _seniors.chomage_seniors_ecart):
            assert fonction({'retraites': brut}, annee, DEBUT) == fonction({'retraites': borne}, annee, DEBUT)


def test_balayage_des_discontinuites_sur_le_domaine_admis():
    """Le balayage des discontinuités (scripts/scan_discontinuites.py) ne balaye une clé liée que là où la porte
    l'admet : la part tout de suite entre l'âge posé et la loi de l'année de début, la durée de la montée de l'âge avec
    un âge posé ; tout autre paramètre, son domaine. La règle est celle de la porte (`intervalle_part_tout_de_suite`)."""
    import importlib.util as iu
    spec = iu.spec_from_file_location('scan_rythme', RACINE / 'scripts' / 'scan_discontinuites.py')
    scan = iu.module_from_spec(spec)
    spec.loader.exec_module(scan)
    dom = PARAM_DOMAINS['retraites']
    d = lambda m, p, debut=None: scan.domaine_du_balayage({'retraites': m}, 'retraites', p, *dom[p], debut)  # noqa: E731
    assert d({'age_depart': 62.0}, 'age_immediat') == (62.0, 62.75)
    assert d({'age_depart': 60.0}, 'age_immediat', DEBUT) == (60.0, 63.0)
    assert d({'age_depart': 65.0}, 'age_immediat') is None
    assert d({'age_depart': 62.75}, 'age_immediat') is None
    assert d({}, 'age_immediat') is None and d({}, 'age_annees_montee') is None
    assert d({'age_depart': 65.0}, 'age_annees_montee') == dom['age_annees_montee']
    assert d({}, 'duree_annees_montee') == dom['duree_annees_montee']
    assert scan.domaine_du_balayage({}, 'tva_rate', 'taux', 0.1, 0.3) == (0.1, 0.3)
    for age in (60.0, 61.5, 62.0, 62.5):
        bas, haut = d({'age_depart': age}, 'age_immediat')
        for x in (bas, (bas + haut) / 2, haut):
            assert not _seniors.regles_du_rythme_age(age, x, None, POLICY_START_YEAR)[1], (age, x)
    # Balayer l'âge, c'est envoyer ce que le site envoie quand le visiteur le bouge : l'âge seul, sans les clés du
    # rythme qui le qualifient (comme balayer une clé dominante retire les clés qu'elle masque) ; tout son domaine.
    # Nombre d'années de montée : un entier, balayé sur ses entiers (aucune valeur admise entre deux).
    assert [scan.parametre_entier('retraites', p) for p in ('age_annees_montee', 'duree_annees_montee', 'age_depart',
                                                            'age_immediat')] == [True, True, False, False]
    porte = {'retraites': {'age_depart': 60.0, 'age_immediat': 62.0, 'age_annees_montee': 4, 'indexation': 0.9}}
    assert scan._avec(porte, 'retraites', 'age_depart', 65.0) == {'retraites': {'age_depart': 65.0, 'indexation': 0.9}}
    assert d(porte['retraites'], 'age_depart') == dom['age_depart']
    assert scan._avec(porte, 'retraites', 'age_immediat', 61.0)['retraites'] == {**porte['retraites'],
                                                                                  'age_immediat': 61.0}


def test_balayage_d_une_cle_du_rythme_apres_l_annee_limite():
    """Pour un début après l'année limite du rythme de l'âge (`_seniors.annee_debut_max_du_rythme_de_l_age`, 2028,
    dérivée du droit), la porte ignore les deux clés du rythme de l'âge : le balayage des discontinuités ne les balaye
    pas (`None`), quel que soit l'âge posé. À l'année limite, il balaye le domaine que la porte admet. La durée de la
    montée de la durée de cotisation n'a pas d'année limite. Lot de publication (26/11/2026) : la mutation R2e de la
    reprise (cette branche de `domaine_du_balayage` retirée) n'était détectée par aucun test, le balayage des
    retraites se faisant en mode historique."""
    import importlib.util as iu
    from budget_simulator.engine.cadre import ANNEE_DEBUT_MAX
    spec = iu.spec_from_file_location('scan_rythme_limite', RACINE / 'scripts' / 'scan_discontinuites.py')
    scan = iu.module_from_spec(spec)
    spec.loader.exec_module(scan)
    dom = PARAM_DOMAINS['retraites']
    d = lambda m, p, debut: scan.domaine_du_balayage({'retraites': m}, 'retraites', p, *dom[p], debut)  # noqa: E731
    limite = _seniors.annee_debut_max_du_rythme_de_l_age()
    assert limite == DEBUT, limite
    assert ANNEE_DEBUT_MAX > limite, ANNEE_DEBUT_MAX     # non-vacuité : des débuts après la limite existent
    for debut in range(limite + 1, ANNEE_DEBUT_MAX + 1):
        for age in (60.0, 62.0, 65.0):
            assert d({'age_depart': age}, 'age_immediat', debut) is None, (debut, age)
            assert d({'age_depart': age}, 'age_annees_montee', debut) is None, (debut, age)
            # La porte refuse ce que le balayage écarte : un rythme écrit pour ce début.
            assert _seniors.regles_du_rythme_age(age, None, 4, debut)[1], (debut, age)
        assert d({'duree_cotisation': 44.0}, 'duree_annees_montee', debut) == dom['duree_annees_montee']
    # À l'année limite : la part tout de suite entre l'âge posé et la loi de 2028, la durée de la montée sur son domaine.
    assert d({'age_depart': 60.0}, 'age_immediat', limite) == (60.0, 63.0)
    assert d({'age_depart': 65.0}, 'age_annees_montee', limite) == dom['age_annees_montee']
    assert not _seniors.regles_du_rythme_age(65.0, None, 4, limite)[1]


def test_balayage_d_un_nombre_d_annees_couvre_chaque_entier_du_domaine(monkeypatch):
    """La garde des discontinuités balaye un nombre d'années de montée (`parametre_entier`) sur CHAQUE entier de son
    domaine, bornes comprises, et sur rien d'autre (aucune valeur admise entre deux entiers). La dette est remplacée par
    une droite (aucun saut, donc aucune bissection) : seuls les points balayés sont lus. Contre-vérification finale
    (constat M3, mutation K09 : le dernier entier du domaine n'était plus balayé, sans qu'aucun test le voie)."""
    import importlib.util as iu
    spec = iu.spec_from_file_location('scan_grille_entiere', RACINE / 'scripts' / 'scan_discontinuites.py')
    scan = iu.module_from_spec(spec)
    spec.loader.exec_module(scan)
    vus = []

    def droite(mesures, colonne='Dette/PIB %', annee_debut=None):
        vus.append(mesures['retraites'][cle])
        return 140.0 + 0.1 * mesures['retraites'][cle]

    monkeypatch.setattr(scan, '_dette', droite)
    for cle in _seniors.CLES_ANNEES_DE_MONTEE:
        assert scan.parametre_entier('retraites', cle), cle
        lo, hi = PARAM_DOMAINS['retraites'][cle]
        vus.clear()
        sauts = scan.balayer({'retraites': {'age_depart': 65.0, 'duree_cotisation': 44.0}}, 'test', 'retraites', cle,
                             lo, hi, 41)
        assert sauts == [], sauts
        assert vus == [float(v) for v in range(math.ceil(lo), math.floor(hi) + 1)], (cle, vus)
        assert (vus[0], vus[-1]) == (lo, hi), (cle, vus)
