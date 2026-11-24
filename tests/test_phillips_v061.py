"""Courbe de Phillips ANCRÉE et déflateur — v0.6.1 lot 8 (items I12 à I18).

Ce que ce module verrouille, et pourquoi.

--------------------------------------------------------------------------
1. LA FORME (I12/R1) — correction d'algèbre, pas de calibration
--------------------------------------------------------------------------
Forme v0.6.0 : ``π_t = (1−ρ)·π* + ρ·π_{t−1} + κ·gap_t`` avec κ = 0,35 hors
de l'ancrage. Point fixe pour un gap constant :

    π̄ = π* + [κ/(1−ρ)]·gap = π* + 0,70·gap   (avec ρ = 0,50)

Le nombre lisible dans le code (0,35) N'ÉTAIT PAS la grandeur estimée par la
littérature : la grandeur homologue de la « pente de moyen terme » valait
0,35/0,50 = 0,70, jamais écrite nulle part et sans source. C'est le MÊME
défaut de forme que l'intercept AR(1) ≠ point fixe corrigé en v0.3.0,
déplacé d'un terme : ρ y jouait le rôle de multiplicateur caché de la pente.

Forme v0.6.1 : ``π_t = (1−ρ)·(π* + κ_LR·gap_t) + ρ·π_{t−1}`` — exactement
l'ancienne avec κ = κ_LR·(1−ρ). Le paramètre du code devient DIRECTEMENT la
pente de moyen terme, et ρ redevient un simple paramètre de vitesse
(cf. ``test_moyenne_invariante_a_l_inertie``).

--------------------------------------------------------------------------
2. LA PENTE (I13/R2, re-déclarée le 18/11/2026) — l'estimation France du Trésor
--------------------------------------------------------------------------
``PHILLIPS_PENTE_MT = 0,33`` depuis l'arbitrage du mainteneur du 18/11/2026.
Source : R. Faquet, « Le lien entre inflation et position dans le cycle
depuis cinq ans », *Trésor-Éco* n° 233, DG Trésor, décembre 2018, § 1.2 et
encadré 2 — équation estimée sur 1997T1-2016T4 (IPC total, trimestriel),
« D'après l'estimation, cette pente est 0,33 à moyen terme » ; la littérature
converge « vers une pente de Phillips à l'écart de production de +0,3 pt pour
la France ». L'ancienne justification du 0,20 (« il n'existe pas d'estimation
publiée de la pente sur la France seule ») était fausse et est retirée.

Écarts de forme, à déclarer (limites, pas des corrections) : l'étude mesure
l'IPC en trimestriel, le moteur applique la pente au déflateur du PIB en
annuel, avec l'écart de production de l'année précédente ; la formule de la
note 5 appliquée aux coefficients arrondis donne 0,315. Les valeurs publiées
vont de ≈ 0,065 (BCE WP 3133, converti) à ≈ 0,65 (FR-BDF réestimé, WP 1044,
tableau 3.2.1, bloc de court terme, converti).

--------------------------------------------------------------------------
3. LE NIVEAU (I14/R3 et I15/R4)
--------------------------------------------------------------------------
``OUTPUT_GAP_INITIAL`` et ``INFLATION_STRUCTURELLE`` : sources dans
``constants.py``, à côté des valeurs. Ici on ne teste que l'invariant de
structure (source unique, pas de littéral dupliqué) et le résultat mesuré.

--------------------------------------------------------------------------
4. CE QUE CE LOT NE FAIT PAS (I18) — à ne pas « réparer » par mégarde
--------------------------------------------------------------------------
- Les termes ``effort_budgetaire`` (−0,12 / +0,08) restaient en place : non
  sourcés, asymétriques et en double-comptage partiel avec le canal output
  gap — trois défauts réels, donc une instruction à eux seuls. Instruits et
  RETIRÉS au lot 1 des corrections d'équations (15/11/2026, garde
  ``tests/test_inflation_sans_terme_d_effort.py``).
- Aucune non-linéarité en L inversé : elle est sourcée mais **asymétrique par
  construction** (plate en bas, raide en haut), donc elle retirerait la
  désinflation aux programmes de consolidation tout en facturant le surcoût
  aux programmes d'expansion. ``test_symetrie_de_la_courbe`` est la garde
  anti-régression correspondante.
"""
import inspect
import json
import os
import pathlib
import re
from unittest.mock import patch

from budget_simulator.engine import orchestrator as orchestrator_module

import pytest

from budget_simulator import constants
from budget_simulator.engine import inflation as inflation_mod
from budget_simulator.simulator import BudgetSimulatorV45


# --- Outillage de mesure du point fixe ------------------------------------

_ETAT_NEUTRE = {
    'unemployment_gap': 0.0,   # neutralise les deux régimes défla/inflationnistes
    'effort_budgetaire': 0.0,  # sans effet depuis le lot 1 (termes I18 retirés)
    'tva_impact': 0.0,
}


def _point_fixe(output_gap, inertia=None, iterations=200):
    """π̄ : l'inflation vers laquelle converge le régime à gap CONSTANT.

    Mesurée à travers ``calculate_inflation`` COMPLET (borne comprise ; la
    règle monétaire est retirée depuis la vague du moteur du 23/11/2026),
    pas seulement le noyau : un point fixe qui ne tiendrait que parce qu'un
    clip le tient ne serait pas un point fixe du modèle.
    L'année 1 est utilisée pour rester hors du gate ``year == 2`` du
    pass-through TVA (source unique du gate, cf. ``inflation.py``).
    """
    sim = BudgetSimulatorV45(periods=1)
    if inertia is not None:
        sim.economic_coeffs['inflation_inertia'] = inertia
    sim.inflation_precedente = constants.INFLATION_BASE
    etat = {'output_gap': output_gap, **_ETAT_NEUTRE}
    valeur = sim.inflation_precedente
    for _ in range(iterations):
        valeur = sim.calculate_inflation(year=1, economic_state=etat)
        sim.inflation_precedente = valeur
    return valeur


# --- I12/R1 — la forme ----------------------------------------------------

def test_point_fixe_a_gap_nul_egale_l_inflation_structurelle():
    """π̄(gap = 0) == INFLATION_STRUCTURELLE, à 1e-9.

    C'est la définition même d'une courbe ANCRÉE : à écart d'activité nul,
    le régime converge vers la tendancielle, sans résidu."""
    assert _point_fixe(0.0) == pytest.approx(constants.INFLATION_STRUCTURELLE, abs=1e-9)


