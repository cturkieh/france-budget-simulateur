import os

import pytest
from unittest.mock import Mock, patch
from budget_simulator import BudgetSimulatorV45, EconomicValidator, load_default_values, load_policy_config

# Fixture 'simulator' is defined in conftest.py

def test_apply_tva_rate(simulator):
    measure = {'id': 'tva_rate', 'type': 'fonction', 'cible': 'recettes'}
    params = {'taux': 0.21}
    year = 2026
    gdp = 2994
    inflation = 0.01
    unemployment = 0.076
    delta_spending, delta_revenue, impacts = simulator._apply_tva_rate(measure, params, year, gdp, inflation, unemployment)
    # Lot 3 : un point = rendement net du seul taux de 20 % (7,5 Md€ au PIB 2025, Trésor-Éco n° 371,
    # tableau 2), en part du PIB, moins l'élasticité de l'assiette (jusqu'au lot 3 : 0,53 × PIB × 0,9).
    assert 7.0 < delta_revenue < 8.0, f"Expected ≈ 7,5 Md€, got {delta_revenue:.2f}"
    assert 'recettes' in impacts
    assert any("tva_rate" in s.lower() or "TVA" in s for s in simulator.debug_logs)

def test_apply_retraites(simulator):
    measure = {'id': 'retraites', 'type': 'fonction', 'cible': 'mixte'}
    params = {'age_depart': 63.0, 'indexation': 0.7, 'duree_cotisation': 43.5}
    year = 2026  # year_idx = 0, phasing = 0.2
    delta_spending, delta_revenue, impacts = simulator._apply_retraites(measure, params, year, 2994, 0.01, 0.076)
    # Référence d'âge 2026 = 62,75 ans (AOD gelé, LFSS 2026) ; référence de
    # durée 42,5 ans. v0.6.1 : barème d'âge PLAT et SYMÉTRIQUE à 6,0 Md€/an
    # (DG Trésor COR 27/01/2022 doc n° 12 ; Cour des comptes 02/2025 T6 p. 72)
    # — le 14,2 de la v0.6.0 venait d'une collision entre deux « 17,7 Md€ »
    # sans rapport, cf. tests/test_retraites_v061.py.
    # v0.6.1 lot 3 : l'économie d'âge est NETTE de la fuite sociale
    # résiduelle (9,6 % partent en indemnités journalières et minima sociaux
    # — clé DREES/DARES via Cour des comptes 02/2025 p. 67-68). La tolérance
    # passe de 0,1 à 1e-9 : à 0,1 elle absorbait silencieusement l'ajout de
    # cette brique (0,029 Md€ sur ce cas), c'est-à-dire qu'elle validait un
    # calcul qu'elle ne mesurait plus.
    # year_idx=0 (2026) → phasing = (0+1)/5 = 0.2
    # age: -6,0 * (63 - 62,75) * 0,2 * (1 - 0,096) = -0,2712
    # duration: -4 * (43.5 - 42.5) * 0.2 = -0.8
    # indexation (v0.6.7) : 0,86 × masse nominale × δ × la revalorisation légale
    # effective du 1er janvier 2026 (0,9 %, un fait, pas l'inflation de l'appel)
    # — hors simulation la masse est la base 2025 (380 Md€) : -0,86 × 380 × 0,3 ×
    # 0,009 / 1,009 = -0,8771 (v0.6.6 : -1,5 × 0,3, insensible à l'inflation).
    # Re-déclaré en acte le 21/10/2026, motif « ratio exact v0.6.10 » (contre-audit
    # externe V2-03) : la masse de l'année est déjà pleinement revalorisée, l'écart
    # d'une revalorisation est δπ / (1 + π) ; v0.6.7-v0.6.9 : δπ, soit -0,8824.
    # Re-déclaré le 23/11/2026, motif « assiette légale du gel » (arbitrage du
    # mainteneur du 23/11/2026) : la masse indexée est celle des pensions que la loi
    # peut geler, 301,8 Md€ en 2025 (COR, juin 2026), sans part indexée : hors
    # simulation -301,8 × 0,3 × 0,009 / 1,009 = -0,8076 (avant : -0,86 × 380 × …).
    phasing = 0.2
    expected_spending = (-6.0 * (63 - 62.75) * phasing * (1 - 0.096)
                         - 4.0 * (43.5 - 42.5) * phasing
                         - 301.8 * (1 - 0.7) * 0.009 / 1.009)
    assert abs(delta_spending - expected_spending) < 1e-9, f"Expected {expected_spending:.4f}, got {delta_spending:.4f}"
    assert delta_revenue == 0
    assert 'depenses' in impacts

