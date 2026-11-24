import logging

import pytest

from budget_simulator import BudgetSimulatorV45, FiscalMultipliers, EconomicValidator

# Fixtures 'simulator' and 'multipliers' are defined in conftest.py


def _jumeau(sim):
    """Second simulateur dans le même état d'entrée que la fixture ``simulator`` (paramètres figés, PIB, recettes,
    tendanciel d'entrée, impacts de l'année) : témoin d'une même clôture ou d'une même croissance (24/11/2026)."""
    autre = BudgetSimulatorV45(periods=sim.periods)
    autre.base_params = dict(sim.base_params)
    autre.pib_nominal = sim.pib_nominal
    autre.recettes_precedentes = sim.recettes_precedentes
    autre._pre_simulate_croissance_potentielle = sim._pre_simulate_croissance_potentielle
    autre._last_impacts = dict(getattr(sim, '_last_impacts', None) or {})
    autre.debug_logs = []
    return autre

def test_get_multiplier_consolidation(multipliers):
    economic_state = {
        'output_gap': -0.02,
        'unemployment_gap': 0.02,
        'debt_ratio': 1.2,
        'interest_rate': 0.01
    }
    composition = {'recettes': 0.7, 'depenses': 0.3}
    multiplier = multipliers.get_multiplier('consolidation', composition, economic_state, year=1)
    # v0.6.0 : générique consolidation relevé à -0.60 (Ramey 2019, bas de fourchette).
    # Weighted blend: (0.7/1.0)*(-0.50) + (0.3/1.0)*(-0.60) = -0.53
    # part_dep 0.3 ≤ 0.5 → pas d'atténuation confiance
    # v0.6.7 (lot 3b) : régimes à transition CONTINUE (engine/_regimes.py).
    # gap = −2 % et écart = +2 pts sont PILE aux seuils historiques : poids de
    # récession 0,5 → ×(1 + 0,15 × 0,5) = ×1,075 (avant : marche, « −0,02 n'est
    # pas < −0,02 », aucun ajustement) ; ZLB (taux 1 % < 2 %) même poids 0,5 →
    # ×(1 + 0,3 × 0,5) = ×1,15. high_debt (1,2 > 1,10) : ×0,95.
    # v0.6.7 : coefficients recalibrés « centraux » (constants.MULT_*).
    # Re-déclaré le 24/11/2026 : facteurs de conjoncture retirés (décision du mainteneur
    # du 23/11/2026, e4b8921) — plus de ×1,075 au seuil de récession ; restent la borne
    # zéro des taux (×1,15 au seuil) et la dette élevée (×0,95).
    from budget_simulator.constants import MULT_COUPE_DEPENSES, MULT_HAUSSE_IMPOTS
    expected = -(0.7 * MULT_HAUSSE_IMPOTS + 0.3 * MULT_COUPE_DEPENSES) * 0.95 * 1.15
    assert abs(multiplier - expected) < 1e-9, f"Expected ~{expected:.3f}, got {multiplier:.2f}"

def test_get_multiplier_expansion(multipliers):
    economic_state = {
        'output_gap': 0.021,  # >0.02 pour déclencher expansion
        'unemployment_gap': -0.011,  # < -0.01 pour déclencher expansion
        'debt_ratio': 0.9,
        'interest_rate': 0.023
    }
    composition = {'investissement': 0.6, 'recettes': 0.2, 'depenses': 0.2}
    multiplier = multipliers.get_multiplier('expansion', composition, economic_state, year=3)
    # Weighted blend: part_inv=0.6, part_transfers=max(0,0.2-0.6)=0, part_rev=0.2, total=0.8
    # base = (0.6/0.8)*1.2 + (0/0.8)*0.50 + (0.2/0.8)*0.35 = 0.90 + 0 + 0.0875 = 0.9875
    # Expansion : v0.6.7 (lot 3b), transition CONTINUE — gap 2,1 % et écart
    # −1,1 pt sont à 0,1 pt au-delà des seuils (zone ±1 pt) : poids
    # min(0,55 ; 0,55) = 0,55 → ×(1 − 0,15 × 0,55) = ×0,9175 (avant : marche,
    # ×0,85 plein dès 2,0001 %).
    # No Ricardo-Barro (debt < 1.10)
    # Re-déclaré le 24/11/2026 : facteurs de conjoncture retirés (décision du mainteneur
    # du 23/11/2026, e4b8921) — l'état de surchauffe ne réduit plus le multiplicateur
    # (×0,9175 jusque-là) : la moyenne pondérée des coefficients, exactement.
    from budget_simulator.constants import MULT_BAISSE_IMPOTS, MULT_INVESTISSEMENT
    expected = (0.6 / 0.8) * MULT_INVESTISSEMENT + (0.2 / 0.8) * MULT_BAISSE_IMPOTS
    assert abs(multiplier - expected) < 1e-9, f"Expected {expected:.2f}, got {multiplier:.2f}"

