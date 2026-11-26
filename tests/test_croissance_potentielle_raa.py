"""Croissance potentielle : le tendanciel suit la prévision année par année (arbitrage du mainteneur du 23/11/2026, au
soir, sujet 9), 2025 et 2026 compris (lot de corrections sourcées de la nuit du 25 au 26/11/2026).

Source : la prévision du Gouvernement, telle que la reproduisent deux avis du Haut Conseil des finances publiques
(copies locales du dépôt parent, docs/plans/veille-2026-11-24/projections/) :
- avis n° 2026-3 sur le rapport annuel d'avancement, tableau 11, ligne « Gouvernement (RAA 26), 10 avr. » : 1,2 / 1,2 /
  1,2 / 1,2 / 1,0 de 2025 à 2029 (hcfp_2026-3_raa2026.txt, l. 1151-1166 ; le texte, l. 1151-1152 : « Elle est de 1,2 % par
  an (1,0 % en 2029, Tableau 11) ») ;
- avis n° 2026-5 sur le projet de loi de finances pour 2027, tableau 17, ligne « Gouvernement, 18 sept » : 1,2 / 1,2 /
  1,2 / 1,2 / 1,0 / 1,0 de 2025 à 2030 (hcfp_2026-5_plf2027.txt, l. 2062-2078), le tableau dont le moteur tire déjà
  l'écart de production de départ (+0,2 % en 2025).
La mission Jaravel/Ragot/Tavernier/Valla (07/2026) reprend la prévision pour 2027 à 2029 et la juge plausible
(docs/plans/suite-backlog-2026-11/sources-rythmes-base/pdf/mission.txt, l. 389-394) ; au-delà, « en prolongeant au-delà
de 2029 les hypothèses du RAA » (l. 1169-1170).
Le moteur : 1,2 % de 2025 à 2028, 1,0 % dès 2029 et au-delà. Jusqu'au 26/11/2026, il gardait 1,1 % pour 2025 et 2026 en
écrivant la source muette sur ces années : les deux tableaux donnent 1,2 %.
Le tendanciel d'entrée (publié pour 2025, consommé en 2026) est UNE valeur : la source doit donner la même pour 2025 et
2026 (garde ci-dessous). L'hystérèse joue comme avant, ses bornes (−0,4 / +0,1 point) suivant le profil ; ses seuils
lisent la moyenne 2027-2030 de la prévision, 1,1 % (CROISSANCE_POTENTIELLE_MISSION), inchangée.
"""
import re
from pathlib import Path

import pytest

from budget_simulator import constants as C
from budget_simulator.simulator import BudgetSimulatorV45

RACINE = Path(__file__).resolve().parent.parent
PROFIL = {2025: 0.012, 2026: 0.012, 2027: 0.012, 2028: 0.012, **{a: 0.010 for a in range(2029, 2041)}}


def test_le_profil_de_la_prevision():
    assert C.CROISSANCE_POTENTIELLE_RAA_2026 == {2025: 0.012, 2026: 0.012, 2027: 0.012, 2028: 0.012, 2029: 0.010}
    assert C.CROISSANCE_POTENTIELLE == 0.012
    for annee, valeur in PROFIL.items():
        assert C.croissance_potentielle_de_l_annee(annee) == pytest.approx(valeur, abs=1e-15), annee


def test_2025_et_2026_valent_la_source():
    """Tableau 11 de l'avis n° 2026-3 et tableau 17 de l'avis n° 2026-5 du HCFP, ligne du Gouvernement : 1,2 % en 2025
    et en 2026. Rouge sur 7961dca (1,1 %, « la source est muette »)."""
    assert C.croissance_potentielle_de_l_annee(2025) == 0.012
    assert C.croissance_potentielle_de_l_annee(2026) == 0.012


def test_le_tendanciel_d_entree_sert_2025_et_2026():
    """Une seule valeur est publiée pour 2025 et consommée en 2026 (``base_params['croissance_potentielle']``) : la
    prévision doit donner la même pour ces deux années, sinon le moteur ne saurait pas la porter."""
    assert C.CROISSANCE_POTENTIELLE == C.CROISSANCE_POTENTIELLE_RAA_2026[2025] == C.CROISSANCE_POTENTIELLE_RAA_2026[2026]
    assert BudgetSimulatorV45(periods=1).base_params['croissance_potentielle'] == C.CROISSANCE_POTENTIELLE


