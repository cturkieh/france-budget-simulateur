"""Prélèvements sociaux sur les prestations en espèces : CSG, CRDS et Casa (arbitrage du mainteneur du 18/11/2026).

Une prestation en espèces versée en plus (en moins) par un levier — pension de retraite, allocation, prestation
de solidarité — porte la CSG, la CRDS et la Casa de sa nature ; ces prélèvements reviennent aux administrations
l'année même. Jusqu'ici, le moteur comptait la prestation brute partout (recettes, demande, revenu disponible),
alors qu'il compte une rémunération publique à sa part nette. Même mécanique que la règle unique de la paie
publique (``engine/paie_publique.py``) :

1. **Retour direct** (``retour_direct``) : le retour R de la prestation s'ajoute aux recettes des mesures de
   l'année (orchestrateur), donc à l'effort que lit la prime de taux ;
2. **Demande des ménages sur le net** : le flux qui porte la prestation (traitement des transferts,
   ``engine/growth.py``, ``flux_par_levier``) n'en garde que la part nette, prestation − R ;
3. **Revenu disponible sur le net** : le canal ménages ``prestations`` est compté à prestation − R dans l'indice
   de pouvoir d'achat (``engine/rdb.py``, ``canaux_des_mesures``).

Taux par nature de prestation (``taux_par_nature`` ; valeurs, sources et limites : ``constants.py``, bloc
« PRÉLÈVEMENTS SOCIAUX SUR LES PRESTATIONS ») : pensions au taux effectif moyen observé, chômage 0 faute de
source, solidarité à la CRDS de ses aides au logement et prestations familiales, exonérées 0 (RSA, AAH,
prestations en nature). Retour d'un levier (``retour_du_levier``) : τ de sa nature (``NATURE_DES_PRESTATIONS``) ×
sa prestation ; un levier dont les prestations mêlent plusieurs natures (``LEVIERS_A_COMPOSITION``) déclare dans
son impact le MONTANT du retour de l'année (clé ``CLE_MONTANT``, en Md€ signés, calculé par
``montant_compose`` : Σ τ_n × montant_n). Un montant, jamais un taux composé : linéaire dans les montants de
chaque nature, il reste continu quand ces montants se croisent (solidarité +10, pensions −10 : prestation nulle,
retour non nul) et se combine exactement, clé par clé, entre les mondes du mode cadre (``engine/cadre.py``,
``combiner_impacts`` : a + (b − c)) ; il est réduit par les plafonds de 5 % et de 10 % du PIB comme la dépense
qui le porte (correctif du 23/11/2026, après réfutation : le taux composé, mis à 0 quand les montants
s'annulaient, sautait de 0,09 point de dette 2035 pour 1 M€ près de zéro).

Un émetteur non déclaré — un levier qui émet une prestation sans nature déclarée, ou un levier à composition
sans son montant — est un levier EN ÉCHEC en production de simulation (``verifier_declaration``, appelé par
l'orchestrateur à la sortie du handler : ERROR, ``HANDLER_FAILED_KEY``, rapport invalide ; ``ExceptionGroup`` en
``BUDGETLAB_STRICT``) ; ``tests/test_retour_prelevements_prestations.py`` dérive en plus les émetteurs du registre.
Les fonctions de calcul (``retour_du_levier`` et les suivantes), elles, comptent 0 pour un impact non déclaré :
elles servent aussi aux bancs de tests qui injectent une prestation après le handler.

Ce que la règle ne fait pas (limites déclarées dans la METHODOLOGIE) : un seul taux par nature, le taux moyen
d'aujourd'hui valant pour un euro marginal (ni seuils de revenu fiscal ni foyers) ; taux figés sur tout
l'horizon ; le Gini n'est pas touché (ses coefficients par Md€ restent sur les montants bruts) ; l'impôt sur le
revenu des pensions et des allocations n'est pas compté ; le retour n'entre pas dans la recette publiée du levier
(il est compté avec les mesures de l'année, comme le retour de la paie publique, et publié à part dans la clé
``retour_direct`` du groupe, ``engine/orchestrator.py``).

Toutes les fonctions lisent les constantes au moment de l'appel (``constants`` comme module) : une seule source
pour chaque taux, que les handlers et le moteur partagent.
"""
from typing import Dict, Iterable, Mapping, Tuple

from .. import constants as _C

PENSION = 'pension'
CHOMAGE = 'chomage'
SOLIDARITE = 'solidarite'
EXONEREE = 'exoneree'

# Nature des prestations en espèces de chaque levier qui en émet une seule (canal ménages ``prestations``).
NATURE_DES_PRESTATIONS: Mapping[str, str] = {
    'retraites': PENSION,               # pensions de retraite (âge, durée, indexation)
    'chomage_alloc': CHOMAGE,           # allocations de chômage
    'prestations_indexation': SOLIDARITE,   # revalorisation de la ligne « minima sociaux » (90 Md€ en 2025)
    'smic': SOLIDARITE,                 # baisse de prime d'activité, d'aides au logement et de prestations
                                        # familiales d'une hausse du SMIC (tableau 8 du Trésor, 2017)
    'asu': EXONEREE,                    # RSA, prime d'activité, APL : répartition de l'effort non publiée, 0 (limite)
    'sante': EXONEREE,                  # franchises et participations : prestation EN NATURE (SEC 2010 D.632)
}