def test_calculate_growth_austerity(simulator):
    economic_state = {
        'output_gap': -0.015,
        'unemployment_gap': 0.001,
        'effort_budgetaire': 0.034,
        'part_investissement': 0.0,
        'debt_ratio': 1.156,
        'unemployment': 0.076,
        'deficit_ratio': -0.054
    }
    # v0.6.7 : l'impulsion se lit levier par levier dans les impacts de t−1
    # (plus de repli sur `part_depenses` sans levier) — 3,4 % du PIB, dont 61 %
    # de coupe de dépenses générique et 39 % de hausse d'impôts.
    simulator.pib_nominal = 3000.0
    simulator._last_impacts = {
        'collectivites': {'depenses': -0.61 * 0.034 * 3000, 'recettes': 0.0},
        'tva_rate': {'depenses': 0.0, 'recettes': 0.39 * 0.034 * 3000},
    }
    growth = simulator.calculate_growth(year=1, economic_state=economic_state)
    # potentiel + traînée de dette + multiplicateurs (dette > 110 % : ×0,95).
    # Lot 1 (15/11/2026) : la cicatrice d'austérité (−0,10 × (effort − 3 %),
    # ici −0,04 point) est RETIRÉE (tests/test_cicatrice_retiree.py) ; l'effort
    # de 3,4 % du PIB n'agit plus que par les impulsions.
    # v0.6.7 B3 : la traînée de dette est DANS le potentiel total (offre), et la
    # croissance corrige 20 % de l'output gap de t−1 (rappel, +0,2 × 1,5 %).
    # Re-déclaré le 24/11/2026 (décisions du mainteneur du 23/11/2026) : traînée de dette
    # retirée (7dd4976), le potentiel total ne lit plus la dette (tendanciel seul ici, sans
    # offre) ; facteurs de conjoncture retirés (e4b8921), plus de ×(1 + 0,15 × 0,25) dans la
    # zone de transition du régime de récession.
    pot = simulator.croissance_potentielle_totale()
    assert pot == simulator.base_params['croissance_potentielle']
    from budget_simulator.constants import MULT_COUPE_DEPENSES, MULT_HAUSSE_IMPOTS
    keynes = -0.95 * (MULT_COUPE_DEPENSES * 0.61 + MULT_HAUSSE_IMPOTS * 0.39) * 0.034 * 0.90
    expected = pot + 0.2 * 0.015 + keynes
    assert abs(growth - expected) < 1e-12, f"{growth:.6f} vs {expected:.6f}"
    assert any("[IMPULSION]" in s and "consolidation" in s for s in simulator.debug_logs), \
        "Log consolidation manquant"

def test_calculate_revenues(simulator):
    growth = 0.01
    inflation = 0.01
    gdp = 2994
    year = 1
    revenues = simulator.calculate_revenues(gdp, growth, inflation, year)
    # Refonte 2026-06 : élasticité unitaire (ELASTICITE_PO_PIB=1.0, HCFP) sur la
    # croissance nominale COMPOSÉE contemporaine ; plus de plancher Y1 ni d'érosion.
    # revenues = 1545 * (1 + ((1.01*1.01)-1) * 1.0) = 1545 * 1.0201 = 1576.05
    expected = 1545 * (1 + ((1 + growth) * (1 + inflation) - 1) * 1.0)
    assert abs(revenues - expected) < 0.1

def test_validate_year():
    validator = EconomicValidator()
    year_data = {
        'Recettes/PIB %': 50,
        'Dépenses/PIB %': 60,
        'Dette/PIB %': 160,
        'Gini': 0.41,
        'Inflation %': 5,
        'Output_Gap %': 4,
        'Taux_Intérêt %': 4
    }
    violations = validator.validate_year(year_data)
    assert "ALERTE: Dette/PIB 160.0% > soutenabilité 140%" in violations

# Test pour _apply_fonction_publique (effectifs + point d'indice)
def test_apply_fonction_publique(simulator):
    measure = {'id': 'fonction_publique', 'type': 'fonction', 'cible': 'depenses'}
    params = {'effectifs': -30000, 'point_indice': -1.0}
    year = 2032  # v0.6.7 : cible d'effectifs atteinte en 2032 (rampe 2027-2032)
    gdp = 2994
    inflation = 0.01
    unemployment = 0.076
    delta_spending, delta_revenue, impacts = simulator._apply_fonction_publique(measure, params, year, gdp, inflation, unemployment)
    # Calcul attendu :
    # effectifs: -30000 * 60000 / 1e9 = -1.8 Md€
    # point_indice: (-1.0 / 100) * 330 = -3.3 Md€
    # Total = -5.1 Md€
    expected_spending = (-30000 * 60000 / 1e9) + (-1.0 / 100) * 330
    assert abs(delta_spending - expected_spending) < 0.1, f"Expected {expected_spending:.1f} Md€, got {delta_spending:.1f}"
    assert delta_revenue == 0
    assert 'depenses' in impacts
    assert any("FP" in s for s in simulator.debug_logs), "Log FP manquant"