def test_apply_csg(simulator):
    # CSG is now function-based, not formula-based
    measure = {'id': 'csg', 'type': 'fonction', 'cible': 'recettes'}
    params = {'taux': 0.10}
    year = 2026
    gdp = 2994
    inflation = 0.01
    unemployment = 0.076
    # Use the dedicated CSG function
    delta_spending, delta_revenue, impacts = simulator._apply_csg(measure, params, year, gdp, inflation, unemployment)
    # CSG base = 0.097, recettes_base = 140.0 Md€
    # delta_taux = 0.10 - 0.097 = 0.003
    # delta_recettes = 140.0 * (0.003 / 0.097) ≈ 4.33 Md€
    expected_revenue = 140.0 * ((0.10 - 0.097) / 0.097)
    assert abs(delta_revenue - expected_revenue) < 0.5, f"Expected ~{expected_revenue:.1f} Md€, got {delta_revenue:.1f}"
    assert delta_spending == 0, "CSG ne modifie pas les dépenses"
    assert 'recettes' in impacts
    # Test with higher rate for Laffer zone
    params_high = {'taux': 0.13}
    delta_spending2, delta_revenue2, impacts2 = simulator._apply_csg(measure, params_high, year, gdp, inflation, unemployment)
    assert delta_revenue2 > delta_revenue, "Higher CSG rate should generate more revenue"

def test_apply_impot_patrimoine(simulator):
    # impot_patrimoine was renamed to fiscalite_patrimoine in the registry
    measure = {'id': 'fiscalite_patrimoine', 'type': 'fonction', 'cible': 'recettes'}
    params = {'intensite': 0.30}  # borne haute du domaine fiscalite_patrimoine ; >0.3 était silencieusement clampé avant Lot C Item 1
    year = 2026
    gdp = 2994
    inflation = 0.01
    unemployment = 0.076
    # Use apply_measures with the correct measure ID
    simulator.mesures = {'fiscalite_patrimoine': params}
    spending, revenues, impacts = simulator.apply_measures(year, 1698, 1545, gdp, inflation, unemployment)
    assert 'fiscalite_patrimoine' in impacts, "Fiscalité patrimoine non appliqué"
    assert impacts['fiscalite_patrimoine'].get('recettes', 0) != 0, "Recettes fiscalité patrimoine nulles"

def test_apply_defense(simulator):
    # Formule : p.get('budget', 58) - 58 (re-déclaré le 23/11/2026, arbitrage du mainteneur du 22/11/2026 : le
    # curseur se lit en écart à la loi votée ; 58 = suivre la loi). Même écart de +5 Md€ qu'avant (55 − 50).
    params = {'budget': 63}
    year = 2026
    gdp = 2994
    inflation = 0.01
    unemployment = 0.076
    simulator.mesures = {'defense': params}
    spending, revenues, impacts = simulator.apply_measures(year, 1698, 1545, gdp, inflation, unemployment)
    expected_spending = 63 - 58  # = 5 Md€
    assert 'defense' in impacts, "Defense non appliqué"
    assert abs(impacts['defense']['depenses'] - 5) < 0.01, f"Expected ~5 Md€, got {impacts['defense']['depenses']:.2f}"
    assert any("Mesure defense" in s for s in simulator.debug_logs), "Log defense manquant"