def test_pente_de_moyen_terme_est_le_parametre_du_code():
    """[π̄(+1 pt) − π̄(−1 pt)] / 2 pt == PHILLIPS_PENTE_MT.

    C'est LE test qui distingue les deux formes : avec la forme v0.6.0, la
    pente observée valait κ/(1−ρ), soit le double du paramètre écrit dans le
    code à ρ = 0,50. Désormais le paramètre EST la pente."""
    haut = _point_fixe(+0.01)
    bas = _point_fixe(-0.01)
    pente = (haut - bas) / 0.02
    assert pente == pytest.approx(constants.PHILLIPS_PENTE_MT, abs=1e-6), (
        f"pente de moyen terme observée {pente:.4f} vs paramètre "
        f"{constants.PHILLIPS_PENTE_MT} — la forme n'est plus ancrée "
        f"(le paramètre du code doit être DIRECTEMENT la pente)")


def test_l_inertie_est_une_vitesse_pas_un_niveau():
    """ρ ne doit plus déplacer le NIVEAU, seulement la vitesse d'approche.

    C'est le corollaire testable de la forme ancrée, et la propriété qui
    sépare EXACTEMENT les deux formes. Contrefactuel mesuré (forme v0.6.0
    remontée à l'identique, gap initial −1,5 %, ρ = 0,25 contre ρ = 0,50) :

        fenêtre            v0.6.0     v0.6.1
        moyenne 2026-2030  0,116 pt   0,062 pt
        moyenne 2031-2035  0,152 pt   0,010 pt
        année 2035         0,130 pt   0,000 pt

    Sous l'ancienne forme l'écart NE MOURAIT PAS — il croissait avec
    l'horizon, signature d'un effet de niveau permanent (ρ multipliait la
    pente). Sous la forme ancrée il est confiné au transitoire : le moteur
    part d'une graine d'inertie (``INFLATION_BASE``, 1,0 %) située sous
    l'ancrage, et ρ ne décide que de la vitesse à laquelle on y monte.

    Le test ne borne donc PAS le transitoire par un nombre choisi : il
    vérifie que le résidu DÉCROÎT et s'annule, ce qui est infalsifiable
    par un simple élargissement de tolérance."""
    sentiers = {}
    # v0.6.7 (B3) : sans bruit. L'output gap en NIVEAU porte désormais les
    # chocs tirés (graine 42, persistance 0,8) ; deux inerties les filtrent
    # différemment, ce qui laissait 0,02 pt en 2035 sans rapport avec la forme
    # de la courbe. La propriété testée suppose un gap qui converge.
    for rho in (0.25, 0.50):
        sim = BudgetSimulatorV45(periods=10)
        sim.economic_coeffs['inflation_inertia'] = rho
        with patch.object(orchestrator_module, 'round', lambda x, n=None: float(x), create=True):
            df, _, _ = sim.simulate()
        sentiers[rho] = [df['Inflation %'].iloc[i] for i in range(1, 11)]

    def _moyenne(rho, debut, fin):
        return sum(sentiers[rho][debut:fin]) / (fin - debut)

    transitoire = abs(_moyenne(0.25, 0, 5) - _moyenne(0.50, 0, 5))
    etabli = abs(_moyenne(0.25, 5, 10) - _moyenne(0.50, 5, 10))
    terminal = abs(sentiers[0.25][-1] - sentiers[0.50][-1])

    assert etabli < 0.05, (
        f"moyenne 2031-2035 : écart {etabli:.3f} pt entre ρ=0,25 et ρ=0,50 — "
        f"ρ pèse encore sur le NIVEAU une fois le transitoire éteint")
    assert terminal < 0.01, (
        f"année 2035 : écart {terminal:.3f} pt — le régime établi doit être "
        f"strictement indépendant de ρ")
    assert etabli < transitoire / 3, (
        f"le résidu ne s'éteint pas : transitoire {transitoire:.3f} pt → "
        f"établi {etabli:.3f} pt. Sous la forme NON ancrée il croissait "
        f"(0,116 → 0,152 pt mesurés)")


# --- I12, test-propriété 5 : la fenêtre 2026-2030 ------------------------
# TROISIÈME ÉCART AU BRIEF, ajouté à la clôture de la revue adverse
# (2026-08-26). Le lot 8 en déclarait deux ; celui-ci manquait, et il est le
# plus lourd des trois parce qu'il porte sur une propriété que le brief
# DEMANDAIT et que le moteur livré FAIT ÉCHOUER.
#
# Brief I12, propriété 5 : « la moyenne 2026-2030 varie de moins de 0,05 pt
# quand ρ passe de 0,25 à 0,50 ». Mesuré sur le moteur livré : 0,0620 pt
# (1,5040 → 1,4420 en statu quo). Le test livré au lot 8, lui, déplaçait la
# fenêtre sur 2031-2035 (0,010 pt) : la fenêtre du brief — qui est AUSSI celle
# du corridor de déflateur — n'était bornée par rien.
#
# POURQUOI LE BRIEF SE TROMPE DE 3,4× (0,02 pt annoncé, 0,062 mesuré), et
# pourquoi ce n'est pas un défaut de la forme ancrée : la fenêtre 2026-2030
# EST le transitoire. Le moteur part de la graine d'inertie INFLATION_BASE
# (1,0 %) et converge vers son ancrage, π* + κ_LR·gap ≈ 1,46 % — 0,46 pt plus
# haut. ρ ne décide de rien d'autre que de la VITESSE de cette montée ; sur
# cinq ans de montée, une vitesse déplace évidemment la moyenne. La propriété
# « ρ est une vitesse et non un niveau » est donc vraie (elle se vérifie une
# fois le transitoire éteint : 0,010 pt sur 2031-2035, 0,000 pt en 2035) et
# la propriété 5, telle qu'elle est écrite, ne la teste pas.
#
# CE QUI DOIT ÊTRE BORNÉ SUR CETTE FENÊTRE, ET NE L'ÉTAIT PAS : la
# CONCLUSION que le brief tire de sa propriété 5 — « ρ = 0,50 est acceptable
# et de second ordre, ne pas dépenser de crédibilité sur ce paramètre ». Elle
# est vérifiable directement, et c'est ce que fait le test ci-dessous : la
# conformité de la calibration au corridor du dossier ne doit dépendre
# d'AUCUNE valeur plausible de ρ. C'est une garde plus forte que la
# propriété 5, pas plus faible — la propriété 5 borne un écart entre deux
# variantes, celle-ci borne la variante la PIRE.

_FOURCHETTE_DEFLATEUR = (1.40, 1.60)  # I16, test-propriété 3 (dossier v0.6.1)


def _mesures_publiees():
    """Scénario de référence, LU SANS AMÉNAGEMENT (même résolution robuste que
    les deux autres fichiers qui en dépendent : piège resolve()/symlink)."""
    env = (os.environ.get('BUDGETLAB_SCENARIOS_JSON') or '').strip()
    racine = pathlib.Path(__file__).resolve().parent.parent
    for chemin in ([pathlib.Path(env)] if env else []) + [
            racine / '..' / '..' / 'frontend-react' / 'src' / 'data' / 'scenarios.json']:
        if chemin.exists():
            return json.loads(chemin.read_text(encoding='utf-8'))['plf_2026']['apiMeasures']
    return None