def test_les_seuils_d_hysteresis_lisent_toujours_la_moyenne_2027_2030():
    """Les seuils d'hystérèse du chômage et du potentiel sont exprimés en écart à la moyenne 2027-2030 de la prévision
    (1,2 ; 1,2 ; 1,0 ; 1,0 → 1,1 %) : le tendanciel de 2026 ne les déplace pas."""
    assert C.CROISSANCE_POTENTIELLE_MISSION == 0.011
    moyenne = sum(C.croissance_potentielle_de_l_annee(a) for a in range(2027, 2031)) / 4
    assert C.CROISSANCE_POTENTIELLE_MISSION == pytest.approx(moyenne, abs=1e-15)
    assert C.HYSTERESE_CHOMAGE_ECART_HAUT == pytest.approx(0.020 - 0.011, abs=1e-15)
    assert C.HYSTERESE_POTENTIEL_ECART_BAS == pytest.approx(-0.020 - 0.011, abs=1e-15)


def test_plus_de_source_muette_dans_les_textes():
    """Garde négative : ni le code ni la Documentation n'écrivent plus que la source se tait sur 2026."""
    motif = re.compile(r"source (est|serait) muette|source ne dit rien de 2026|ne dit rien\s+de\s+2026")
    fichiers = [RACINE / 'budget_simulator' / 'constants.py', RACINE / 'budget_simulator' / 'engine' / 'growth.py',
                RACINE / 'docs' / 'METHODOLOGIE.md', RACINE / 'docs' / 'EXPLICATION_MODELE_ECONOMIQUE.md']
    trouves = {p.name: len(motif.findall(' '.join(p.read_text(encoding='utf-8').split()))) for p in fichiers}
    assert not {nom: n for nom, n in trouves.items() if n}, trouves


@pytest.fixture(scope='module')
def pleine_precision():
    import budget_simulator.engine.orchestrator as orch
    mp = pytest.MonkeyPatch()
    mp.setattr(orch, 'round', lambda x, n=None: float(x), raising=False)
    yield
    mp.undo()


@pytest.mark.parametrize('annee_debut', [2028, 2031, None], ids=['cadre_2028', 'cadre_2031', 'historique'])
def test_le_tendanciel_consomme_suit_le_profil(pleine_precision, annee_debut):
    """Programme vide (budget voté en mode cadre, statu quo en historique), quinze ans : le tendanciel publié de chaque
    année (celui qu'elle consomme) est celui de la prévision, à 1e-12 point ; aucune hystérèse ne joue."""
    kw = {} if annee_debut is None else {'annee_debut': annee_debut}
    _, detail, _ = BudgetSimulatorV45(periods=15, mesures={}, **kw).simulate()
    for annee, r in detail.set_index('Année').iterrows():
        assert r['Croissance_Potentielle %'] == pytest.approx(100 * PROFIL[annee], abs=1e-12), annee


def test_les_bornes_de_l_hysteresis_suivent_le_profil(pleine_precision):
    """Consolidation sévère (hystérèse négative active) : le tendanciel de chaque année reste dans [profil − 0,4 ;
    profil + 0,1] point, et passe sous le profil (non-vacuité)."""
    mesures = {'depenses_publiques': {'credits_etat': -60.0, 'ondam': -10.0},
               'prestations_menages': {'solidarite': -30.0, 'pensions': -20.0}}
    _, detail, _ = BudgetSimulatorV45(periods=15, mesures=mesures).simulate()
    t = detail.set_index('Année')['Croissance_Potentielle %']
    for annee, v in t.items():
        assert 100 * (PROFIL[annee] - C.HYSTERESE_POTENTIEL_MARGE_BASSE) - 1e-12 <= v, annee
        assert v <= 100 * (PROFIL[annee] + C.HYSTERESE_POTENTIEL_MARGE_HAUTE) + 1e-12, annee
    assert any(v < 100 * PROFIL[a] - 1e-6 for a, v in t.items()), dict(t)