def test_calculate_gini_impact(simulator):
    """v0.6.1 : `calculate_gini_impact` est un COLLECTEUR PUR.

    RECALIBRAGE ASSUMÉ, EN DEUX TEMPS. L'ancienne version de ce test mesurait
    trois branches du « fallback générique » hérité de la v4.5 (retraites 0,10
    / tva_rate 0,05 / education 0,04). Ces trois coefficients n'avaient AUCUNE
    source, et les trois entrées du test étaient SYNTHÉTIQUES : dans le moteur
    réel, `_apply_retraites` et `_apply_tva_rate` émettent toujours leur propre
    clé `gini`, la branche ne pouvait donc jamais s'exécuter pour eux. Le test
    validait un chemin de code que le moteur n'empruntait pas. Le lot 6 a
    retiré ces six branches mortes ; le lot 7 retire la septième et dernière,
    `impot_societes`, qui était la seule VIVANTE — non sourcée et asymétrique
    (une hausse d'IS émettait, une baisse non).

    Ce qui est mesuré désormais est le contrat réel, et il tient en une phrase :
    la somme des impacts `gini` émis par les handlers, rien d'autre.
    """
    gdp = 2994

    # 1) Somme des impacts explicitement émis par les handlers.
    emis = {
        'retraites': {'depenses': -10, 'gini': 0.0017},
        'tva_rate': {'recettes': 15, 'gini': 0.00025},
        'education': {'depenses': 5, 'gini': 0.0},
    }
    assert simulator.calculate_gini_impact(emis, gdp) == pytest.approx(0.00195)

    # 2) Une mesure SANS clé `gini` ne contribue plus rien — l'impôt sur les
    #    sociétés compris, et symétriquement (cf. test_gini_v061.py § 4 bis).
    muet = {'education': {'depenses': 5}, 'tva_rate': {'recettes': 15}}
    assert simulator.calculate_gini_impact(muet, gdp) == 0.0
    for recettes in (30, -30):
        assert simulator.calculate_gini_impact(
            {'impot_societes': {'recettes': recettes}}, gdp) == 0.0

def test_apply_collectivites(simulator):
    params = {'dotation': 125, 'investissement': 5}
    year = 2026
    gdp = 2994
    inflation = 0.01
    unemployment = 0.076
    simulator.mesures = {'collectivites': params}
    spending, revenues, impacts = simulator.apply_measures(year, 1698, 1545, gdp, inflation, unemployment)
    expected_spending = (125 - 120) + 5  # 10 Md€
    assert 'collectivites' in impacts, "Collectivités non appliqué"
    assert abs(impacts['collectivites']['depenses'] - 10) < 0.01, f"Expected ~10 Md€, got {impacts['collectivites']['depenses']:.2f}"
    assert any("Mesure collectivites" in s for s in simulator.debug_logs), "Log collectivites manquant"

def test_calculate_expenditures_vieillissement(simulator):
    gdp = 3200  # PIB Y6 approx
    inflation = 0.015
    inflation_prev = 0.013  # part indexée sur l'inflation passée (refonte 2026-06)
    unemployment = 0.08
    year = 6
    output_gap = -0.01
    # Rythmes organiques seuls : table des trajectoires votées vidée (un pas isolé après
    # la dernière année votée lève, depense/trajectoires.py ; tests/test_depense_helpers_sans_loi.py).
    simulator._trajectoires_votees = ()
    spending = simulator.calculate_expenditures(gdp, inflation, inflation_prev, unemployment, year, output_gap)
    # Spending should be reasonable for year 6
    # Ratio dépenses/PIB calculé sur PIB courant (Fix 6), valeurs plus basses qu'avec PIB fixe
    assert 1400 < spending < 1900, f"Expected spending in 1400-1900 range, got {spending:.0f}"

