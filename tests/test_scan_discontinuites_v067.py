"""Garde durable : aucun saut de dette 2035 > ε hors interrupteurs 0/1 déclarés
(v0.6.7, lot 3b).

Sous-ensemble RAPIDE du balayage de ``scripts/scan_discontinuites.py`` (le
balayage complet — 10 scénarios publiés × chaque paramètre de PARAM_DOMAINS ×
41 points — reste un script, à lancer avant toute passe moteur) : TOUS les
scénarios publiés, tous les paramètres continus, 7 points par domaine, bissection
des intervalles suspects. Jusqu'à v0.8.1, deux scénarios seulement (le scénario de
référence et celui en récession profonde, les plus proches des seuils historiques).

Ce que la garde attrape : une marche réintroduite (régime, porte d'activation,
filtre) qui fait sauter la dette 2035 au franchissement d'un seuil — le défaut
corrigé par les commits « régimes continus » et « portes d'activation ». Ce
qu'elle ne garantit pas : un saut noyé dans une pente plus forte que lui sur le
même intervalle (limite déclarée du repérage par contraste ; la porte TVA a été
trouvée par lecture du code). La contre-épreuve vérifie que le repérage voit une
marche réintroduite.

Lot 1 (15/11/2026). Les retraits du lot raidissent la réponse de la dette 2035 aux
budgets. Pour le scénario publié en récession profonde (dette 2035, mode historique,
pleine précision, 1 Md€ de budget de la défense de plus) : 0,058 point en v0.8.1 ;
0,113 une fois retiré le terme d'effort de l'inflation ; 0,190 une fois retirée aussi
la cicatrice ; 0,196 à l'état final du lot. La marche réinjectée par l'ancienne
contre-épreuve, sur ce scénario, y était noyée dans la pente. Deux changements :
la garde porte sur tous les scénarios publiés (aucun saut ; même résolution) ; la
contre-épreuve porte sur un scénario SYNTHÉTIQUE défini ici, qui ne dépend de
l'encodage d'aucun programme publié et tourne aussi sans ``scenarios.json``.
"""
import importlib.util
import json
import os
from pathlib import Path

import pytest

from budget_simulator.constants import LEVIERS_NON_LIVRES
from budget_simulator.engine._param_domain import PARAM_DOMAINS

_SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'scan_discontinuites.py'
_spec = importlib.util.spec_from_file_location('scan_discontinuites', _SCRIPT)
scan = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scan)

EPSILON_PT = 1e-3
POINTS = 7


def _ids_publies():
    chemin = (os.environ.get('BUDGETLAB_SCENARIOS_JSON') or '').strip()
    if chemin and Path(chemin).exists():
        return list(json.loads(Path(chemin).read_text(encoding='utf-8')))
    return ['scenarios_json_absent']   # le test se saute (_scenarios)


SCENARIOS_GARDES = _ids_publies()


@pytest.fixture
def pleine_precision(monkeypatch):
    import budget_simulator.engine.orchestrator as orch
    monkeypatch.setattr(orch, 'round', lambda x, nd=None: float(x), raising=False)


def _scenarios():
    chemin = (os.environ.get('BUDGETLAB_SCENARIOS_JSON') or '').strip()
    if not chemin or not Path(chemin).exists():
        pytest.skip("scenarios.json introuvable (fork moteur public seul)")
    # Mode historique : mesures telles que le mode les accepte (release P :
    # sans la recette d'une seule année, cadre_harness.pour_le_mode).
    from cadre_harness import pour_le_mode
    return {k: pour_le_mode(v['apiMeasures'])
            for k, v in json.loads(Path(chemin).read_text(encoding='utf-8')).items()}


@pytest.mark.slow
@pytest.mark.parametrize('sid', SCENARIOS_GARDES)
def test_aucun_saut_hors_interrupteurs(sid, pleine_precision):
    sauts = _sauts_du_scenario(_scenarios()[sid], sid)
    assert not sauts, '\n'.join(
        f"{s['parametre']} @ {s['x']:.6g} : {s['saut_dette_2035']:+.4f} pt (divergence {s['divergence']})"
        for s in sauts)


# Scénario SYNTHÉTIQUE qui porte les trois clés du rythme écrit par un programme (26/11/2026, reprise après la
# contre-vérification, constat A1) : 60 ans dont 62 tout de suite, le reste en quatre ans, et une durée de cotisation
# de 44 ans en dix ans. La garde des scénarios publiés ne voit les clés que si le fichier de scénarios du site les
# porte ; celle-ci ne dépend d'aucune copie du site et tourne dans les deux modes (en strict, une valeur balayée que
# la porte refuse fait lever la simulation : c'est ainsi que le défaut A1 s'est vu).
SCENARIO_RYTHMES = {'retraites': {'age_depart': 60.0, 'age_immediat': 62.0, 'age_annees_montee': 4,
                                  'duree_cotisation': 44.0, 'duree_annees_montee': 10, 'indexation': 0.95}}