# Leviers dont les prestations mêlent plusieurs natures : ils déclarent le montant du retour de l'année dans leur
# impact (``CLE_MONTANT``) — prestations aux ménages (solidarité et pensions, en montant), rabot uniforme
# (pensions, chômage, minima sociaux, AAH).
LEVIERS_A_COMPOSITION = frozenset({'prestations_menages', 'rabot_uniforme'})
# Clé d'impact : prélèvements sociaux de l'année sur les prestations du levier, en Md€ signés (+ = recette en
# plus). Publiée avec les impacts du levier (``measure_impacts`` de l'API).
CLE_MONTANT = 'prelevements_sur_prestations'

# Nature des catégories de dépense en espèces coupées par le rabot uniforme (handlers/montaigne.py,
# ``_CATEGORIES_ESPECES``) ; l'AAH, part en espèces de « dépendance », est exonérée.
NATURE_DES_CATEGORIES: Mapping[str, str] = {
    'retraites': PENSION,
    'chomage': CHOMAGE,
    'minima_sociaux': SOLIDARITE,
}


def taux_par_nature() -> Dict[str, float]:
    """Taux des prélèvements sociaux par nature de prestation (``constants.py``, lus à l'appel)."""
    return {PENSION: _C.TAUX_PRELEVEMENTS_PENSIONS, CHOMAGE: _C.TAUX_PRELEVEMENTS_CHOMAGE,
            SOLIDARITE: _C.TAUX_PRELEVEMENTS_SOLIDARITE, EXONEREE: _C.TAUX_PRELEVEMENTS_EXONEREES}


def montant_compose(montants: Iterable[Tuple[str, float]]) -> float:
    """Retour d'un ensemble de prestations de natures différentes, ``(nature, montant)`` en Md€ signés (+ pour une
    hausse) : Σ τ_n × montant_n, en Md€ signés. Linéaire : continu en chaque montant, nul seulement si chaque
    nature l'est (ou est exonérée)."""
    taux = taux_par_nature()
    total = 0.0
    for nature, montant in montants:
        total += taux[nature] * montant
    return total


def prestations_en_especes(impact) -> float:
    """Montant de l'année (Md€, signé : + pour une hausse) émis par un levier au canal ménages ``prestations``."""
    canaux = impact.get('menages') if isinstance(impact, dict) else None
    if not isinstance(canaux, dict):
        return 0.0
    return float(canaux.get('prestations', 0) or 0)


def taux_de_la_nature(levier: str) -> float:
    """Taux des prélèvements sur les prestations d'un levier à nature déclarée ; 0 pour un levier non déclaré."""
    nature = NATURE_DES_PRESTATIONS.get(levier)
    return taux_par_nature()[nature] if nature is not None else 0.0


def retour_du_levier(levier: str, impact) -> float:
    """Prélèvements de l'année sur les prestations du levier (Md€, signé) : le montant qu'il déclare (levier à
    composition), sinon τ de sa nature × sa prestation ; 0,0 sans l'un ni l'autre."""
    if isinstance(impact, dict) and CLE_MONTANT in impact:
        return float(impact[CLE_MONTANT])
    prestation = prestations_en_especes(impact)
    if not prestation:
        return 0.0
    return taux_de_la_nature(levier) * prestation


def retour_direct(impacts: Mapping[str, object]) -> float:
    """Retour direct de l'année aux recettes (Md€, signé) : Σ des retours des leviers. Nul, au bit, pour un
    budget sans prestation en espèces."""
    total = 0.0
    for levier, impact in impacts.items():
        retour = retour_du_levier(levier, impact)
        if retour:
            total += retour
    return total


def canaux_nets(levier: str, impact) -> Mapping[str, float]:
    """Canaux ménages du levier, prestations comptées nettes de leurs prélèvements : prestation − retour (le dict
    du levier tel quel sans retour). Identité : prestation brute = retour + prestation nette."""
    canaux = impact['menages']
    retour = retour_du_levier(levier, impact)
    if not retour:
        return canaux
    return dict(canaux, prestations=prestations_en_especes(impact) - retour)


def verifier_declaration(levier: str, impact) -> None:
    """Échec bruyant d'un émetteur non déclaré (appelé par l'orchestrateur sur la sortie de chaque handler) :
    une prestation en espèces non nulle exige une nature déclarée (``NATURE_DES_PRESTATIONS``) ou, pour un levier
    à composition, le montant de son retour (``CLE_MONTANT``). ``RuntimeError`` sinon."""
    if not prestations_en_especes(impact):
        return
    if levier in LEVIERS_A_COMPOSITION:
        if CLE_MONTANT not in impact:
            raise RuntimeError(
                f"levier à composition {levier} sans le montant de ses prélèvements sur prestations "
                f"(clé {CLE_MONTANT!r}, engine/prelevements_prestations.py)")
    elif levier not in NATURE_DES_PRESTATIONS:
        raise RuntimeError(
            f"levier {levier} : prestation en espèces sans nature déclarée pour ses prélèvements sociaux "
            f"(NATURE_DES_PRESTATIONS, engine/prelevements_prestations.py)")