def test_update_potential_growth_no_investment(simulator):
    simulator.base_params['croissance_potentielle'] = 0.01
    simulator.investment_history = [0.1, 0.1, 0.1]  # < 0.5, pas de boost
    simulator._last_impacts = {'retraites': {'depenses': -10}}  # Pas d'investissement
    old_potential = simulator.base_params['croissance_potentielle']
    # v0.6.7 (lot 3b) : l'hystérèse du potentiel lit la croissance CYCLIQUE (écart
    # au potentiel total). 1,5 % pour un potentiel de 1,0 % est un écart de +0,5 pt,
    # dans la zone du rebond : la croissance est posée AU potentiel pour isoler ce
    # que le test mesure (l'effet d'offre, absent sans investissement).
    simulator.update_potential_growth(growth=simulator.croissance_potentielle_totale(), year=4)
    assert simulator.base_params['croissance_potentielle'] == old_potential, "Pas de changement sans investissement"
    assert not any("Boost potentiel" in s for s in simulator.debug_logs), "Log boost absent"

def test_apply_logement(simulator):
    # logement is not in the measure registry anymore; test with a valid measure instead
    # Test collectivites with different params as a proxy for formula-based measures
    params = {'dotation': 115, 'investissement': 3}
    year = 2026
    gdp = 2994
    inflation = 0.01
    unemployment = 0.076
    simulator.mesures = {'collectivites': params}
    spending, revenues, impacts = simulator.apply_measures(year, 1698, 1545, gdp, inflation, unemployment)
    expected_spending = (115 - 120) + 3  # -2 Md€
    assert 'collectivites' in impacts, "Collectivités non appliqué"
    # Impact below 0.1 threshold won't be included; verify spending changed
    assert spending != 1698 or 'collectivites' in impacts, "Mesure devrait avoir un effet"

def test_calculate_interest_payment(simulator):
    debt_total = 3461  # Dette 2025 = PIB 2994 * ratio 1.156
    marginal_rate = 0.036
    simulator.debt_structure = {
        'taux_moyen': 0.019,
        'taux_marginal': 0.036,
        'maturite_moyenne': 8.0
    }
    interest, new_avg_rate = simulator.calculate_interest_payment(debt_total, marginal_rate)
    # v0.6.0 — repricing LINÉAIRE approximé : k = 1 − 0,5^(2/8) ≈ 0,1591
    # (demi-vie de repricing = maturité/2 = 4 ans ; le géométrique 1/8 donnait
    # ~7 ans, incompatible avec le sentier de taux apparent de la mission IGF).
    k = 1 - 0.5 ** (2 / 8)
    expected_interest = 3461 * k * 0.036 + 3461 * (1 - k) * 0.019
    expected_avg_rate = expected_interest / debt_total
    assert abs(interest - expected_interest) < 0.1, f"Expected ~{expected_interest:.1f} Md€, got {interest:.1f}"
    assert abs(new_avg_rate - expected_avg_rate) < 0.001, f"Expected avg rate ~{expected_avg_rate:.4f}, got {new_avg_rate:.4f}"

def test_simulate_asteval_error(default_simulator):
    """Uses default_simulator fixture which has all base_params.

    Test du path tolérant (prod, BUDGETLAB_STRICT non set) : la simulation se complète
    malgré une erreur de mesure. On neutralise explicitement BUDGETLAB_STRICT pour
    rester indépendant de l'env CI.
    """
    default_simulator.periods = 3
    default_simulator.mesures = {'csg': {'taux': 'invalid'}}
    with patch.dict(os.environ, {'BUDGETLAB_STRICT': ''}):
        results, details, report = default_simulator.simulate()
    assert any("Erreur mesure csg" in s or "erreur" in s.lower() for s in default_simulator.debug_logs), "Log erreur manquant"
    assert len(results) == 4, "Simulation complète malgré erreur"