@pytest.mark.parametrize('strict', [False, True], ids=['tolerant', 'strict'])
def test_aucun_saut_sur_un_scenario_qui_porte_les_cles_du_rythme(strict, pleine_precision, monkeypatch):
    """Tous les paramètres du levier des retraites balayés sur ce scénario, comme la garde le fait sur un scénario
    publié : aucun refus en strict, aucun saut ; et le balayage de l'âge n'est pas vacant (tout son domaine)."""
    monkeypatch.setenv('BUDGETLAB_STRICT', '1' if strict else '')
    lo, hi = PARAM_DOMAINS['retraites']['age_depart']
    assert scan.domaine_du_balayage(SCENARIO_RYTHMES, 'retraites', 'age_depart', float(lo), float(hi)) == (lo, hi)
    sauts = _sauts_du_scenario(SCENARIO_RYTHMES, 'rythmes', leviers=('retraites',))
    assert not sauts, '\n'.join(
        f"{s['parametre']} @ {s['x']:.6g} : {s['saut_dette_2035']:+.4f} pt (divergence {s['divergence']})"
        for s in sauts)


def _sauts_du_scenario(mesures, sid, leviers=None):
    """Sauts de dette 2035 au-delà de ε, chaque paramètre continu balayé à ``POINTS`` points (``leviers`` : tous
    ceux du registre par défaut)."""
    sauts = []
    for levier, domaine in PARAM_DOMAINS.items():
        if leviers is not None and levier not in leviers:
            continue
        # Release E : un levier non livré (squelette) refuse toute valeur non
        # neutre ; il est balayé quand son chantier le retire de la liste.
        if levier in LEVIERS_NON_LIVRES:
            continue
        for param, (lo, hi) in domaine.items():
            # v0.6.10 : un paramètre masqué par un mode exclusif n'est pas lu
            # (balayage plat, qui ne testait rien) et la porte le rejette en
            # strict ; son canal est balayé par la clé qui le masque.
            if param in scan.DRAPEAUX or scan.parametre_masque(mesures, levier, param):
                continue
            # 26/11/2026 : un paramètre lié (rythme de l'âge) est balayé là où la porte l'admet dans le
            # scénario, ou pas du tout (non lu) ; tout autre paramètre sur son domaine, comme avant.
            bornes = scan.domaine_du_balayage(mesures, levier, param, float(lo), float(hi),
                                              scan.annee_debut_du_balayage(levier))
            if bornes is None:
                continue
            sauts += [s for s in scan.balayer(mesures, sid, levier, param, *bornes, POINTS)
                      if abs(s['saut_dette_2035']) > EPSILON_PT]
    return sauts


# Scénario SYNTHÉTIQUE de la contre-épreuve (lot 1) : une consolidation qui monte en
# charge — rabot uniforme de 9 % des dépenses (une première marche l'année 1, une
# seconde l'année 2, sous le plafond de 5 % du PIB par mesure) et 300 000 postes de
# moins dans la fonction publique (environ 0,1 point de PIB de plus par an pendant six
# ans). L'écart de production y passe par −2 % pendant que les impulsions de la montée
# en charge sont stockées : c'est là que l'ancienne marche du régime de récession
# jouait. Mesuré à 7 points, sur les quatre balayages ci-dessous : 2,0 à 2,1 points de
# dette 2035 du retrait du terme d'effort de l'inflation au recalage du coefficient des
# transferts (2,4 en v0.8.1 sur les deux balayages de l'impôt sur le revenu). Le seuil
# de 0,1 point ne décide pas : quand le repérage par contraste ne voit pas la marche, le
# saut rapporté est nul. La marge se lit donc sur l'amplitude de la marche. Mesuré en la
# réduisant (poids du régime 0 → a au franchissement ; a = 1 ici) : la contre-épreuve la
# voit encore à une amplitude 3 à 9 fois plus petite, selon l'état du moteur (a = 0,3
# après le seul retrait du terme d'effort de l'inflation, 0,11 une fois la cicatrice
# retirée, 0,2 en v0.8.1) ; en deçà, elle ne la voit plus et rougit.
#
# Re-déclaré le 23/11/2026 (vague du moteur, lot L11), troisième composante : 30 Md€ de
# crédits de l'État en moins dès la première année. Cause instruite de la contre-épreuve
# devenue vacante (0,0 avec la marche) : l'écart de production de départ passé de −0,7 %
# à +0,2 % (décision G1, commit « écart de production de départ +0,2 % ») a relevé l'écart
# de 2026 du scénario de −2,11 % à −1,40 %. Aucun des quatre balayages ne le fait plus
# franchir −2 % en 2026 (−1,52 % à −0,97 %) ; il reste sous −2 % de 2027 à 2033, et le seul
# franchissement, en 2034, ne déplace pas la dette 2035 (plus aucune impulsion à pondérer).
# Mesuré le long de la vague : 3,56 points vus juste avant G1 (après la pente de Phillips),
# 0,0 dès G1, toujours 0,0 à la tête assemblée. Avec la troisième composante (sous le plafond de 5 % du PIB par mesure, que le
# rabot touche dès 10 %), l'écart de 2026 vaut −2,04 % (−2,19 % à −1,64 % sur les
# balayages) : la marche y est vue à 3,9 points (décote, investissement des collectivités) ;
# à amplitude réduite, vue à a = 0,2 (0,76 point), plus à a = 0,15. Elle reste vue pour un
# écart de départ de 0 à +0,4 %, plus à −0,3 % ni à +0,7 % : la contre-épreuve dépend du
# franchissement du seuil en 2026 ; si elle redevient vacante, le message d'échec donne
# l'écart de 2026 aux bornes de chaque balayage (recaler la troisième composante).
# Écarté : balayer les crédits de l'État eux-mêmes (écart de 2026 de −2,7 % à −0,7 %) ;
# la marche y est noyée dans la pente (limite déclarée du repérage par contraste).
SCENARIO_SYNTHETIQUE = {'rabot_uniforme': {'taux_reduction': 0.09},
                        'fonction_publique': {'effectifs': -300000},
                        'depenses_publiques': {'credits_etat': -30.0}}
