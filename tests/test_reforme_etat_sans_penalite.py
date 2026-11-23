"""Réforme de l'État (``fonction_publique_reforme``) : la pénalité de « dégradation du service » est retirée.

Jusqu'ici, une fusion des agences au-delà de 70 % avec une numérisation sous 30 % ajoutait 0,3 Md€ par an (euros
2025, à l'indice de prix des dépenses) dès la deuxième année des cohortes. Arbitrage du mainteneur du 18/11/2026 :
convention sans source, et marche au franchissement des deux seuils, qui faisait rougir le balayage des
discontinuités (``test_scan_discontinuites_v067.py``). Aucun des dix programmes publiés ne règle ces curseurs
(simulateur seul) : leurs chiffres ne bougent pas.

Ce que la garde vérifie : TOUS les impacts publiés du levier (dépense, recettes, compétitivité, Gini, canaux des
ménages, production publique en volume) sont CONTINUS autour de chaque ancien seuil (fusion à 70 % sans
numérisation ; numérisation à 30 % avec une fusion de 80 %), chaque année, dans les deux modes (historique et cadre
2028) : aucun écart de part et d'autre du seuil (± 1e-6 point de curseur), et une grille fine (pas de 0,02 point sur
± 0,1) sans rupture de pente. Le montant exact (coûts − économies, sans pénalité) est gardé par
``test_fp_rampe_v067.py::test_aucune_penalite_de_degradation_du_service``.

Mesuré le 23/11/2026 (pleine précision) : écart de part et d'autre du seuil ≤ 7,4e-7 ; différence seconde sur la
grille ≤ 1,4e-8. L'ancienne pénalité : 0,31 Md€ au moins sur la dépense.
"""
import pytest

from budget_simulator.simulator import BudgetSimulatorV45

from cadre_harness import pleine_precision

LEVIER = 'fonction_publique_reforme'
H = 1e-6                    # écart de part et d'autre du seuil (point de curseur)
PAS, DEMI_GRILLE = 0.02, 5  # grille fine : seuil + k × PAS, k de −5 à +5
TOLERANCE_ECART = 1e-5      # même unité que l'impact (Md€, ou fraction pour la compétitivité et le Gini)
TOLERANCE_COURBURE = 1e-6


def _a_plat(impacts, prefixe=''):
    plat = {}
    for cle, valeur in (impacts or {}).items():
        if isinstance(valeur, dict):
            plat.update(_a_plat(valeur, f'{prefixe}{cle}.'))
        else:
            plat[f'{prefixe}{cle}'] = float(valeur)
    return plat


def _impacts_du_levier(params, annee_debut):
    with pleine_precision():
        _, _, rapport = BudgetSimulatorV45(periods=10, mesures={LEVIER: params},
                                           annee_debut=annee_debut).simulate()
    return {an['Année']: _a_plat(an.get(LEVIER)) for an in rapport['measure_impacts_by_year']
            if an['Année'] >= 2026}


def _serie(sorties, annee, cle):
    return [s[annee].get(cle, 0.0) for s in sorties]


CAS = [('fusion_agences', 70.0, {'digitalisation': 0}), ('digitalisation', 30.0, {'fusion_agences': 80})]
IDS = ['fusion_70', 'numerisation_30']


@pytest.mark.parametrize('annee_debut', [None, 2028], ids=['historique', 'cadre2028'])
@pytest.mark.parametrize('curseur, seuil, autre', CAS, ids=IDS)
def test_aucun_impact_ne_saute_au_franchissement_des_anciens_seuils(curseur, seuil, autre, annee_debut):
    sous = _impacts_du_levier({**autre, curseur: seuil - H}, annee_debut)
    dessus = _impacts_du_levier({**autre, curseur: seuil + H}, annee_debut)
    assert sous.keys() == dessus.keys()
    sauts = {(an, cle): dessus[an].get(cle, 0.0) - sous[an].get(cle, 0.0)
             for an in sous for cle in set(sous[an]) | set(dessus[an])
             if abs(dessus[an].get(cle, 0.0) - sous[an].get(cle, 0.0)) > TOLERANCE_ECART}
    assert not sauts, sauts
    # La garde ne compare pas deux zéros : le levier agit de part et d'autre du seuil, sur plusieurs canaux.
    assert any(abs(v.get('depenses', 0.0)) > 1.0 for v in sous.values())
    assert any(abs(v.get('menages.remunerations_publiques', 0.0)) > 0.1 for v in sous.values())
    assert {'depenses', 'competitivite', 'gini'} <= set().union(*sous.values())


@pytest.mark.parametrize('annee_debut', [None, 2028], ids=['historique', 'cadre2028'])
@pytest.mark.parametrize('curseur, seuil, autre', CAS, ids=IDS)
def test_aucune_rupture_sur_une_grille_fine_autour_des_anciens_seuils(curseur, seuil, autre, annee_debut):
    """Différence seconde de chaque impact, chaque année, sur la grille : nulle à la pente près (une marche de δ y
    laisse ± δ)."""
    xs = [seuil + k * PAS for k in range(-DEMI_GRILLE, DEMI_GRILLE + 1)]
    sorties = [_impacts_du_levier({**autre, curseur: x}, annee_debut) for x in xs]
    ruptures = {}
    for an in sorties[0]:
        for cle in set().union(*(s[an] for s in sorties)):
            v = _serie(sorties, an, cle)
            courbure = max(abs(v[i + 1] - 2 * v[i] + v[i - 1]) for i in range(1, len(v) - 1))
            if courbure > TOLERANCE_COURBURE:
                ruptures[(an, cle)] = courbure
    assert not ruptures, ruptures