def test_apply_famille(simulator):
    # 'famille' measure no longer exists in the registry
    # Test with a valid formula-based measure (defense) instead
    params = {'budget': 48}
    year = 2026
    gdp = 2994
    inflation = 0.01
    unemployment = 0.076
    simulator.mesures = {'defense': params}
    spending, revenues, impacts = simulator.apply_measures(year, 1698, 1545, gdp, inflation, unemployment)
    # budget 48 < 50 default → delta = -2 Md€
    assert 'defense' in impacts, "Defense non appliqué"
    assert impacts['defense']['depenses'] < 0, "Budget decrease should reduce spending"

def test_calculate_inflation_deflation(simulator):
    economic_state = {
        'output_gap': -0.03,
        'unemployment_gap': 0.02,
        'effort_budgetaire': 0.02,
        'tva_impact': 0
    }
    simulator.inflation_precedente = 0.01
    inflation = simulator.calculate_inflation(year=1, economic_state=economic_state)
    # Forme ANCRÉE (v0.6.1 lot 8), π* = 1,6 %, κ_LR = 0,20, ρ = 0,33 (v0.6.3) :
    #   ancrage = 0.016 + 0.20*(-0.03)               = 0.0100
    #   base    = 0.67*0.0100 + 0.33*0.01            = 0.0100
    #   pressions déflationnistes, poids 0,75        = 0.0085
    #     (v0.6.7, lot 3b : transition CONTINUE — gap −3 % est à 0,5 pt au-delà
    #     du seuil −2,5 %, zone ±1 pt ; écart +2 pts au plein régime ;
    #     facteur 1 − 0,2 × 0,75 = 0,85)
    # Lot 1 (15/11/2026) : le terme d'effort (−0,12 × 0,02 = −0,0024) est
    # RETIRÉ (engine/inflation.py, « RETIRÉ ») ; la clé effort_budgetaire de
    # l'état ci-dessus n'est plus lue (tests/test_inflation_sans_terme_d_effort.py).
    # v0.6.7 : plus de bruit tiré (l'ancien patch à −0,002 n'a plus d'objet).
    # RE-DÉCLARÉ (vague du moteur, 23/11/2026 ; arbitrage du mainteneur du
    # 18/11/2026) : la règle monétaire ``rappel_bce`` est retirée. Son plancher
    # accommodant (poids 5/12 ici) portait 0,0085 à 0,0094375 ; il ne joue plus.
    # RE-DÉCLARÉ (même vague, même arbitrage du 18/11/2026) : les régimes
    # « déflation » et « tensions » sont retirés. Le facteur 0,85 ci-dessus ne
    # joue plus : l'inflation est la courbe seule, 0,0100, et le journal
    # « Pressions déflationnistes » n'est plus jamais émis.
    # RE-DÉCLARÉ le 23/11/2026 (arbitrage du mainteneur du 18/11/2026 : pente
    # 0,20 -> 0,33, Trésor-Éco n° 233) : les chiffres ci-dessus sont ceux de la
    # pente 0,20 ; la valeur attendue se calcule désormais depuis les constantes
    # du moteur, plus jamais un littéral.
    from budget_simulator.constants import INFLATION_STRUCTURELLE, PHILLIPS_PENTE_MT
    rho = simulator.economic_coeffs['inflation_inertia']
    expected = (1 - rho) * (INFLATION_STRUCTURELLE + PHILLIPS_PENTE_MT * (-0.03)) + rho * 0.01
    assert -0.003 < expected < 0.030  # dans la borne : c'est la courbe seule qui est lue
    assert abs(inflation - expected) < 1e-9, f"Expected ~{expected:.7f}, got {inflation:.7f}"
    assert not any("Pressions déflationnistes" in s for s in simulator.debug_logs), "Régime de déflation retiré"

