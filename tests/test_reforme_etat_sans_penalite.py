"""Réforme de l'État (``fonction_publique_reforme``) : la pénalité de « dégradation du service » est retirée.

Jusqu'ici, une fusion des agences au-delà de 70 % avec une numérisation sous 30 % ajoutait 0,3 Md€ par an (euros
2025, à l'indice de prix des dépenses) dès la deuxième année des cohortes. Arbitrage du mainteneur du 18/11/2026 :
convention sans source, et marche au franchissement des deux seuils, qui faisait rougir le balayage des
discontinuités (``test_scan_discontinuites_v067.py``). Aucun des dix programmes publiés ne règle ces curseurs
(simulateur seul) : leurs chiffres ne bougent pas.

Ce que la garde vérifie : la dépense du levier est CONTINUE au franchissement de chaque ancien seuil (fusion à 70 %
sans numérisation ; numérisation à 30 % avec une fusion de 80 %), chaque année, dans les deux modes (historique et
cadre 2028). Le montant exact (coûts − économies, sans pénalité) est gardé par
``test_fp_rampe_v067.py::test_aucune_penalite_de_degradation_du_service``.
"""
import pytest

from budget_simulator.simulator import BudgetSimulatorV45

LEVIER = 'fonction_publique_reforme'
# Écart de part et d'autre du seuil : la pente du levier (≈ 0,1 Md€ par point de curseur) y produit un écart de
# l'ordre de 1e-7 Md€ ; l'ancienne pénalité, 0,3 Md€ au moins.
H = 1e-6
TOLERANCE_MD = 1e-4


def _depenses_du_levier(params, annee_debut):
    _, _, rapport = BudgetSimulatorV45(periods=10, mesures={LEVIER: params},
                                       annee_debut=annee_debut).simulate()
    return {an['Année']: (an.get(LEVIER) or {}).get('depenses', 0.0)
            for an in rapport['measure_impacts_by_year'] if an['Année'] >= 2026}


@pytest.mark.parametrize('annee_debut', [None, 2028], ids=['historique', 'cadre2028'])
@pytest.mark.parametrize('curseur, seuil, autre', [
    ('fusion_agences', 70.0, {'digitalisation': 0}),
    ('digitalisation', 30.0, {'fusion_agences': 80}),
], ids=['fusion_70', 'numerisation_30'])
def test_aucune_marche_au_franchissement_des_anciens_seuils(curseur, seuil, autre, annee_debut):
    sous = _depenses_du_levier({**autre, curseur: seuil - H}, annee_debut)
    dessus = _depenses_du_levier({**autre, curseur: seuil + H}, annee_debut)
    assert sous.keys() == dessus.keys()
    sauts = {an: dessus[an] - sous[an] for an in sous if abs(dessus[an] - sous[an]) > TOLERANCE_MD}
    assert not sauts, sauts
    # Le levier agit bien de part et d'autre du seuil (la garde ne compare pas deux zéros).
    assert any(abs(v) > 1.0 for v in sous.values())