# Test pour calculate_inflation (Phillips ANCRÉE, valeur exacte)
def test_calculate_inflation(simulator):
    economic_state = {
        'output_gap': -0.015,
        'unemployment_gap': 0.001,
        'effort_budgetaire': -0.007,  # Expansion légère
        'tva_impact': 0.0071  # TVA +0.71% / PIB
    }
    simulator.inflation_precedente = 0.01  # Inflation précédente 1.0%
    inflation = simulator.calculate_inflation(year=2, economic_state=economic_state)
    # Calcul exact (engine/inflation.py, forme ANCRÉE (1−ρ)·(π* + κ·gap) + ρ·π_{t−1},
    # pass-through TVA gaté year==2 — impacts t−1 — puis borne [−0,3 % ; 3 %]) :
    #   courbe     = (1−ρ)·(π* + κ·(−0,015)) + ρ·0,01
    #   + TVA (y2) = τ(+) × 0,0071, τ lu dans engine/rdb.py (repercussion)
    # RE-DÉCLARÉ le 23/11/2026 (arbitrage du mainteneur du 18/11/2026 : pente
    # 0,20 -> 0,33, Trésor-Éco n° 233) : la valeur attendue se calcule depuis les
    # constantes du moteur (PHILLIPS_PENTE_MT, INFLATION_STRUCTURELLE, inertie),
    # plus jamais un littéral ; tolérance 1e-12 au lieu de 0,001 (qui avait laissé
    # passer le terme d'effort retiré au lot 1 : +0,00056 encore écrit ici).
    # RE-DÉCLARÉ le 23/11/2026 (vague du moteur ; décision du 18/11/2026, arbitrage
    # du mainteneur) : le passage de la TVA suit la règle du pouvoir d'achat
    # (engine/rdb.py, 1,0 à la hausse) sans plafond, au lieu de min(0,3 × 0,0071 ;
    # 0,002).
    from budget_simulator.constants import INFLATION_STRUCTURELLE, PHILLIPS_PENTE_MT
    from budget_simulator.engine.rdb import repercussion
    rho = simulator.economic_coeffs['inflation_inertia']
    courbe = (1 - rho) * (INFLATION_STRUCTURELLE + PHILLIPS_PENTE_MT * -0.015) + rho * 0.01
    expected = min(max(courbe + repercussion(0.0071) * 0.0071, -0.003), 0.030)
    assert -0.003 < expected < 0.030  # hors des bornes : le test ne verrait plus la courbe
    assert abs(inflation - expected) < 1e-12, f"Expected {expected:.7f}, got {inflation:.7f}"

# Test pour validate_trajectory (basé sur Status Quo : croissance moyenne 0.8%, dette 161%, Okun 10/10)
def test_validate_trajectory():
    import pandas as pd
    validator = EconomicValidator()
    # DataFrame mocké avec dette>160% pour déclencher CRITIQUE et valid=False
    df = pd.DataFrame({
        'Année': [2025] + [2025 + i for i in range(1, 11)],
        'Croissance %': [0.7] + [0.8] * 10,  # Moyenne 0.8%
        'Dette/PIB %': [115.6] + [115.6 + 4.63 * i for i in range(1, 11)],  # Fin 161.9% (>160% CRITIQUE)
        'Déficit/PIB %': [-5.11] + [-5.1 - 0.22 * i for i in range(1, 11)],  # Fin -7.30% (déficit élevé)
        'Recettes/PIB %': [51.6] + [51.6 - 0.02 * i for i in range(1, 11)],  # ~49.6%
        'Dépenses/PIB %': [56.7] + [56.7 + 0.02 * i for i in range(1, 11)],  # ~56.9%
        'Chômage %': [7.6] * 11  # Constant pour Okun cohérent
    })
    report = validator.validate_trajectory(df)
    # v0.6.7 : `valid` ne juge plus la dette (porté par `critical`) ; il dit
    # si le résultat se lit tel quel — posé par l'orchestrateur, pas ici.
    assert report['valid'] is True
    assert "Croissance moyenne: 0.8%" in report['tests'][0]
    assert "Dette: 115.6% → 161.9%" in report['tests'][1]  # Match arrondi .1f
    assert "Test Okun: 10/10 années cohérentes" in report['tests']  # Okun dans la liste
    assert "CRITIQUE: Dette 2035 insoutenable: 161.9%" in report['critical']
    assert "Dette 162% nécessite excédent primaire >1% pour stabiliser" in report['warnings']  # 161.9 arrondi

# Test pour calculate_unemployment (basé sur Status Quo Y1 : 7.6% → 7.34%)
def test_calculate_unemployment(simulator):
    growth = 0.011  # Croissance Y1 Status Quo
    unemployment_prev = 0.076  # 7.6%
    year = 1
    unemployment = simulator.calculate_unemployment(growth, unemployment_prev, year)
    # Calcul attendu : delta_u = -0.35 * (0.011 - 0.01) + convergence vers NAIRU 7.5%
    delta_u = -0.35 * (0.011 - 0.01)
    expected = 0.94 * 0.076 + 0.06 * 0.075 + delta_u
    assert abs(unemployment - expected) < 0.001, f"Expected ~0.0734, got {unemployment:.4f}"

# Test pour calculate_interest_rate (basé sur Status Quo Y1 : taux=1.91% pour dette=115.6%)
def test_calculate_interest_rate(simulator):
    debt_ratio = 1.156  # 115.6%
    year = 1
    effort_budgetaire = 0  # Status Quo
    rate = simulator.calculate_interest_rate(debt_ratio, year, effort_budgetaire)
    # Taux d'ancrage AFT (ancre + écart = 3,64 % au 31/10/2026 @ 117,6 % ; 3,47 % au
    # calage d'août 2026), pente 3 pb/pt au-delà de 90 % : 3,64 − 3 × (117,6 − 115,6) pb
    # = 3,58 %. Écrit sur la SOMME, seule mesurée : le partage ancre/écart n'y entre pas.
    # RE-DÉCLARÉ le 23/11/2026 : calculé depuis les constantes du moteur (ancre +
    # écart d'ancrage − pente × points sous le ratio d'ancrage), plus
    # jamais un littéral ; le chiffre AFT n'a qu'une copie dans les tests
    # (test_taux_reference_aft.py). Le 24/11/2026, la pente de 90-120 %
    # (SPREAD_PENTE_90_120) devient la pente unique au-delà de 90 %
    # (SPREAD_PENTE_AU_DELA_90, même valeur) : valeur attendue inchangée.
    from budget_simulator import constants as C
    expected = (C.ANCRE_TAUX_ZONE_EURO + C.SPREAD_ANCRAGE
                - C.SPREAD_PENTE_AU_DELA_90 * (C.SPREAD_ANCRAGE_DETTE - debt_ratio) * 100)
    assert 0.9 < debt_ratio < C.SPREAD_ANCRAGE_DETTE  # segment au-delà de 90 %, linéaire
    assert abs(rate - expected) < 1e-12, f"Expected {expected:.6f}, got {rate:.6f}"

