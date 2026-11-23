"""Prélèvements sociaux sur les prestations en espèces : CSG, CRDS et Casa (arbitrage du mainteneur du 18/11/2026).

Une prestation en espèces versée en plus (en moins) par un levier — pension de retraite, allocation, prestation
de solidarité — porte la CSG, la CRDS et la Casa de sa nature ; ces prélèvements reviennent aux administrations
l'année même. Jusqu'ici, le moteur comptait la prestation brute partout (recettes, demande, revenu disponible),
alors qu'il compte une rémunération publique à sa part nette. Même mécanique que la règle unique de la paie
publique (``engine/paie_publique.py``) :

1. **Retour direct** (``retour_direct``) : τ × la prestation s'ajoute aux recettes des mesures de l'année
   (orchestrateur), donc à l'effort que lit la prime de taux ;
2. **Demande des ménages sur le net** : le flux qui porte la prestation (traitement des transferts,
   ``engine/growth.py``, ``flux_par_levier``) n'en garde que (1 − τ) ;
3. **Revenu disponible sur le net** : le canal ménages ``prestations`` est compté à (1 − τ) dans l'indice de
   pouvoir d'achat (``engine/rdb.py``, ``canaux_des_mesures``).

Taux par nature de prestation (``taux_par_nature`` ; valeurs, sources et limites : ``constants.py``, bloc
« PRÉLÈVEMENTS SOCIAUX SUR LES PRESTATIONS ») : pensions au taux effectif moyen observé, chômage 0 faute de
source, solidarité à la CRDS de ses aides au logement et prestations familiales, exonérées 0 (RSA, AAH,
prestations en nature). Taux d'un levier (``taux_du_levier``) : celui de sa nature (``NATURE_DES_PRESTATIONS``) ;
un levier dont les prestations mêlent plusieurs natures (``LEVIERS_A_COMPOSITION``) déclare dans son impact le
taux composé de l'année (clé ``CLE_TAUX``, calculé par ``taux_compose``), de sorte que τ × prestation = Σ τ_n ×
montant_n. Un émetteur non déclaré compterait 0 : ``tests/test_retour_prelevements_prestations.py`` dérive les
émetteurs du canal du registre des paramètres et rougit s'il en manque un.

Ce que la règle ne fait pas (limites déclarées dans la METHODOLOGIE) : un seul taux par nature, le taux moyen
d'aujourd'hui valant pour un euro marginal (ni seuils de revenu fiscal ni foyers) ; taux figés sur tout
l'horizon ; le Gini n'est pas touché (ses coefficients par Md€ restent sur les montants bruts) ; l'impôt sur le
revenu des pensions et des allocations n'est pas compté ; le retour n'entre pas dans la recette publiée du levier
(il est compté avec les mesures de l'année, comme le retour de la paie publique) ; un levier à composition dont
les montants s'annulent (Σ montant_n = 0) ne rend rien.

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

# Leviers dont les prestations mêlent plusieurs natures : ils déclarent le taux composé de l'année dans leur
# impact (``CLE_TAUX``) — prestations aux ménages (solidarité et pensions, en montant), rabot uniforme (pensions,
# chômage, minima sociaux, AAH).
LEVIERS_A_COMPOSITION = frozenset({'prestations_menages', 'rabot_uniforme'})
CLE_TAUX = 'taux_prelevements_prestations'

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


def taux_compose(montants: Iterable[Tuple[str, float]]) -> float:
    """Taux d'un ensemble de prestations de natures différentes, ``(nature, montant)`` en Md€ signés :
    Σ τ_n × montant_n / Σ montant_n, de sorte que ce taux × Σ montant_n = Σ τ_n × montant_n ; 0 si les
    montants s'annulent."""
    taux = taux_par_nature()
    total, pondere = 0.0, 0.0
    for nature, montant in montants:
        total += montant
        pondere += taux[nature] * montant
    return pondere / total if total else 0.0


def prestations_en_especes(impact) -> float:
    """Montant de l'année (Md€, signé : + pour une hausse) émis par un levier au canal ménages ``prestations``."""
    canaux = impact.get('menages') if isinstance(impact, dict) else None
    if not isinstance(canaux, dict):
        return 0.0
    return float(canaux.get('prestations', 0) or 0)


def taux_du_levier(levier: str, impact) -> float:
    """Taux des prélèvements sur les prestations du levier : celui qu'il déclare (levier à composition), sinon
    celui de sa nature ; 0 pour un levier non déclaré."""
    if isinstance(impact, dict) and CLE_TAUX in impact:
        return float(impact[CLE_TAUX])
    nature = NATURE_DES_PRESTATIONS.get(levier)
    return taux_par_nature()[nature] if nature is not None else 0.0


def retour_du_levier(levier: str, impact) -> float:
    """Prélèvements de l'année sur les prestations du levier (Md€, signé) : τ × prestation ; 0,0 sans
    prestation."""
    prestation = prestations_en_especes(impact)
    if not prestation:
        return 0.0
    return taux_du_levier(levier, impact) * prestation


def retour_direct(impacts: Mapping[str, object]) -> float:
    """Retour direct de l'année aux recettes (Md€, signé) : Σ des leviers, τ × prestation. Nul, au bit, pour un
    budget sans prestation en espèces."""
    total = 0.0
    for levier, impact in impacts.items():
        retour = retour_du_levier(levier, impact)
        if retour:
            total += retour
    return total


def canaux_nets(levier: str, impact) -> Mapping[str, float]:
    """Canaux ménages du levier, prestations comptées nettes de leurs prélèvements : (1 − τ) × prestation (le
    dict du levier tel quel sans prestation)."""
    canaux = impact['menages']
    prestation = prestations_en_especes(impact)
    if not prestation:
        return canaux
    return dict(canaux, prestations=(1.0 - taux_du_levier(levier, impact)) * prestation)