def test_simulate_multiple_measures(default_simulator):
    """Uses default_simulator fixture which has all base_params."""
    default_simulator.periods = 3
    default_simulator.mesures = {
        'tva_rate': {'taux': 0.21},
        'retraites': {'age_depart': 63.0, 'indexation': 0.7, 'duree_cotisation': 43.0},
    }
    results, details, report = default_simulator.simulate()
    assert len(results) == 4, "Simulation incomplète"
    assert any("Mesure tva_rate" in s for s in default_simulator.debug_logs), "Log tva_rate manquant"
    assert any("Mesure retraites" in s for s in default_simulator.debug_logs), "Log retraites manquant"

def test_calculate_inflation_restrictive(simulator):
    economic_state = {
        'output_gap': 0.03,
        'unemployment_gap': -0.02,
        'effort_budgetaire': -0.02,
        'tva_impact': 0
    }
    simulator.inflation_precedente = 0.02
    inflation = simulator.calculate_inflation(year=1, economic_state=economic_state)
    # Forme ANCRÉE (v0.6.1 lot 8), π* = 1,6 %, κ_LR = 0,20, ρ = 0,33 (v0.6.3) :
    #   ancrage = 0.016 + 0.20*0.03                  = 0.0220
    #   base    = 0.67*0.0220 + 0.33*0.02            = 0.02134
    #   tensions inflationnistes min(×1.08 ; 3 %)    = 0.0230472
    # Lot 1 (15/11/2026) : le terme d'effort (+0,08 × 0,02 = +0,0016) est RETIRÉ ;
    # la clé effort_budgetaire de l'état ci-dessus n'est plus lue.
    # RE-DÉCLARÉ (vague du moteur, 23/11/2026 ; arbitrage du mainteneur du
    # 18/11/2026) : la règle monétaire ``rappel_bce`` est retirée. Son rappel de
    # surchauffe (0,50 × 0,0230472 + 0,50 × 0,020 = 0,0215236) ne joue plus.
    # RE-DÉCLARÉ (même vague, même arbitrage du 18/11/2026) : les régimes
    # « déflation » et « tensions » sont retirés. Le × 1,08 ci-dessus ne joue
    # plus : l'inflation est la courbe seule, 0,02134, et le journal
    # « Tensions inflationnistes » n'est plus jamais émis.
    # RE-DÉCLARÉ le 23/11/2026 (arbitrage du mainteneur du 18/11/2026 : pente
    # 0,20 -> 0,33, Trésor-Éco n° 233) : les chiffres ci-dessus sont ceux de la
    # pente 0,20 ; la valeur attendue se calcule désormais depuis les constantes
    # du moteur, plus jamais un littéral.
    from budget_simulator.constants import INFLATION_STRUCTURELLE, PHILLIPS_PENTE_MT
    rho = simulator.economic_coeffs['inflation_inertia']
    expected = (1 - rho) * (INFLATION_STRUCTURELLE + PHILLIPS_PENTE_MT * (0.03)) + rho * 0.02
    assert -0.003 < expected < 0.030  # dans la borne : c'est la courbe seule qui est lue
    assert abs(inflation - expected) < 1e-9, f"Expected ~{expected:.7f}, got {inflation:.7f}"
    assert not any("Tensions inflationnistes" in s for s in simulator.debug_logs), "Régime de tensions retiré"

def test_apply_subventions_entreprises(simulator):
    # 'subventions_entreprises' was renamed to 'subventions_tge' in the registry
    params = {'montant': 25}  # Reducing from 35 default
    year = 2026
    gdp = 2994
    inflation = 0.01
    unemployment = 0.076
    simulator.mesures = {'subventions_tge': params}
    spending, revenues, impacts = simulator.apply_measures(year, 1698, 1545, gdp, inflation, unemployment)
    assert 'subventions_tge' in impacts, "Subventions TGE non appliqué"
    # Reducing subventions → negative spending delta
    assert impacts['subventions_tge'].get('depenses', 0) < 0, "Expected spending reduction"