# Test pour calculate_growth en consolidation sévère (debt drag activé ; cicatrice retirée au lot 1)
def test_calculate_growth_significant_recession(simulator):
    # Recalibré : multiplicateurs moins négatifs (-0.56 base vs ancien -0.92) et effort
    # plafonné à 2% PIB → la branche stricte "Récession profonde < -0.025" n'est plus
    # déclenchable avec ces seuils (couvert par test_calculate_growth_zlb au year>3).
    # Ce test couvre la consolidation sévère significative : debt drag + croissance
    # nettement négative (delta -2.5pt vs potentiel +0.01). Lot 1 (15/11/2026) : la
    # cicatrice d'austérité est RETIRÉE ; l'assertion sur son journal l'est avec elle,
    # remplacée par son absence (la consolidation de 8 % du PIB l'aurait déclenchée).
    economic_state = {
        'output_gap': -0.05,  # < -0.02 → déclenche recession adjustment
        'unemployment_gap': -0.01,  # Négatif → contribution -0.004
        'effort_budgetaire': 0.08,  # Consolidation forte (capped 2%)
        'part_investissement': 0.0,
        'debt_ratio': 2.0,  # Très élevé → fort debt drag
        'unemployment': 0.08,  # < 0.09 → pas de stabilisateur chômage
        'deficit_ratio': -0.03  # > -0.04 → pas de stabilisateur déficit
    }
    # v0.6.7 : impulsion lue levier par levier (8 % du PIB, 30 % dépenses) ;
    # plus de plafond à 2 % du PIB — le coût d'une consolidation brutale
    # n'est plus tronqué (cf. engine/growth.py, _stocker_impulsions).
    simulator.pib_nominal = 3000.0
    simulator._last_impacts = {
        'collectivites': {'depenses': -0.3 * 0.08 * 3000, 'recettes': 0.0},
        'tva_rate': {'depenses': 0.0, 'recettes': 0.7 * 0.08 * 3000},
    }
    # v0.6.7 : plus de bruit tiré (l'ancien patch à −1 pt n'a plus d'objet) ;
    # mesuré −3,5 %, le plancher du clip de croissance.
    autre = _jumeau(simulator)
    growth = simulator.calculate_growth(year=1, economic_state=economic_state)

    # Note 2026-05-07 : après triple-audit DG Trésor / COR / Bozio-Wasmer (commit c510c22),
    # la calibration produit des chocs plus modérés. Avec ces params, growth ≈ -0.018
    # (au lieu de < -0.025 avant audit). Le seuil "Récession profonde" (< -0.025) reste
    # activable avec des conditions plus extrêmes (couvert par test_calculate_growth_zlb).
    # Seuil -0.015 : conservateur vs valeur observée (-0.018), au-delà du potentiel (+0.01) =
    # delta de 2.5pt minimum vs baseline → exclut une régression où les chocs disparaissent.
    assert growth < -0.015, f"Récession significative attendue, got {growth:.4f}"
    # Re-déclaré le 24/11/2026 : traînée de dette retirée (décision du mainteneur du
    # 23/11/2026, 7dd4976) — à 200 % de dette, aucun frein de dette sur la croissance
    # (mesuré −2,79 % ici, la consolidation seule), aucun journal.
    assert not any("Debt drag" in s for s in simulator.debug_logs), \
        "Traînée de dette retirée le 23/11/2026 : aucun journal attendu"
    # À 190 % comme à 200 % de dette, même croissance au bit : au-delà de 110 %, la dette ne
    # joue plus que par le facteur « dette élevée » des multiplicateurs (× 0,95, le même).
    assert growth == autre.calculate_growth(year=1, economic_state={**economic_state, 'debt_ratio': 1.9})
    assert not any("Cicatrice" in s for s in simulator.debug_logs), \
        "Cicatrice d'austérité retirée au lot 1 : aucun journal attendu"

# Test pour validate_year avec taux au-delà du plafond de stress (source unique TAUX_PLAFOND_ABSOLU = 8 %)
def test_validate_year_high_interest():
    validator = EconomicValidator()
    year_data = {
        'Recettes/PIB %': 50,
        'Dépenses/PIB %': 60,
        'Dette/PIB %': 160,
        'Gini': 0.41,
        'Inflation %': 5,
        'Output_Gap %': 4,
        'Taux_Intérêt %': 8.5  # >5.0% plafond BCE TPI
    }
    violations = validator.validate_year(year_data)
    assert "CRITIQUE: Taux 8.5% > plafond de stress 8.0%" in violations

# Test pour simulate boucle complète (couverture de la boucle principale)
def test_simulate_full_run(default_simulator):
    """Uses default_simulator fixture (which has all base_params including croissance_2025)."""
    default_simulator.periods = 3  # Short run for speed
    results, details, report = default_simulator.simulate()
    assert len(results) == 4  # 4 années (2025-2028)
    assert results.iloc[0]['Dette/PIB %'] > 100  # Dette initiale > 100%
    assert 'valid' in report  # Report has validation result