BALAYAGES_DE_LA_CONTRE_EPREUVE = (('impot_revenu', 'taux_superieur'), ('impot_revenu', 'decote'),
                                  ('collectivites', 'investissement'), ('recherche_publique', 'budget'))
SEUIL_DE_LA_MARCHE = -0.02   # ex-« gap < −2 % » du régime de récession (engine/_regimes.py)


def _sauts_synthetiques():
    sauts = []
    for levier, param in BALAYAGES_DE_LA_CONTRE_EPREUVE:
        lo, hi = PARAM_DOMAINS[levier][param]
        sauts += scan.balayer(SCENARIO_SYNTHETIQUE, 'synthetique', levier, param, float(lo), float(hi), POINTS)
    return sauts


def _ecarts_2026_aux_bornes():
    """Diagnostic d'une contre-épreuve vacante : écart de production de 2026 (en %)
    du scénario synthétique aux deux bornes de chaque balayage. La marche n'est vue
    que si l'un d'eux encadre le seuil de −2 %."""
    ecarts = {}
    for levier, param in BALAYAGES_DE_LA_CONTRE_EPREUVE:
        lo, hi = PARAM_DOMAINS[levier][param]
        ecarts[f'{levier}.{param}'] = tuple(
            round(float(scan._simuler(scan._avec(SCENARIO_SYNTHETIQUE, levier, param, float(x)))[1]
                        ['Output_Gap %'].iloc[1]), 3) for x in (lo, hi))
    return ecarts


def test_la_garde_n_est_pas_vide(pleine_precision, monkeypatch):
    """Contre-épreuve : le repérage de la garde, à ``POINTS`` points, sans marche,
    ne voit rien sur le scénario synthétique ; avec l'ancienne MARCHE du régime de
    récession réinjectée (×1,15 dès gap < −2 % ou écart de chômage > 2 pts), il la
    voit, de plus de 0,1 point de dette 2035.

    Jusqu'au lot 1, la contre-épreuve visait un balayage d'un programme publié (le
    budget de la défense du scénario en récession profonde, −2,06 pt) ; elle dépendait
    de son encodage et sautait sans ``scenarios.json``.

    23/11/2026 (lot L11) : scénario synthétique recalé sur le seuil après l'écart de
    production de départ +0,2 % (voir le commentaire de ``SCENARIO_SYNTHETIQUE``) ; la
    marche réinjectée et le seuil de 0,1 point sont inchangés.

    Re-déclaré le 24/11/2026 : le régime de récession des multiplicateurs et son poids
    ``poids_recession`` sont retirés (décision du mainteneur du 23/11/2026, e4b8921) ; la
    contre-épreuve ne peut plus remplacer ce poids. La même marche (× 1,15 dès gap < −2 %
    ou écart de chômage > 2 pts) est réinjectée à la sortie de
    ``FiscalMultipliers.get_multiplier``, là où le poids agissait ; seuil de 0,1 point
    inchangé (marche vue à 3,58 points sur la tête 9a504d6 : décote, investissement des
    collectivités)."""
    assert not [s for s in _sauts_synthetiques() if abs(s['saut_dette_2035']) > EPSILON_PT]
    from budget_simulator.simulator import FiscalMultipliers
    vrai = FiscalMultipliers.get_multiplier

    def avec_la_marche(self, effort_type, composition, economic_state, year, measure_id=None):
        m = vrai(self, effort_type, composition, economic_state, year, measure_id)
        g, u = economic_state.get('output_gap', 0), economic_state.get('unemployment_gap', 0)
        return m * (1.15 if (g < SEUIL_DE_LA_MARCHE or u > 0.02) else 1.0)
    monkeypatch.setattr(FiscalMultipliers, 'get_multiplier', avec_la_marche)
    sauts = _sauts_synthetiques()
    assert max((abs(s['saut_dette_2035']) for s in sauts), default=0.0) > 0.1, (
        f"contre-épreuve vacante ; sauts {sauts} ; écart de production de 2026 (%) aux bornes "
        f"des balayages, seuil {SEUIL_DE_LA_MARCHE:+.0%} : {_ecarts_2026_aux_bornes()}")