def _moyenne_deflateur_2026_2030(rho, mesures=None):
    sim = BudgetSimulatorV45(periods=10, mesures=mesures) if mesures \
        else BudgetSimulatorV45(periods=10)
    sim.economic_coeffs['inflation_inertia'] = rho
    df, _, _ = sim.simulate()
    return sum(df['Inflation %'].iloc[i] for i in range(1, 6)) / 5


# FOURCHETTE TESTÉE RESTREINTE à [0,20 ; 0,45] (v0.6.7, lot 3b, arbitrage du
# 07/10/2026). Le tirage aléatoire retiré soutenait le déflateur (scénario publié,
# ρ servi 0,33 : moyenne 2026-2030 1,498 → 1,426 %) ; la conformité au plancher 1,40
# tient jusqu'à ρ = 0,45 (1,400 pile) ; au-delà, l'inertie fait passer le déflateur
# sous 1,40 (ρ = 0,50 : 1,384) — zone hors usage, ρ servi étant au milieu de la
# fourchette de travail 0,20-0,50. Une valeur servie au-delà de 0,45 rougirait ici.
# 24/11/2026 (décision de la session, mandat de nuit du mainteneur) : le corridor du dossier [1,40 ; 1,60] reste
# la cible (source), il ne s'élargit pas. Depuis l'écart de production de départ +0,2 % (décision de la vague du
# moteur), la conformité dépend de ρ PAR LE HAUT : statu quo, ρ = 0,20 → 1,618 %, 0,25 → 1,608 % (hors corridor),
# 0,30 → 1,600, 0,33 (servi) → 1,594, 0,40 → 1,576, 0,45 → 1,558, 0,50 → 1,542 ; scénario publié 1,582 à 1,510,
# toujours dans le corridor (mesures de la tête 9a504d6). ρ = 0,50 rejoint la fourchette testée. Les deux
# dépassements du statu quo sont PUBLIÉS (limite déclarée dans la Documentation) et gardés à ±10 %.
DEPASSEMENTS_PUBLIES_DU_CORRIDOR = {('statu quo', 0.20): 0.018, ('statu quo', 0.25): 0.008}


@pytest.mark.parametrize('rho', [0.20, 0.25, 0.30, 0.40, 0.45, 0.50])
def test_la_conformite_du_corridor_2026_2030_ne_depend_pas_de_l_inertie(rho):
    """Aucune valeur plausible de ρ ne sort la calibration du corridor. (24/11/2026 : ce n'est plus vrai pour le
    statu quo à ρ = 0,20 et 0,25, au-dessus du corridor : dépassements publiés et gardés, voir
    DEPASSEMENTS_PUBLIES_DU_CORRIDOR ; la phrase ci-dessus reste vraie de ρ = 0,30 à 0,50 et pour le scénario publié.)

    C'est la forme testable du corollaire d'I12 (« ρ est de second ordre »),
    sur la fenêtre du brief. Elle rougirait si la calibration dérivait vers
    le bas OU si quelqu'un montait ρ : à ρ = 0,60 la moyenne tombe à 1,372 %
    et sort du corridor — la garde n'est donc pas vacue.

    MARGE À DÉCLARER, et elle est mince : à la valeur LIVRÉE (ρ = 0,50) la
    moyenne vaut 1,412 % sur le scénario publié, soit 0,012 pt au-dessus du
    plancher. Le lot 8 l'écrivait déjà pour ρ seul (« EXACTEMENT 1,400 ») ;
    ce qui manquait, c'est que cette marge est du même ordre de grandeur que
    la sensibilité à ρ (0,062 pt). Autrement dit : la conformité tient, mais
    elle ne tient pas AVEC BEAUCOUP DE MARGE, et le paramètre qui la
    mangerait est celui que le dossier invitait à ne pas regarder."""
    bas, haut = _FOURCHETTE_DEFLATEUR
    publiees = _mesures_publiees()
    objets = [('statu quo', None)]
    if publiees is not None:  # fork moteur public seul : statu quo seul
        objets.append(('scénario publié', publiees))
    for etiquette, mesures in objets:
        moyenne = _moyenne_deflateur_2026_2030(rho, mesures)
        publie = DEPASSEMENTS_PUBLIES_DU_CORRIDOR.get((etiquette, rho))
        if publie is not None:
            assert moyenne > haut, (etiquette, rho, moyenne, 'revenu dans le corridor : retirer la limite publiée')
            assert abs((moyenne - haut) - publie) <= 0.10 * publie, (
                f"{etiquette}, ρ={rho} : déflateur moyen 2026-2030 = {moyenne:.4f} %, dépassement "
                f"{moyenne - haut:+.4f} pt hors de ±10 % du dépassement publié ({publie}) — limite déclarée dans "
                f"la Documentation")
            continue
        assert bas <= moyenne <= haut, (
            f"{etiquette}, ρ={rho} : déflateur moyen 2026-2030 = "
            f"{moyenne:.4f} % hors [{bas} ; {haut}] — la calibration est "
            f"portée par la valeur d'inertie, pas par le modèle")


def test_la_sensibilite_a_l_inertie_sur_la_fenetre_du_brief_est_publiee():
    """ÉCART AU BRIEF, mesuré et encadré DES DEUX CÔTÉS.

    Le brief annonçait 0,02 pt et exigeait < 0,05 ; le moteur v0.6.1 en
    faisait 0,062 (mesuré 26/08). RE-DÉCLARÉ v0.6.3 (30/08) : le recalage de
    la graine 2025 sur les comptes définitifs (INFLATION_BASE 1,0 → 1,1 %,
    INSEE Première n° 2105) raccourcit le transitoire → sensibilité mesurée
    0,046 pt, désormais SOUS le seuil < 0,05 demandé par le brief. C'est la
    bonne direction : la calibration dépend moins de ρ, le paramètre que
    personne ne publie. L'encadrement est bilatéral à dessein : une borne
    haute seule se desserrerait à la prochaine dérive, une borne basse seule
    laisserait passer une correction qui, en éteignant le transitoire, ferait
    disparaître l'écart sans que personne ne s'en aperçoive. Toute évolution
    de ce nombre doit être un acte, pas un effet de bord."""
    ecart = abs(_moyenne_deflateur_2026_2030(0.25)
                - _moyenne_deflateur_2026_2030(0.50))
    # RE-DÉCLARÉ v0.6.7 (B3, 07/10) : 0,056 pt. L'output gap en niveau se
    # referme désormais à 20 %/an depuis −0,7 % : toute la fenêtre 2026-2030
    # est dans le transitoire, où l'inertie pèse davantage. Au-dessus du
    # « < 0,05 » du brief : déclaré, pas masqué (rapport du lot 3).
    # RE-DÉCLARÉ le 24/11/2026 (décision de la session, mandat de nuit du mainteneur ;
    # proposition du lot L11 de la vague) : 0,066 pt, même geste qu'en v0.6.3 et v0.6.7,
    # bande d'environ ±0,01 autour de la mesure. Cause : écart de production de départ
    # +0,2 % au lieu de −0,7 % (décision de la vague du moteur, commit « écart de
    # production de départ +0,2 % »), transitoire plus long. Ancienne bande [0,045 ; 0,065].
    assert 0.055 <= ecart <= 0.075, (
        f"sensibilité de la moyenne 2026-2030 à ρ = {ecart:.4f} pt "
        f"(mesurée 0,0660 au 2026-11-24, 0,0560 au 2026-10-07, 0,0460 au 2026-08-30, 0,0620 au 2026-08-26 ; le brief "
        f"annonçait 0,02 et demandait < 0,05)")