# Test pour calculate_expenditures (Y10 Status Quo)
def test_calculate_expenditures(simulator):
    gdp = 3966  # PIB Y10 Status Quo
    inflation = 0.022
    inflation_prev = 0.020  # part indexée sur l'inflation passée (refonte 2026-06)
    unemployment = 0.0806
    year = 10
    output_gap = -0.004
    # Rythmes organiques seuls : table des trajectoires votées vidée (un pas isolé après
    # la dernière année votée lève, depense/trajectoires.py ; tests/test_depense_helpers_sans_loi.py).
    simulator._trajectoires_votees = ()
    spending = simulator.calculate_expenditures(gdp, inflation, inflation_prev, unemployment, year, output_gap)
    # Expenditures should be reasonable for Y10
    # Ratio dépenses/PIB calculé sur PIB courant (Fix 6), valeurs plus basses qu'avec PIB fixe
    assert 1500 < spending < 2200, f"Expected spending in 1500-2200 range, got {spending:.0f}"

# Test pour get_multiplier year>5 (no temporal decay in current version)
def test_get_multiplier_long_term(multipliers):
    economic_state = {
        'output_gap': 0.0,
        'unemployment_gap': 0.0,
        'debt_ratio': 1.0,
        'interest_rate': 0.023
    }
    composition = {'investissement': 0.4, 'recettes': 0.3, 'depenses': 0.3}
    multiplier = multipliers.get_multiplier('expansion', composition, economic_state, year=6)
    # Weighted blend: part_inv=0.4, part_transfers=max(0,0.3-0.4)=0, part_rev=0.3, total=0.7
    # base = (0.4/0.7)*1.2 + (0/0.7)*0.50 + (0.3/0.7)*0.35 = 0.6857 + 0 + 0.15 = 0.8357
    # No conjunctural adjustment (output_gap=0, unemployment_gap=0)
    # No Ricardo-Barro (debt < 1.10)
    from budget_simulator.constants import MULT_BAISSE_IMPOTS, MULT_INVESTISSEMENT
    expected = (0.4/0.7)*MULT_INVESTISSEMENT + (0.3/0.7)*MULT_BAISSE_IMPOTS
    assert abs(multiplier - expected) < 0.01, f"Expected {expected:.2f}, got {multiplier:.2f}"

# Test pour apply_measures (somme impacts plafonnés 10% PIB)
def test_apply_measures(simulator):
    year = 2026
    spending_base = 1643.7
    revenues_base = 1554.4
    gdp = 3068.3
    inflation = 0.016
    unemployment = 0.0734
    # Mock mesures pour total impact >10% PIB (plafonné)
    simulator.mesures = {'tva_rate': {'taux': 0.25}, 'retraites': {'age_depart': 65}}  # Impacts forts
    spending, revenues, impacts = simulator.apply_measures(year, spending_base, revenues_base, gdp, inflation, unemployment)
    total_impact = abs(spending - spending_base) + abs(revenues - revenues_base)
    assert total_impact <= 0.10 * gdp  # Plafonné à 10% PIB
    assert len(impacts) >= 1  # Au moins une mesure appliquée

# Tests pour update_potential_growth — splittés en 2 cas indépendants pour éviter l'état
# partagé entre l'effet d'offre et l'hystérèse négative.
# Note 2026-05-07 : API refactorée. Le boost ne modifie plus base_params['croissance_potentielle']
# (clampé [0.007, 0.012]) mais s'accumule dans _potential_growth_bonus via le dict SUPPLY_EFFECTS
# qui scrute self.mesures (et non self._last_impacts comme avant). Sources : Bom & Ligthart (2014),
# Blanchard & Summers (1986).
def test_update_potential_growth_supply_bonus(simulator):
    """Effet d'offre supply-side : investissement structurel +10 Md€ → bonus +0.20pt après délai 3 ans.

    SUPPLY_EFFECTS['transition_invest'] : delay=3 ans, coeff=0.0020 (Bom & Ligthart 2014).
    """
    simulator.mesures = {'transition_ecologique': {'investissement': 10}}

    # T+1, T+2 : pas encore de bonus (years_active < delay=3)
    simulator.update_potential_growth(growth=0.015, year=1)
    simulator.update_potential_growth(growth=0.015, year=2)
    assert simulator._potential_growth_bonus == 0.0, \
        f"Pas de bonus avant délai 3 ans, got {simulator._potential_growth_bonus}"

    # T+3 : years_active = 3 = delay → bonus s'active
    simulator.update_potential_growth(growth=0.015, year=3)
    assert simulator._potential_growth_bonus > 0.0001, \
        f"Bonus offre activé à T+delay, got {simulator._potential_growth_bonus}"
    assert simulator._potential_growth_bonus <= 0.002, \
        f"Cap +0.20pt respecté, got {simulator._potential_growth_bonus}"
    assert any("Effet d'offre potentiel" in s for s in simulator.debug_logs), \
        "Log bonus offre présent"