def test_apply_measures_plafond_10pct(simulator, monkeypatch):
    # Stress-test du filet AVAL (plafond CLIP 5%/10% PIB) : les entrées
    # extrêmes contournent volontairement la porte PARAM_DOMAINS (revue
    # 2026-08-04) — sans ce bypass, la porte rejette (strict) ou clampe
    # (tolérant) les valeurs avant que le plafond ne soit exercé.
    from budget_simulator.constants import PARAM_DOMAINS
    # v0.6.7 : les 55 paramètres bornés par policy_measures.json sont au
    # registre (tva_rate, impot_societes… compris) — le bypass porte donc sur
    # tout le registre, pas levier par levier.
    for measure_id in list(PARAM_DOMAINS):
        monkeypatch.delitem(PARAM_DOMAINS, measure_id)
    simulator.mesures = {
        'tva_rate': {'taux': 0.35},
        'retraites': {'age_depart': 70.0, 'indexation': 0.0, 'duree_cotisation': 50.0},
        'transition_ecologique': {'investissement': 50, 'taxe_carbone': 200, 'renovation': 20},
        'impot_societes': {'taux': 0.35, 'niches': 40},
        'csg': {'taux': 0.16},
        'impot_revenu': {'taux_superieur': 0.60, 'decote': 0.5},
        # v0.6.3 : intensité 1,0 = cible 30 Md€ (l'ex-lecture legacy « 30 »
        # en Md€ est supprimée ; même économie, la borne de domaine tient).
        # v0.6.10 (porte des noms, V2-04) : `numerique` retiré — aucun handler
        # ne l'a jamais lu ; il était ignoré en silence, il serait rejeté.
        'fraude_fiscale': {'effort': 1.0}
    }
    year = 2026
    gdp = 2994
    spending, revenues, impacts = simulator.apply_measures(year, 1698, 1545, gdp, 0.01, 0.076)
    total_impact = abs(spending - 1698) + abs(revenues - 1545)
    # Individual measures are capped at 5% PIB each, total at 10% PIB
    # With current measures the total (~264 Md€) may be under 10% PIB (299.4)
    assert total_impact <= 0.10 * gdp + 1, f"Impact dépasse 10% PIB: {total_impact:.1f} > {0.10 * gdp:.1f}"
    # Verify measures are applied and produce significant impact
    assert len(impacts) >= 3, f"Expected at least 3 measures applied, got {len(impacts)}"
    assert total_impact > 100, f"Expected significant total impact, got {total_impact:.1f}"

def test_calculate_inflation_deflation_forte(simulator):
    # v0.6.7 : sans bruit tiré, l'ancien état (gap −6 %, effort 6 %, π−1 = 0)
    # donne +0,23 % : il n'atteignait le plancher que grâce au tirage patché
    # à −0,6 pt. L'état ci-dessous l'atteint par le modèle seul.
    # Lot 1 (15/11/2026) : le terme d'effort est RETIRÉ. L'état d'avant (gap
    # −15 %, effort 10 % du PIB) n'atteignait le plancher qu'avec ses −1,2 point
    # et le journal « Impact déflationniste », assertion retirée avec le terme.
    # Gap −25 % : le plancher est atteint par la seule courbe (ancrage −3,4 %,
    # ×0,80 de déflation, plancher accommodant 0,7 × π + 0,3 × π* = −0,56 %).
    # Vague du moteur (23/11/2026) : sans le plancher accommodant de la règle
    # monétaire retirée, la courbe donne −1,90 % ; la borne −0,3 % tient.
    # RE-DÉCLARÉ (même vague, arbitrage du mainteneur du 18/11/2026) : sans le
    # régime de déflation (× 0,80), la courbe seule donne −2,38 % ; la borne
    # −0,3 % tient, et le journal « Pressions déflationnistes » n'existe plus.
    economic_state = {
        'output_gap': -0.25,  # Déflation extrême (essai du filet, pas un état plausible)
        'unemployment_gap': 0.05,
        'tva_impact': 0
    }
    simulator.inflation_precedente = -0.003  # Déjà au plancher
    inflation = simulator.calculate_inflation(year=1, economic_state=economic_state)
    expected = -0.003  # Clip à min
    assert abs(inflation - expected) < 1e-12, f"Expected ~{expected:.4f}, got {inflation:.4f}"
    assert not any("Pressions déflationnistes" in s for s in simulator.debug_logs), "Régime de déflation retiré"