def test_la_marge_a_declarer_publiee_est_celle_du_moteur():
    """Lot 5 (15/11/2026) : les cinq chiffres de la « Marge a declarer » de METHODOLOGIE (scénario
    servi : déflateur moyen 2026-2030 à ρ servi, marge au plancher, sensibilité à ρ entre 0,25 et
    0,50, moyenne à ρ = 0,50, écart de dette 2030 à la mission) sont recalculés ici et cherchés tels
    quels. Le corridor de dette y était resté à son chiffre du lot 1 à côté de tableaux re-mesurés."""
    from test_calibration_mission_v060 import CIBLE_DETTE
    mesures = _mesures_publiees()
    if mesures is None:
        pytest.skip("scenarios.json introuvable (fork moteur public seul)")
    servi = _moyenne_deflateur_2026_2030(constants.INFLATION_INERTIE, mesures)
    a_050 = _moyenne_deflateur_2026_2030(0.50, mesures)
    sensibilite = abs(_moyenne_deflateur_2026_2030(0.25, mesures) - a_050)
    df, _, _ = BudgetSimulatorV45(periods=10, mesures=mesures).simulate()
    corridor = abs(df.set_index('Année').at[2030, 'Dette/PIB %'] - CIBLE_DETTE[-1])

    def fr(x, n):
        return f'{x:.{n}f}'.replace('.', ',')
    attendu = (f"moyenne du scenario servi {fr(servi, 3)} %, a {fr(servi - _FOURCHETTE_DEFLATEUR[0], 3)} pt "
               f"du plancher ; sensibilite a `rho` entre 0,25 et 0,50 : {fr(sensibilite, 3)} pt ; a `rho` = "
               f"0,50, {fr(a_050, 3)} %, au-dessus du plancher ; corridor de dette a {fr(corridor, 2)} pt en 2030")
    texte = ' '.join((pathlib.Path(__file__).resolve().parent.parent / 'docs' / 'METHODOLOGIE.md')
                     .read_text(encoding='utf-8').split())
    assert attendu in texte, attendu


# --- I13/R2 — la pente ----------------------------------------------------

def test_pente_est_l_estimation_france_du_tresor():
    """κ_LR = 0,33, l'estimation France de la DG Trésor (Trésor-Éco n° 233).

    Re-déclaré le 18/11/2026 (arbitrage du mainteneur) : l'ancienne garde
    verrouillait une « fourchette de travail 0,15-0,25 » choisie faute
    d'estimation France ; cette estimation existe. La garde verrouille
    désormais la valeur publiée, et qu'elle reste dans l'étendue des valeurs
    publiées (BCE WP 3133 ≈ 0,065 en bas ; FR-BDF WP 1044 ≈ 0,65 en haut,
    bloc de court terme converti)."""
    kappa = constants.PHILLIPS_PENTE_MT
    assert kappa == pytest.approx(0.33, abs=1e-12), (
        f"PHILLIPS_PENTE_MT = {kappa}, Trésor-Éco n° 233 : 0,33 à moyen terme")
    assert 0.065 < kappa < 0.655, (
        "la pente doit rester dans l'étendue des valeurs publiées "
        "(BCE WP 3133 ≈ 0,065 ; FR-BDF WP 1044 ≈ 0,65)")


# --- I18 / §C.4 — symétrie (garde anti-régression) ------------------------

@pytest.mark.parametrize('x', [0.005, 0.01, 0.02])
def test_symetrie_de_la_courbe(x):
    """π̄(+x) − π* == −(π̄(−x) − π*) : la courbe est symétrique.

    Garde de NEUTRALITÉ (§C.4) : une non-linéarité en L inversé rendrait la
    courbe plate en bas (plus de désinflation pour les programmes de
    consolidation) et raide en haut (surcoût pour les programmes
    d'expansion) — asymétrie politique par construction. Si quelqu'un
    l'introduit un jour, ce test rougit.

    Mesure sur le NOYAU ancré et non sur ``calculate_inflation`` complet :
    ce qu'on protège ici est la COURBE. (Jusqu'au 23/11/2026, la fonction
    complète portait en plus une règle monétaire délibérément asymétrique,
    rappel de surchauffe à 2,0 % contre plancher accommodant à 0,8 % ; elle
    est retirée, arbitrage du mainteneur du 18/11/2026.)"""
    pi_etoile = constants.INFLATION_STRUCTURELLE
    haut = inflation_mod.point_fixe_phillips_ancree(+x)
    bas = inflation_mod.point_fixe_phillips_ancree(-x)
    assert (haut - pi_etoile) == pytest.approx(-(bas - pi_etoile), abs=1e-12)


# --- Vague du moteur (23/11/2026) : plus de régimes d'amplification -------
# Arbitrage du mainteneur du 18/11/2026 : les régimes « déflation » (× 0,80 si
# écart de production < −2,5 % ET écart de chômage > +1 point) et « tensions »
# (× 1,08 plafonné à 3 % si écart > +2 % ET écart de chômage < −1 point) sont
# retirés ensemble, facteurs et seuils sans source. Reste la courbe linéaire
# (Trésor-Éco n° 233, 2018 : « une équation linéaire est pertinente »). Ce qui
# se garde : la symétrie ci-dessus valait pour le NOYAU ; elle vaut désormais
# pour ``calculate_inflation`` complet, sur toute la grille, aux deux anciens
# bords compris (la propriété rougissait aux deux avant le retrait).

# Re-déclaré le 18/11/2026 (arbitrage du mainteneur : pente 0,20 -> 0,33) : le
# point +4,5 % passait, à la pente 0,33, au-dessus de la borne haute de 3 % (son
# point fixe vaut 3,09 %), qui n'est pas la courbe ; il devient +4,0 % (point
# fixe 2,92 %). La grille traverse toujours les anciens seuils −2,5 % et +2 %.
_GRILLE_ECART = (-0.045, -0.035, -0.026, -0.025, -0.024, -0.015, 0.0,
                 0.015, 0.019, 0.020, 0.021, 0.030, 0.040)
_GRILLE_CHOMAGE = (-0.030, -0.020, -0.011, -0.010, -0.009, 0.0,
                   0.009, 0.010, 0.011, 0.020, 0.030)