def test_update_potential_growth_hysteresis_negative(simulator):
    """Hystérèse négative : récession profonde déprécie le potentiel (Blanchard-Summers 1986).

    Test isolé pour ne pas mélanger avec le bonus supply (qui accumule dans _supply_years).

    Re-déclaré le 24/11/2026 : depuis le potentiel de la prévision année par année
    (décision du mainteneur du 23/11/2026, 5688698), la clôture de 2026 donne aussi au
    tendanciel la marche vers 2027 (+0,1 point) : il peut monter malgré l'hystérèse. La
    dépréciation se lit donc contre la MÊME clôture sans récession (croissance égale au
    potentiel), qui reçoit la même marche.
    """
    temoin = _jumeau(simulator)
    temoin.update_potential_growth(growth=temoin.croissance_potentielle_totale(), year=1)
    simulator.update_potential_growth(growth=-0.025, year=1)
    assert simulator.base_params['croissance_potentielle'] < temoin.base_params['croissance_potentielle'], \
        "Hystérèse négative appliquée (croissance < -0.020)"
    assert any("Hystérèse négative" in s for s in simulator.debug_logs), \
        "Log hystérèse négative présent"

def test_update_potential_growth_exception_is_observable(simulator, caplog):
    """Garde supply-side : si une exception survient (inatteignable en run
    normal — re-analyse adverse 2026-05-16 — mais possible sur futur
    refactor), la dégradation doit être OBSERVABLE, pas muette.

    Vérifie le contrat d'instrumentation (point 2 du déclassement) :
    - dégradation gracieuse : pas de crash, bonus neutralisé à 0.0
    - observable : logger.error émis avec exc_info (auto-capté Sentry via
      LoggingIntegration), + log debug conservé
    """
    # Injecte une exception dans la 1ère opération du bloc try supply-side.
    def _boom():
        raise RuntimeError("supply-side défaillant (injection test)")
    simulator._get_default_values = _boom

    with caplog.at_level(logging.ERROR, logger="budget_simulator.engine.growth"):
        # Ne doit pas lever : dégradation gracieuse
        simulator.update_potential_growth(growth=0.015, year=4)

    # Bonus neutralisé (dégradation sûre)
    assert simulator._potential_growth_bonus == 0.0, \
        f"Bonus neutralisé sur exception, got {simulator._potential_growth_bonus}"

    # Observable via logger.error + exc_info (donc capté par Sentry LoggingIntegration)
    error_records = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert error_records, "logger.error émis (non silencieux) sur exception supply-side"
    rec = error_records[0]
    assert "supply-side bonus désactivé" in rec.getMessage()
    assert rec.exc_info is not None, "exc_info présent → stacktrace capturée par Sentry"

    # Log debug conservé (traçabilité existante préservée)
    assert any("ERREUR supply-side" in s for s in simulator.debug_logs), \
        "Log debug existant conservé"


def test_calculate_growth_no_synergy_bonus(simulator):
    """Vérifie que le bonus synergie a bien été supprimé (double-comptage avec Alesina & Ardagna)."""
    economic_state = {
        'output_gap': -0.015,
        'unemployment_gap': 0.001,
        'effort_budgetaire': 0.02,
        'part_investissement': 0.2,
        'debt_ratio': 1.1,
        'unemployment': 0.08,
        'deficit_ratio': -0.03
    }
    simulator._last_impacts = {
        'retraites': {'depenses': -20},
        'education': {'depenses': 20}
    }
    growth = simulator.calculate_growth(year=3, economic_state=economic_state)
    # Le bonus synergie NE DOIT PAS apparaître
    assert not any("Synergie" in s for s in simulator.debug_logs), "Bonus synergie devrait être supprimé"

def test_calculate_growth_zlb(simulator):
    economic_state = {
        'output_gap': -0.03,  # Récession profonde
        'unemployment_gap': 0.02,
        'effort_budgetaire': -0.01,  # Expansion
        'part_investissement': 0.4,
        'debt_ratio': 1.0,
        'unemployment': 0.091,  # > 0.09 pour stabilisateur
        'deficit_ratio': -0.04,
        'interest_rate': 0.01  # < 0.02 pour ZLB
    }
    # v0.6.7 : impulsion lue levier par levier — expansion de 1 % du PIB,
    # 40 % d'investissement (éducation), 60 % de baisse d'impôts.
    simulator.pib_nominal = 3000.0
    simulator._last_impacts = {
        'education': {'depenses': 0.4 * 0.01 * 3000, 'recettes': 0.0},
        'impot_revenu': {'depenses': 0.0, 'recettes': -0.6 * 0.01 * 3000},
    }
    growth = simulator.calculate_growth(year=1, economic_state=economic_state)
    # v0.6.7, forme fermée : potentiel − traînée de dette + flux par flux
    # (récession ×1,15, ZLB ×1,3) ; pas d'éviction (retirée au lot 1 ; elle ne jouait
    # pas non plus ici : dette = 100 %, seuil strict).
    from budget_simulator.constants import MULT_BAISSE_IMPOTS, MULT_INVESTISSEMENT
    # Lot 6 (release de paramètres) : premier terme du profil d'investissement lu dans le moteur (0,45
    # jusque-là, calé depuis sur le tableau du FMI) au lieu d'être recopié.
    p_inv0 = simulator.DECAY_PROFILE_INVEST[0]
    # Re-déclaré le 24/11/2026 : facteurs de conjoncture retirés (décision du mainteneur du
    # 23/11/2026, e4b8921) — plus de ×1,15 de récession ; reste la borne zéro des taux (×1,3).
    keynes = 1.3 * (MULT_INVESTISSEMENT * 0.004 * p_inv0 + MULT_BAISSE_IMPOTS * 0.006 * 0.90)
    # v0.6.7 B3 : traînée de dette dans le potentiel total (retirée le 23/11/2026, 7dd4976),
    # rappel +0,2 × 3 %.
    exact = simulator.croissance_potentielle_totale() + 0.2 * 0.03 + keynes
    assert abs(growth - exact) < 1e-12, f"{growth:.6f} vs {exact:.6f}"
    # Historique (weighted blend v0.6.6, conservé pour lecture) :
    # Base: 0.01
    # Chômage: 0.4 * 0.02 = 0.008
    # Debt drag: -0.008 * (1.0 - 0.9) = -0.0008
    # Multiplicateur blend: part_inv=0.4, part_transfers=0, part_rev=0.7, total=1.1
    #   base = (0.4/1.1)*1.0 + (0.7/1.1)*0.35 = 0.5864
    #   recession (*1.15) = 0.6744, ZLB (*1.3) = 0.8767
    #   effect = 0.8767 * 0.01 * 0.9 = 0.00789
    # v0.6.0 : stabilisateurs en escalier SUPPRIMÉS (jouaient sur la croissance,
    # erreur de nature — cf. tests/test_asymetries_v060.py).
    # Crowding-out (effort < 0, debt_ratio >= 1.0) — retiré au lot 1 (15/11/2026) :
    #   intensity = 0.002 + (1-0.4)*0.006 = 0.0056, effect = 0.0056*(-0.01) = -0.000056
    # Total ≈ 0.01 + 0.008 - 0.0008 + 0.00789 - 0.000056 ≈ 0.0250 (≈ clip 0.025)
    # (v0.6.7 : le mélange ci-dessus est remplacé par la somme flux par flux.)