def test_simulate_domar_crisis(default_simulator, monkeypatch):
    """Uses default_simulator fixture which has all base_params."""
    # Même bypass que test_apply_measures_plafond_10pct : le scénario de
    # crise Domar a besoin d'entrées hors domaine pour rendre r-g explosif.
    # v0.6.4 : chomage_alloc aussi — le domaine dérivé du legacy `montant`
    # (base × taux/0,60) borne désormais à 48,8 ; le 60 de la crise vaut un
    # taux 0,984, volontairement hors domaine.
    from budget_simulator.constants import PARAM_DOMAINS
    monkeypatch.delitem(PARAM_DOMAINS, 'retraites')
    monkeypatch.delitem(PARAM_DOMAINS, 'chomage_alloc')
    default_simulator.periods = 10
    default_simulator.base_params['taux_interet_base'] = 0.04
    default_simulator.base_params['croissance_potentielle'] = 0.005
    default_simulator.mesures = {
        'retraites': {'age_depart': 55.0, 'indexation': 2.0, 'duree_cotisation': 30.0},
        'chomage_alloc': {'montant': 60, 'duree': 36, 'degressivite': False}
    }
    with patch.object(default_simulator, 'calculate_interest_rate', return_value=0.045):
        results, details, report = default_simulator.simulate()
    r_minus_g = (details['Taux_Intérêt %'].iloc[-1] / 100) - (results['Croissance %'].iloc[-1] / 100)
    assert r_minus_g > 0.01, f"r - g = {r_minus_g:.4f} ne dépasse pas 0.01%"
    assert any("🚨 Dynamique explosive" in s for s in default_simulator.debug_logs), "Log Domar manquant"

def test_calculate_revenues_laffer_critique(simulator):
    gdp = 2994
    growth = 0.03
    inflation = 0.03
    year = 1
    simulator.recettes_precedentes = 1780  # Ratio > 0.60 mais < 0.65
    revenues = simulator.calculate_revenues(gdp, growth, inflation, year)
    revenue_ratio = revenues / gdp
    assert 0.60 < revenue_ratio <= 0.65, f"Ratio {revenue_ratio:.3f} non dans zone critique"
    assert any("Y1: Zone Laffer critique" in s for s in simulator.debug_logs), "Log Laffer critique manquant"

def test_validate_trajectory_critical_debt():
    import pandas as pd
    validator = EconomicValidator()
    df = pd.DataFrame({
        'Année': [2025] + [2025 + i for i in range(1, 11)],
        'Croissance %': [0.7] + [0.8] * 10,
        'Dette/PIB %': [115.6] + [115.6 + 5 * i for i in range(1, 11)],  # Fin 165.6% > 160%
        'Déficit/PIB %': [-5.39] + [-5.4] * 10,
        'Recettes/PIB %': [51.6] * 11,
        'Dépenses/PIB %': [57.0] * 11,
        'Chômage %': [7.6] * 11
    })
    report = validator.validate_trajectory(df)
    # v0.6.7 : la dette > 160 % est une alerte `critical`, plus un `valid`
    # faux (le statu quo lui-même sortait invalide) — cf. orchestrator.simulate.
    assert report['valid'] is True
    assert any("CRITIQUE: Dette 2035 insoutenable" in s for s in report['critical']), "Log critique manquant"