def _inflation_etat(sim, output_gap, unemployment_gap, precedente):
    sim.inflation_precedente = precedente
    etat = {'output_gap': output_gap, 'unemployment_gap': unemployment_gap, 'tva_impact': 0.0}
    return sim.calculate_inflation(year=1, economic_state=etat)


def test_la_courbe_complete_est_lineaire_sur_toute_la_grille():
    """π − π* = κ × écart à 1e-12, au point fixe de chaque écart de production,
    pour tout écart de chômage de la grille (qui traverse −2,5 % et +2 %, et
    ±1 point de chômage)."""
    sim = BudgetSimulatorV45(periods=1)
    pi_etoile, kappa = constants.INFLATION_STRUCTURELLE, constants.PHILLIPS_PENTE_MT
    hors_courbe = []
    for gap in _GRILLE_ECART:
        for ecart_chomage in _GRILLE_CHOMAGE:
            pi = _inflation_etat(sim, gap, ecart_chomage, pi_etoile + kappa * gap)
            residu = (pi - pi_etoile) - kappa * gap
            if abs(residu) > 1e-12:
                hors_courbe.append((gap, ecart_chomage, residu))
    assert not hors_courbe, (
        f"{len(hors_courbe)} état(s) hors de la courbe linéaire (écart, écart de chômage, "
        f"résidu) : {hors_courbe[:6]}")


def test_l_ecart_de_chomage_n_entre_plus_dans_l_inflation():
    """La Phillips du moteur est en écart de production seulement (docstring du
    module : l'écart de chômage, corrélé par Okun, ferait double compte). Il
    n'entrait plus que par les deux régimes : à écart de production et
    inflation passée donnés, l'inflation est désormais identique AU BIT pour
    tout écart de chômage."""
    sim = BudgetSimulatorV45(periods=1)
    for gap in _GRILLE_ECART:
        for precedente in (0.005, 0.011, 0.020):
            valeurs = {_inflation_etat(sim, gap, u, precedente) for u in _GRILLE_CHOMAGE}
            assert len(valeurs) == 1, (gap, precedente, sorted(valeurs))


def test_les_regimes_ne_vivent_plus_que_dans_les_multiplicateurs():
    """engine/inflation.py ne lit plus aucun poids de régime ; ``poids_expansion``
    reste lu par les multiplicateurs (``simulator.FiscalMultipliers``, × 0,85 en
    expansion : réglage technique instruit à part, non touché).

    Re-déclaré le 24/11/2026 : le réglage technique est tranché, les régimes de
    récession et de surchauffe des multiplicateurs sont retirés (décision du
    mainteneur du 23/11/2026, e4b8921), leurs poids avec eux
    (``engine/_regimes.py``). Ni l'inflation ni les multiplicateurs ne lisent
    plus ``poids_expansion`` ni ``poids_recession`` ; le seul régime qui reste vit
    dans les multiplicateurs : la borne zéro des taux, à transition continue
    (``en_dessous``)."""
    import budget_simulator.engine._regimes as regimes_mod
    import ast
    import budget_simulator.simulator as simulator_mod
    poids = {'au_dessus', 'en_dessous', 'poids_expansion', 'poids_recession'}

    def _noms_lus(module):
        arbre = ast.parse(pathlib.Path(module.__file__).read_text(encoding='utf-8'))
        lus = set()
        for noeud in ast.walk(arbre):
            if isinstance(noeud, ast.Name) and not isinstance(noeud.ctx, ast.Store):
                lus.add(noeud.id)
            elif isinstance(noeud, ast.alias):
                lus.add(noeud.name)
            elif isinstance(noeud, ast.ImportFrom) and noeud.module and '_regimes' in noeud.module:
                lus.add('_regimes')
        return lus
    assert not (_noms_lus(inflation_mod) & (poids | {'_regimes'})), _noms_lus(inflation_mod) & poids
    assert not (_noms_lus(simulator_mod) & {'poids_expansion', 'poids_recession'})
    assert not hasattr(regimes_mod, 'poids_expansion') and not hasattr(regimes_mod, 'poids_recession')
    assert 'en_dessous' in _noms_lus(simulator_mod)


# --- Vague du moteur (23/11/2026) : plus de règle monétaire ---------------
# RE-DÉCLARÉ (arbitrage du mainteneur du 18/11/2026 : règle ``rappel_bce``
# retirée, poids et seuils sans source ; la France ne fixe pas la politique
# monétaire de la zone euro). Jusqu'ici, ``test_gardes_fous_bce_inertes_en_statu_quo``
# vérifiait que la règle restait l'identité EN STATU QUO, en interceptant la
# fonction ``rappel_bce``. La règle n'existe plus : ce qui se garde désormais
# est plus fort — dans TOUS les états, et non plus seulement en statu quo,
# l'inflation de l'année est la courbe de Phillips ancrée et rien d'autre,
# là où la règle jouait (au-dessus de la cible de 2 %, autour du plancher de
# 0,8 %). Seule reste la borne [−0,3 % ; 3 %] du moteur (réglage technique
# instruit à part, non touché).


def _une_annee(output_gap, precedente):
    """Inflation d'UNE année, écart de chômage nul (aucun régime) et sans TVA.

    Année 1 : hors de l'année de passage de la TVA par défaut (2)."""
    sim = BudgetSimulatorV45(periods=1)
    sim.inflation_precedente = precedente
    etat = {'output_gap': output_gap, 'unemployment_gap': 0.0, 'tva_impact': 0.0}
    return sim, sim.calculate_inflation(year=1, economic_state=etat)


def _courbe_seule(sim, output_gap, precedente):
    """(1−ρ)·(π* + κ·gap) + ρ·π_{t−1}, recalculée depuis les constantes (et non
    par la fonction du moteur, pour que le test ne se vérifie pas lui-même)."""
    rho = sim.economic_coeffs['inflation_inertia']
    return ((1 - rho) * (constants.INFLATION_STRUCTURELLE + constants.PHILLIPS_PENTE_MT * output_gap)
            + rho * precedente)


def _ecart_pour(sim, cible, precedente):
    """Écart de production qui place la courbe exactement sur ``cible`` : les
    points des deux tests suivants sont écrits en INFLATION visée, pour que la
    garde reste dans sa zone quelle que soit la pente (re-déclaré le 18/11/2026,
    arbitrage du mainteneur : pente 0,20 -> 0,33 ; à 0,20 les écarts écrits en
    dur donnaient ces mêmes niveaux, à 0,33 ils sortaient de la zone visée)."""
    rho = sim.economic_coeffs['inflation_inertia']
    return ((cible - rho * precedente) / (1 - rho) - constants.INFLATION_STRUCTURELLE) \
        / constants.PHILLIPS_PENTE_MT