def test_apply_measures_invalid_input(simulator):
    """Release E (chantier W1, contrat § 5.1) : un levier inconnu est refusé ou
    retiré par la porte d'ENTRÉE de simulate() (tests/test_release_e_w1.py,
    W1-1 à W1-4) ; atteindre apply_measures avec lui (porte contournée, comme
    ici) est un défaut du moteur : RuntimeError, et non plus un `continue`
    silencieux qui rendait le statu quo."""
    simulator.mesures = {'invalid_measure': {'param': 'invalid'}}  # Mesure inconnue
    with pytest.raises(RuntimeError, match='invalid_measure'):
        simulator.apply_measures(2026, 1698, 1545, 2994, 0.01, 0.076)

def test_calculate_revenues_laffer(simulator):
    gdp = 2994
    growth = 0.02
    inflation = 0.02
    year = 1
    simulator.recettes_precedentes = 2000  # Ratio > 65% PIB
    revenues = simulator.calculate_revenues(gdp, growth, inflation, year)
    expected = gdp * 0.65  # Plafond Laffer
    assert abs(revenues - expected) < 0.1, f"Expected ~{expected:.1f}, got {revenues:.1f}"
    assert any("Y1: PLAFOND Laffer 65% PIB" in s for s in simulator.debug_logs), "Log Laffer manquant"

def test_calculate_interest_rate_explosive(simulator):
    debt_ratio = 1.80  # dette très élevée
    year = 6  # > 5 : plus aucun effet de l'année
    effort_budgetaire = -0.02  # Expansion risquée
    rate = simulator.calculate_interest_rate(debt_ratio, year, effort_budgetaire)
    # RE-DÉCLARÉ le 24/11/2026 (décision du mainteneur : 3 pb par point de dette au-delà
    # de 90 %, à tout niveau, au lieu de 5,5 entre 120 et 150 % et 8 au-delà). Jusque-là : spread(180)
    # = 254,2 + 8 × 30 pb, + pénalité plafonnée +60 pb → 8,19 % → plafond 8,0 %, et un
    # journal « SPIRALE DETTE » (branche d'extrapolation au-delà de 150 %, retirée).
    # Désormais : point d'ancrage AFT + 3 pb × (180 − 117,6) + pénalité plafonnée
    # (20 pb × 2 × 1,9 = 76 pb → 60 pb) = 3,64 + 1,872 + 0,60 = 6,112 %, sous le plafond.
    # Plus de remise BCE (critère TPI), plus de terme calendaire year>5.
    from budget_simulator import constants as C
    expected = (C.ANCRE_TAUX_ZONE_EURO + C.SPREAD_ANCRAGE
                + C.SPREAD_PENTE_AU_DELA_90 * (debt_ratio - C.SPREAD_ANCRAGE_DETTE) * 100
                + C.PRIME_TAUX_CAP_MALUS)
    assert abs(rate - expected) < 1e-12, f"Expected {expected:.6f}, got {rate:.6f}"
    assert rate < C.TAUX_PLAFOND_ABSOLU
    assert any("Prime d'effort +0.60 pt" in s for s in simulator.debug_logs), "Journal de la pénalité plafonnée manquant"
    assert not any("SPIRALE DETTE" in s for s in simulator.debug_logs), "Branche d'extrapolation retirée le 24/11/2026"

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

def test_validate_year_output_gap_excessif():
    validator = EconomicValidator()
    year_data = {
        'Recettes/PIB %': 50,
        'Dépenses/PIB %': 60,
        'Dette/PIB %': 160,
        'Gini': 0.29,
        'Inflation %': 5,
        'Output_Gap %': 4.0,  # > 3%
        'Taux_Intérêt %': 4
    }
    violations = validator.validate_year(year_data)
    assert any("Output gap 4.0% excessif" in v for v in violations), "Log output gap excessif manquant"