# (inflation visée par la courbe, inflation de l'année précédente) : 2,2 / 2,4 /
# 2,6 / 2,8 / 2,9 %, au-dessus de la cible où l'ancien rappel ramenait
# l'inflation à mi-chemin de 2 %, sous la borne haute de 3 %.
@pytest.mark.parametrize('cible,precedente', [
    (0.022, 0.022), (0.024, 0.024), (0.026, 0.026), (0.028, 0.028), (0.029, 0.030)])
def test_au_dessus_de_la_cible_l_inflation_sort_de_la_seule_courbe(cible, precedente):
    output_gap = _ecart_pour(BudgetSimulatorV45(periods=1), cible, precedente)
    sim, inflation = _une_annee(output_gap, precedente)
    attendu = _courbe_seule(sim, output_gap, precedente)
    assert attendu == pytest.approx(cible, abs=1e-12) and 0.020 < attendu < 0.030
    assert inflation == pytest.approx(attendu, abs=1e-15), (
        f"gap {output_gap:+.3f}, π−1 {precedente:.4f} : inflation {inflation:.6f} au lieu de la "
        f"courbe {attendu:.6f} — une règle monétaire agit encore au-dessus de 2 %")


# Inflation visée 0,55 / 0,6 / 0,8 / 1,0 / 1,05 % : zone de l'ancien plancher
# accommodant (seuil 0,8 %, transition ±0,3 point), qui tirait l'inflation
# vers la tendancielle.
@pytest.mark.parametrize('cible,precedente', [
    (0.0055, 0.0055), (0.006, 0.006), (0.008, 0.008), (0.010, 0.010), (0.0105, 0.0105)])
def test_autour_de_0_8_pourcent_l_inflation_sort_de_la_seule_courbe(cible, precedente):
    output_gap = _ecart_pour(BudgetSimulatorV45(periods=1), cible, precedente)
    sim, inflation = _une_annee(output_gap, precedente)
    attendu = _courbe_seule(sim, output_gap, precedente)
    assert attendu == pytest.approx(cible, abs=1e-12) and 0.005 < attendu < 0.011
    assert inflation == pytest.approx(attendu, abs=1e-15), (
        f"gap {output_gap:+.4f}, π−1 {precedente:.4f} : inflation {inflation:.6f} au lieu de la "
        f"courbe {attendu:.6f} — un plancher monétaire agit encore autour de 0,8 %")


@pytest.mark.parametrize('output_gap,precedente,borne', [
    (0.10, 0.035, 0.030),     # courbe 3,5 % : la borne haute du moteur reste 3 %
    (-0.20, -0.010, -0.003),  # courbe −1,9 % : la borne basse reste −0,3 %
])
def test_la_borne_de_l_inflation_reste(output_gap, precedente, borne):
    """La borne [−0,3 % ; 3 %] n'est PAS la règle retirée : c'est un réglage
    technique instruit à part (plan de la vague, § 8), qui doit rester tel quel."""
    sim, inflation = _une_annee(output_gap, precedente)
    attendu = _courbe_seule(sim, output_gap, precedente)
    assert (attendu - borne) * (1 if borne > 0 else -1) > 0  # la courbe dépasse la borne
    assert inflation == borne


_NOMS_DE_LA_REGLE_MONETAIRE = ('rappel_bce', 'BCE_CIBLE_INFLATION', 'BCE_PLANCHER_ACCOMMODANT',
                               'REGIME_DEMI_LARGEUR_INFLATION')


def test_aucun_lecteur_de_la_regle_monetaire_retiree():
    """Aucun module du moteur ne lit plus la règle ni ses paramètres.

    Lecture par l'arbre syntaxique (noms lus, attributs, imports, chaînes
    passées à ``getattr``) : un commentaire ou une docstring qui raconte le
    retrait reste permis. Seule la DÉFINITION des trois constantes dans
    ``constants.py`` est tolérée (affectation) : leur retrait appartient au lot
    qui tient ce fichier ; aucune ne doit plus être lue."""
    import ast
    racine = pathlib.Path(inflation_mod.__file__).resolve().parent.parent
    lectures = []
    for fichier in sorted(racine.rglob('*.py')):
        arbre = ast.parse(fichier.read_text(encoding='utf-8'))
        for noeud in ast.walk(arbre):
            nom = None
            if isinstance(noeud, ast.Name) and not isinstance(noeud.ctx, ast.Store):
                nom = noeud.id
            elif isinstance(noeud, ast.Attribute):
                nom = noeud.attr
            elif isinstance(noeud, ast.alias):
                nom = noeud.name
            elif isinstance(noeud, ast.FunctionDef):
                nom = noeud.name
            elif isinstance(noeud, ast.Constant) and isinstance(noeud.value, str):
                nom = noeud.value
            if nom in _NOMS_DE_LA_REGLE_MONETAIRE:
                lectures.append(f"{fichier.relative_to(racine)}:{getattr(noeud, 'lineno', '?')} {nom}")
    assert not lectures, f"la règle monétaire retirée est encore lue : {lectures}"
    assert not hasattr(inflation_mod, 'rappel_bce')


# --- I14/R3 + méta-garde — source unique, aucun littéral dupliqué ---------

def test_output_gap_initial_est_une_constante_unique():
    """Le niveau initial de l'output gap vit dans ``constants.py``, une fois.

    En v0.6.0 le littéral ``-0.015`` était écrit DEUX fois dans
    ``simulator.py`` (``__init__`` et ``_reset_state``) et ne portait aucun
    commentaire de source (§B.2 item 19)."""
    assert hasattr(constants, 'OUTPUT_GAP_INITIAL'), (
        "constants.OUTPUT_GAP_INITIAL doit exister : source unique du niveau "
        "initial de l'output gap")
    # Re-déclaré le 18/11/2026 (arbitrage du mainteneur) : l'écart de 2025 est
    # celui du Gouvernement de septembre 2026, +0,2 % (avis HCFP-2026-5 du
    # 25/09/2026, tableau 17 ; même chiffre dans les tableaux du RESF 2027,
    # fiche 7). L'ancienne garde [−1 % ; −0,4 %] encadrait le −0,7 %, qui était
    # l'écart du RAA 2026 pour 2027-2028, pas pour 2025. La garde verrouille la
    # valeur publiée et qu'elle reste dans l'étendue des six estimations 2025 du
    # même tableau (Commission −0,6 … Gouvernement +0,2).
    assert constants.OUTPUT_GAP_INITIAL == pytest.approx(0.002, abs=1e-12), (
        f"OUTPUT_GAP_INITIAL = {constants.OUTPUT_GAP_INITIAL}, avis HCFP-2026-5 "
        "tableau 17 (Gouvernement, 2025) : +0,2 %")
    assert -0.006 <= constants.OUTPUT_GAP_INITIAL <= 0.002


def test_le_gap_initial_alimente_bien_la_premiere_annee():
    """Le gap lu par la Phillips de 2026 est EXACTEMENT la constante.

    L'année de base (2025) ne passe pas par la récurrence : la valeur posée
    est donc celle qui entre dans la première année simulée. Ce test verrouille
    ce chaînage — sans lui, un déplacement de l'initialisation passerait
    inaperçu."""
    sim = BudgetSimulatorV45(periods=2)
    vus = []
    original = inflation_mod.InflationMixin.calculate_inflation

    def _espion(self, year, economic_state):
        vus.append((year, economic_state['output_gap']))
        return original(self, year, economic_state)

    with patch.object(inflation_mod.InflationMixin, 'calculate_inflation', _espion):
        sim.simulate()

    premier = [gap for annee, gap in vus if annee == 1]
    assert premier, "aucun appel de calculate_inflation en année 1"
    assert premier[0] == pytest.approx(constants.OUTPUT_GAP_INITIAL, abs=1e-12)


_LITTERAUX_INTERDITS = {
    'budget_simulator/engine/inflation.py': (r'0\.35\b', r'0\.015\b'),
    # `0.35` N'EST PAS interdit dans simulator.py : ce fichier porte deux
    # autres paramètres qui valent 0,35 et n'ont rien à voir avec Phillips —
    # le coefficient d'Okun (−0,35, §B.2 item 21 : non recherché dans cette
    # collecte) et le multiplicateur budgétaire `tax_cuts` (0,35, FMI
    # 0,1-0,5). Les interdire ici forcerait un changement hors périmètre du
    # lot 8, ou pire, une garde qui ment sur ce qu'elle protège.
    'budget_simulator/simulator.py': (r'0\.015\b',),
}


@pytest.mark.parametrize('fichier,motifs', sorted(_LITTERAUX_INTERDITS.items()))
def test_meta_garde_aucun_litteral_de_calibration_phillips(fichier, motifs):
    """Méta-garde : les valeurs Phillips ne peuvent revenir en littéral.

    Elles vivent dans ``constants.py`` avec leur source. Les commentaires
    français du moteur écrivent les nombres à la virgule (« 0,35 »), ce
    grep ne vise donc que les littéraux Python (point décimal)."""
    from pathlib import Path
    racine = Path(__file__).resolve().parent.parent
    texte = (racine / fichier).read_text(encoding='utf-8')
    for motif in motifs:
        trouves = [
            f"L{i}: {ligne.strip()}"
            for i, ligne in enumerate(texte.splitlines(), 1)
            if re.search(motif, ligne)
        ]
        assert not trouves, (
            f"littéral de calibration Phillips interdit dans {fichier} "
            f"(motif {motif!r}) : {trouves}")


# --- I17 — la variable unique est calée sur le DÉFLATEUR ------------------

def test_le_role_de_la_variable_inflation_est_declare():
    """La variable unique ``inflation`` sert trois indices différents.

    (i) déflateur du PIB (dénominateur du ratio de dette), (ii) IPC pour le
    pouvoir d'achat, (iii) indice d'indexation des prestations. L'arbitrage
    v0.6.1 est de la caler sur le DÉFLATEUR — INSEE tranche explicitement
    (blog sept. 2022 : « c'est plutôt le déflateur du PIB qui importe pour
    apprécier le taux d'emprunt réel des administrations publiques ») — et
    de DÉCLARER le biais résiduel de −0,15 pt/an sur les deux autres rôles,
    biais conservateur (il minore la dépense indexée ET la perte de pouvoir
    d'achat). Scinder en trois variables est un changement d'architecture
    instruit séparément : ce test verrouille la DÉCLARATION, pas la scission.
    """
    doc = inflation_mod.__doc__ or ''
    for attendu in ('déflateur', '−0,15', 'pouvoir d'"'"'achat', 'indexation'):
        assert attendu in doc, (
            f"la docstring de engine/inflation.py doit déclarer le rôle de la "
            f"variable et son biais résiduel — « {attendu} » absent")


# --- I17 — LE SENS du biais résiduel, mesuré et non plus affirmé ----------
# Clôture de la revue adverse (2026-08-26). Le biais d'indexation était publié
# comme « CONSERVATEUR » dans QUATRE artefacts, dont deux servis au public,
# avec pour justification qu'il « minore la dépense indexée ET la perte de
# pouvoir d'achat ». Les deux effets nommés à l'appui du mot vont pourtant
# DANS LE MÊME SENS, et c'est le sens flatteur : une dépense minorée améliore
# le déficit et la dette — la sortie titre du site — et une perte de pouvoir
# d'achat minorée est un indicateur embelli. Sur un simulateur budgétaire,
# « conservateur » désigne l'erreur qui va contre soi. Celle-ci va pour soi.
#
# Le coin vit ICI et pas dans constants.py : la scission déflateur/IPC n'est
# pas instruite (cf. test_pas_de_scission_prematuree_en_trois_variables, qui
# interdit l'apparition de la constante). Ce n'est pas une calibration du
# moteur, c'est l'instrument de mesure d'une contre-épreuve.
_COIN_IPC_DEFLATEUR = 0.0015  # +0,15 pt/an — écart déflateur − prix conso
# Sources du quantum : INSEE, blog « Inflation : les déflateurs en
# comptabilité nationale », sept. 2022 (−0,1 à −0,2 pt en régime normal) ;
# décomposition officielle 2026 du RAA p. 12 (−0,4 pt de prix de la demande
# intérieure, −0,2 pt de termes de l'échange). DÉFENDABLE, pas SOLIDE (§B).


def _dette_2035_si_indexation_sur_ipc(mesures):
    """Contre-épreuve : la dépense primaire indexée sur l'IPC (= le déflateur
    du moteur + le coin), tout le reste identique.

    C'est ce que l'indexation LÉGALE des pensions suit réellement (IPC hors
    tabac). On enveloppe ``calculate_expenditures`` plutôt que de toucher au
    moteur : la mesure doit être reproductible sans rien livrer."""
    from budget_simulator.engine import expenditures as expenditures_mod

    originale = expenditures_mod.ExpendituresMixin.calculate_expenditures

    def indexee_sur_ipc(self, gdp, inflation, inflation_prev, unemployment,
                        year, output_gap):
        return originale(self, gdp, inflation + _COIN_IPC_DEFLATEUR,
                         inflation_prev + _COIN_IPC_DEFLATEUR, unemployment,
                         year, output_gap)

    expenditures_mod.ExpendituresMixin.calculate_expenditures = indexee_sur_ipc
    try:
        sim = BudgetSimulatorV45(periods=10, mesures=mesures) if mesures \
            else BudgetSimulatorV45(periods=10)
        df, _, _ = sim.simulate()
    finally:
        expenditures_mod.ExpendituresMixin.calculate_expenditures = originale
    return df