def test_apply_education(simulator):
    measure = {
        'id': 'education',
        'type': 'fonction',
        'cible': 'mixte'
    }
    params = {'budget': 80, 'enseignants': 10000, 'salaires': 5}
    year = 2026
    gdp = 2994
    inflation = 0.01
    unemployment = 0.076
    delta_spending, delta_revenue, impacts = simulator._apply_education(measure, params, year, gdp, inflation, unemployment)
    # Base budget is 65 (PLF 2025), not 70
    # delta_spending = (80 - 65) + 10000 × coût d'un poste + 5 % de la masse des enseignants. Règle unique de la paie
    # publique (17/11/2026) : coût d'un poste et masse lus dans constants.py (source unique des hausses et des postes).
    # Les deux valeurs sont FIGÉES ici (réfutation de la mise en œuvre, mineur m1, mutation « un poste à 50 000 € ») :
    # lire les constantes seulement laisserait passer tout changement de valeur.
    #  - coût d'un poste : 65 000 € (valeur du handler de l'éducation, déplacée sans changement) ;
    #  - masse des enseignants au coût complet, CAS compris : 50 × (hors CAS + CAS) / hors CAS, titre 2 du PLF 2026,
    #    programmes 140, 141 et 139 (51 853,5 M€ hors CAS ; 23 621,1 M€ de contribution au CAS) ≈ 72,7767 Md€.
    from budget_simulator.constants import BASE_REMUNERATIONS_ENSEIGNANTS_MD_EUR, COUT_POSTE_ENSEIGNANT_EUR
    assert COUT_POSTE_ENSEIGNANT_EUR == 65000, COUT_POSTE_ENSEIGNANT_EUR
    assert abs(BASE_REMUNERATIONS_ENSEIGNANTS_MD_EUR - 72.7767) < 1e-4, BASE_REMUNERATIONS_ENSEIGNANTS_MD_EUR
    cout_postes = 10000 * 65000 / 1e9                      # 0,65 Md€
    revalorisation = 5 * 0.01 * 72.7767052161              # 3,6388 Md€
    expected_spending = (80 - 65) + cout_postes + revalorisation
    assert abs(delta_spending - expected_spending) < 1e-9, f"Expected {expected_spending:.6f} Md€, got {delta_spending:.6f}"
    # Postes d'enseignants et revalorisation : tout au canal des rémunérations publiques (service individuel).
    assert abs(impacts['menages']['remunerations_publiques'] - (cout_postes + revalorisation)) < 1e-9, impacts['menages']
    assert delta_revenue == 0, "Pas de recettes pour education"
    assert 'depenses' in impacts

def test_apply_sante(simulator):
    measure = {
        'id': 'sante',
        'type': 'fonction',
        'cible': 'depenses'
    }
    # Use actual sante parameters: effort_hopital, effort_ambu, effort_prev_org (0-100 scale)
    params = {'effort_hopital': 50, 'effort_ambu': 50, 'effort_prev_org': 50}
    year = 2026
    gdp = 2994
    inflation = 0.01
    unemployment = 0.076
    delta_spending, delta_revenue, impacts = simulator._apply_sante(measure, params, year, gdp, inflation, unemployment)
    # With effort=50% (0.5 after /100), year 2026:
    # Hopital: -13 * 0.5 * 0.20 (phasing_struct) = -1.3
    # Ambu: -10 * 0.5 * (0.70*0.20 + 0.30*0.50) = -10 * 0.5 * 0.29 = -1.45
    # Prev_org: -7 * 0.5 * (0.80*0.50 + 0.20*0.20) = -7 * 0.5 * 0.44 = -1.54
    # Total ≈ -4.29
    assert delta_spending < 0, f"Expected negative spending (savings), got {delta_spending:.1f}"
    assert delta_revenue == 0, "Pas de recettes pour sante"
    assert 'depenses' in impacts

def test_load_default_values():
    from budget_simulator import load_default_values
    defaults = load_default_values()
    assert 'tva_rate' in defaults, "tva_rate manquant"
    assert defaults['tva_rate']['taux'] == 0.20, "Taux TVA par défaut incorrect"
    assert 'retraites' in defaults, "retraites manquant"
    # Recalibré par la revue adverse du 25/08 : le défaut ne pose PLUS d'âge.
    # Depuis l'item I3 la référence est le calendrier légal (62,75 ans en
    # 2026-2027 → 64,0 en 2032), donc figer 62,75 chiffrait la suspension
    # définitive de la réforme. Le statu quo, c'est l'absence de la clé.
    assert 'age_depart' not in defaults['retraites'], \
        "le défaut ne doit poser aucun âge (statu quo = calendrier légal, cf. test_revue_adverse_v061)"
    assert defaults['retraites']['duree_cotisation'] == 42.5, "Durée cotisation par défaut incorrecte"

def test_load_measure_config(simulator):
    registry = simulator._load_measure_config()
    assert 'tva_rate' in registry, "tva_rate manquant"
    assert registry['tva_rate']['parametres']['taux']['valeur_defaut'] == 0.20, "Valeur défaut TVA incorrecte"
    assert len(registry) >= 19, "Nombre de mesures insuffisant"  # Ajusté à 19

def test_validate_initial_consistency(simulator):
    simulator._validate_initial_consistency()
    # Check that consistency validation ran (either coherent or with known inconsistencies)
    consistency_ran = any("Configuration cohérente" in s or "INCOHÉRENCES" in s for s in simulator.debug_logs)
    assert consistency_ran, "Validation de cohérence non exécutée"