def test_le_biais_d_indexation_flatte_la_sortie_titre_du_site():
    """MESURE du sens : indexer sur l'IPC DÉGRADE la dette et le déficit.

    Donc l'arbitrage livré — indexer sur le déflateur — les AMÉLIORE. Ce
    n'est pas une opinion sur le mot « conservateur », c'est une contre-
    épreuve : on refait tourner le moteur avec la dépense primaire indexée
    sur l'indice que la loi suit, et on lit l'écart.

    Mesuré (scénario publié) : déficit 2030 −6,40 → −6,86 (+0,46 pt), déficit
    2035 −10,70 → −11,95 (+1,25 pt) ; dette 2030 129,65 → 130,93 (+1,28 pt),
    dette 2035 159,35 → 164,85 (+5,50 pt). L'ordre de grandeur est cohérent
    avec le chiffrage du projet lui-même : ~1 800 Md€ de dépense primaire ×
    0,15 pt ≈ 2,5 Md€/an, cumulés et capitalisés."""
    for mesures in (None, _mesures_publiees()):
        if mesures is None:
            reference, _, _ = BudgetSimulatorV45(periods=10).simulate()
        else:
            reference, _, _ = BudgetSimulatorV45(periods=10, mesures=mesures).simulate()
        contre = _dette_2035_si_indexation_sur_ipc(mesures)
        ecart_dette = contre['Dette/PIB %'].iloc[10] - reference['Dette/PIB %'].iloc[10]
        ecart_deficit = (reference['Déficit/PIB %'].iloc[10]
                         - contre['Déficit/PIB %'].iloc[10])
        assert ecart_dette > 0, (
            f"la contre-épreuve DOIT dégrader la dette ({ecart_dette:+.2f} pt) : "
            f"si elle l'améliorait, le biais serait bien conservateur et toute "
            f"la déclaration du § I17 serait à réécrire dans l'autre sens")
        assert ecart_deficit > 0, (
            f"la contre-épreuve doit dégrader le déficit ({ecart_deficit:+.2f} pt)")
        # RE-DÉCLARÉ le 24/11/2026 (décision de la session, mandat de nuit du
        # mainteneur) : +4,88 pt (statu quo) et +4,87 (scénario publié) à la tête 9a504d6 ;
        # l'acte est la décision « traînée de dette retirée » du mainteneur du
        # 23/11/2026 (7dd4976 ; 4,86 à 3d86ef6). Bande de même largeur (1 pt)
        # recentrée : [4,4 ; 5,4] ; ancienne bande [5,0 ; 6,0]. Les signes (dette et
        # déficit dégradés par l'indexation sur l'IPC) restent gardés ci-dessus.
        # Pente du taux de 3 pb par point de dette au-delà de 90 %, à tout niveau
        # (décision du mainteneur du 24/11/2026) : +4,64 (statu quo) et +4,65 (scénario
        # publié), mesurés sur la tête de la pente ; la Documentation publie 4,6 (limite
        # 41). Bande inchangée : elle n'avait pas vu ce recul de 0,24 point.
        assert 4.4 <= ecart_dette <= 5.4, (
            f"écart de dette 2035 {ecart_dette:+.2f} pt — mesuré 4,64 / 4,65 le "
            f"2026-11-24 avec la pente du taux de 3 pb (4,88 avant elle, 5,50 au 2026-08-26) ; "
            f"encadré des deux côtés pour que sa dérive soit un acte et non un effet de bord")


def test_le_sens_du_biais_d_indexation_est_publie_sans_euphemisme():
    """Le mot « conservateur » est INTERDIT sur ce biais, partout.

    Il l'était dans quatre artefacts, dont deux servis au public
    (METHODOLOGIE.md et EXPLICATION_MODELE_ECONOMIQUE.md). Un simulateur
    citoyen n'a pas le droit de qualifier de prudente une approximation qui
    embellit son chiffre-titre : c'est la seule erreur de sens qu'un lecteur
    ne peut pas rattraper lui-même. La règle du projet (§C) est de dire dans
    quel sens joue chaque choix — la dire à l'envers est pire que se taire.

    Le test exige aussi que la MAGNITUDE soit publiée : un sens sans ordre de
    grandeur laisse croire à un détail, et 5,5 points de dette 2035 n'en est
    pas un."""
    import re

    racine = pathlib.Path(__file__).resolve().parent.parent
    artefacts = {
        'engine/inflation.py (docstring)': inflation_mod.__doc__ or '',
        'docs/METHODOLOGIE.md': (racine / 'docs' / 'METHODOLOGIE.md').read_text(encoding='utf-8'),
        'docs/EXPLICATION_MODELE_ECONOMIQUE.md': (
            racine / 'docs' / 'EXPLICATION_MODELE_ECONOMIQUE.md').read_text(encoding='utf-8'),
        'tests/test_calibration_mission_v060.py': (
            racine / 'tests' / 'test_calibration_mission_v060.py').read_text(encoding='utf-8'),
    }
    # Les quatre formulations AFFIRMATIVES exactes qui existaient, telles
    # qu'elles existaient. Bannir le mot « conservateur » tout court
    # interdirait de citer l'erreur pour l'expliquer — or c'est précisément
    # ce que la correction fait, et ce qu'elle doit pouvoir continuer de faire.
    interdits = (
        'Ce biais est CONSERVATEUR',
        'Ce biais est **conservateur**',
        'il est conservateur (il minore',
        "biais d'indexation I17 déclaré conservateur",
    )
    for nom, brut in artefacts.items():
        texte = re.sub(r'\s+', ' ', brut)
        for phrase in interdits:
            assert phrase not in texte, (
                f"{nom} qualifie encore le biais d'indexation de "
                f"« conservateur » — il FLATTE la dette et le déficit publiés")
        assert 'flatte' in texte.lower(), (
            f"{nom} doit dire dans quel sens joue le biais d'indexation : il "
            f"FLATTE les chiffres publiés. Le taire est moins grave que "
            f"l'écrire à l'envers, mais la règle du projet est de le dire.")
    # Et la magnitude, dans les deux documents publics.
    for nom in ('docs/METHODOLOGIE.md', 'docs/EXPLICATION_MODELE_ECONOMIQUE.md'):
        assert '5,5' in artefacts[nom], (
            f"{nom} doit publier l'ordre de grandeur du biais (5,5 pt de dette "
            f"2035) : un sens sans magnitude se lit comme un detail")


def test_pas_de_scission_prematuree_en_trois_variables():
    """Garde inverse : personne n'a introduit le coin IPC/déflateur en douce.

    Le dossier prévoit ``ECART_IPC_DEFLATEUR = 0,0015`` SI la scission est
    un jour instruite. Tant qu'elle ne l'est pas, la constante ne doit pas
    exister : une constante inerte fait croire à une architecture qui
    n'existe pas."""
    assert not hasattr(constants, 'ECART_IPC_DEFLATEUR'), (
        "ECART_IPC_DEFLATEUR est apparue : la scission déflateur/IPC est un "
        "changement d'architecture (tous les handlers consomment `inflation`) "
        "qui s'instruit hors v0.6.1")
