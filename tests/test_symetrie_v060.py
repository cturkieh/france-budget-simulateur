"""
Tests-propriétés v0.6.0 — symétrie des multiplicateurs (audit externe, constat 2).

La littérature ne modélise AUCUNE asymétrie par le signe d'une mesure : Gechert
(2015, méta-analyse 104 études) et Gechert & Rannenberg (2018) posent la
linéarité « in scale and sign » ; le modèle officiel français Mésange
(Insee/DG Trésor 2017) : multiplicateurs « identiques » à la hausse et à la
baisse ; le seul résultat d'asymétrie de rang A (Barnichon et al. 2022,
REStud) va dans le sens OPPOSÉ au moteur v0.5.1 (coupes PLUS coûteuses).
v0.5.1 : coupe d'investissement −0,35 vs hausse +1,14 — pas un coefficient,
une ABSENCE de canal investissement dans la branche consolidation.

v0.6.0 :
- canal « coupe d'investissement » = −1,2 base (symétrique de +1,2), exempté
  de l'atténuation confiance (Alesina-Favero-Giavazzi 2019 : « almost no
  austerity plans where the main component is a cut in public investment » —
  leur résultat d'atténuation ne couvre pas ce cas ; le FMI WEO oct. 2010
  place au contraire ces coupes au haut de l'échelle de coût) — atténuation
  retirée de TOUTES les coupes en v0.6.7 (cf. test ci-dessous) ;
- générique consolidation-dépense relevé −0,40 → −0,60 (bas de fourchette
  Ramey 2019 « 0,6 to 1 » ; Gechert & Rannenberg 0,4-0,7 ; OFCE PB146 1,0) ;
- la seule non-linéarité conservée est le RÉGIME (récession ×1,15).
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from budget_simulator.simulator import BudgetSimulatorV45


@pytest.fixture(scope='module')
def sim():
    return BudgetSimulatorV45()


ETAT_NEUTRE = {
    'output_gap': 0.0, 'unemployment_gap': 0.0,
    'debt_ratio': 1.15, 'interest_rate': 0.034,
}
COMPO_INVEST = {'depenses': 1.0, 'recettes': 0.0, 'investissement': 1.0}
COMPO_DEPENSE = {'depenses': 1.0, 'recettes': 0.0, 'investissement': 0.0}


def test_symetrie_canal_investissement(sim):
    """Pompe à PIB interdite : couper 1 € d'investissement public coûte autant
    de PIB que l'ajouter en rapporte (même année, même état économique)."""
    hausse = sim.multipliers.get_multiplier('expansion', COMPO_INVEST, ETAT_NEUTRE, 3, 'education')
    coupe = sim.multipliers.get_multiplier('consolidation', COMPO_INVEST, ETAT_NEUTRE, 3, 'education')
    assert coupe == pytest.approx(-hausse, abs=1e-9)
    from budget_simulator.constants import MULT_INVESTISSEMENT
    assert hausse == pytest.approx(MULT_INVESTISSEMENT * 0.95, abs=1e-9)  # high_debt s'applique aux deux


@pytest.mark.parametrize('annee', [1, 2, 3, 9])
def test_generique_consolidation_sans_attenuation_confiance(sim, annee):
    """Coupe de dépense NON-investissement : MULT_COUPE_DEPENSES × high_debt 0,95,
    la même à toute année. v0.6.7 : l'atténuation « confiance » (÷1,10 dès l'an 2,
    AFG 2019) est RETIRÉE — elle frappait 100 % des coupes génériques, donc la
    calibration sur l'effectif (cible 0,8) l'absorbait par construction, et elle
    affichait un effet de composition que la table par famille contredit (coupe
    0,8 > hausse d'impôts 0,65, Gechert 2015)."""
    coupe = sim.multipliers.get_multiplier('consolidation', COMPO_DEPENSE, ETAT_NEUTRE, annee, 'aide_sociale')
    from budget_simulator.constants import MULT_COUPE_DEPENSES
    assert coupe == pytest.approx(-MULT_COUPE_DEPENSES * 0.95, abs=1e-9)
    assert 'confidence' not in sim.multipliers.adjustments


def test_consolidation_mixte_sans_attenuation(sim):
    """Une consolidation mixte investissement / générique est la moyenne pondérée
    des deux coefficients, sans facteur de composition."""
    compo_mixte = {'depenses': 1.0, 'recettes': 0.0, 'investissement': 0.5}
    mixte = sim.multipliers.get_multiplier('consolidation', compo_mixte, ETAT_NEUTRE, 3, 'mix')
    from budget_simulator.constants import MULT_COUPE_DEPENSES, MULT_INVESTISSEMENT
    attendu = (0.5 * -MULT_INVESTISSEMENT + 0.5 * -MULT_COUPE_DEPENSES) * 0.95
    assert mixte == pytest.approx(attendu, abs=1e-9)


def test_regime_recession_amplifie_les_deux_sens(sim):
    """La modulation par le régime (seule non-linéarité documentée, Gechert &
    Rannenberg 2018) s'applique identiquement aux hausses et aux coupes.

    Re-déclaré le 24/11/2026 : le régime de récession (× 1,15) est retiré avec
    celui de surchauffe (décision du mainteneur du 23/11/2026, e4b8921 ; garde
    de l'absence : tests/test_multiplicateurs_sans_conjoncture.py). La symétrie
    reste exigée en récession, sans amplification : hausse et coupe de même
    multiplicateur, celui de l'état neutre. Le régime qui reste, la borne zéro
    des taux (× 1,3 sous 2 % de taux), s'applique lui aussi identiquement aux
    deux sens."""
    from budget_simulator.constants import MULT_INVESTISSEMENT
    etat_recession = dict(ETAT_NEUTRE, output_gap=-0.03)
    h = sim.multipliers.get_multiplier('expansion', COMPO_INVEST, etat_recession, 3, 'education')
    c = sim.multipliers.get_multiplier('consolidation', COMPO_INVEST, etat_recession, 3, 'education')
    assert c == pytest.approx(-h, abs=1e-9)
    assert abs(h) == pytest.approx(MULT_INVESTISSEMENT * 0.95, abs=1e-9)
    assert h == sim.multipliers.get_multiplier('expansion', COMPO_INVEST, ETAT_NEUTRE, 3, 'education')
    etat_zlb = dict(etat_recession, interest_rate=0.01)
    hz = sim.multipliers.get_multiplier('expansion', COMPO_INVEST, etat_zlb, 3, 'education')
    cz = sim.multipliers.get_multiplier('consolidation', COMPO_INVEST, etat_zlb, 3, 'education')
    assert cz == pytest.approx(-hz, abs=1e-9)
    assert abs(hz) == pytest.approx(MULT_INVESTISSEMENT * 0.95 * 1.3, abs=1e-9)


# === P0-C · Effet d'offre symétrique (Bom & Ligthart 2014 : élasticité de
# fonction de production sur le STOCK — symétrique par construction ; FMI WEO
# oct. 2010 ch. 3 : couper l'investissement productif peut annuler le bénéfice
# long terme d'une consolidation ; Fieldhouse & Mertens 2025 appliquent leurs
# rendements R&D aux coupes) ===

def _poser_la_reference(s, annees=10):
    # Appel direct hors simulate() : la référence du canal recherche n'existe pas et sa lecture est une erreur
    # nommée (6a077ee, règle stricte gardée, décision de la session du 24/11/2026) ; le test pose le PIB en valeur de
    # référence qu'établirait la simulation, chemin de laboratoire à +3 % l'an depuis le PIB de 2025 du moteur.
    pib = s.base_params['pib_base']
    s._pib_reference = {s.annee_base + r: pib * 1.03 ** r for r in range(annees + 1)}
    return s


def _bonus_apres(mesures, annees=7):
    s = _poser_la_reference(BudgetSimulatorV45(periods=10, mesures=mesures))
    for y in range(1, annees + 1):
        s.update_potential_growth(0.01, y)
    return s._potential_growth_bonus


def test_offre_statu_quo_neutre():
    """Sans mesure, aucun bonus ni malus d'offre (corridor mission : la
    potentielle du statu quo ne bouge pas)."""
    assert _bonus_apres({}) == 0


def test_offre_symetrique():
    """Une coupe sous le défaut érode la croissance potentielle comme une hausse
    l'augmente. v0.5.1 : la coupe ne produisait JAMAIS de malus (garde
    `delta > 0.1` à sens unique). Lot 2 (16/11/2026, recherche en forme stock
    logarithmique) : le stock d'une coupe est exactement l'opposé de celui d'une
    hausse ; l'effet, logarithmique, pèse un peu plus pour la coupe (jusque-là,
    égalité exacte). L'égalité exacte reste vérifiée sur un canal en flux.
    Re-déclaré le 24/11/2026 (décisions du 23/11/2026) : PIB de référence posé
    (appel direct) ; depuis le délai de 6,5 ans (2223570), la dépense entre au
    stock 5 et 6 ans après : à l'année 7, le stock vaut 0,5 × 8 × (1 − δ) + 8 ;
    rapport mesuré 1,098 (stock plus petit devant le stock de base)."""
    s_hausse = _poser_la_reference(BudgetSimulatorV45(periods=10, mesures={'recherche_publique': {'budget': 18}}))
    s_coupe = _poser_la_reference(BudgetSimulatorV45(periods=10, mesures={'recherche_publique': {'budget': 2}}))
    for y in range(1, 8):
        s_hausse.update_potential_growth(0.01, y)
        s_coupe.update_potential_growth(0.01, y)
    bonus, malus = s_hausse._potential_growth_bonus, s_coupe._potential_growth_bonus
    assert bonus > 0 > malus
    assert s_coupe._supply_stock['recherche_publique'] == -s_hausse._supply_stock['recherche_publique']
    # Contribution de l'année 7 : la dérivée du logarithme est 1 / (K + A), plus forte
    # quand le stock baisse ; avec ±8 Md€ pendant sept ans, ≈ 1,5 fois avant le délai
    # de 6,5 ans, 1,098 depuis (moins de stock entré à l'année 7).
    assert 1 < -malus / bonus < 1.6
    flux_hausse = _bonus_apres({'collectivites': {'investissement': 8}})
    flux_coupe = _bonus_apres({'collectivites': {'investissement': -8}})
    assert flux_hausse > 0 and flux_coupe == pytest.approx(-flux_hausse, abs=1e-15)


def test_offre_plancher_symetrique():
    """Plancher −0,20 pt en miroir du cap +0,20 pt (bornes conventionnelles
    assumées, METHODOLOGIE § design). Lot 2 : la recherche est sortie du plafond
    (forme logarithmique) ; le plancher ne porte plus que sur les canaux en flux,
    coupés ici."""
    mesures_coupe_totale = {
        'education': {'budget': 30},
        'transition_ecologique': {'investissement': 0, 'renovation': 0},
        'collectivites': {'investissement': -10},
    }
    s = BudgetSimulatorV45(periods=10, mesures=mesures_coupe_totale)
    for y in range(1, 20):
        s.update_potential_growth(0.01, y)
    assert s._potential_growth_bonus >= -0.002 - 1e-12


def test_balayage_education_monotone_et_directionnel(monkeypatch):
    """Le balayage de l'audit (constat 2), monotone et directionnel. En EUROS :
    couper RÉDUIT la dette, dépenser l'AUGMENTE. En RATIO, depuis v0.6.7 (B3 :
    l'écart de production se referme, les effets de demande sont transitoires),
    dépenser AUGMENTE aussi la dette 2035 rapportée au PIB : sur ce curseur
    (45/65/85), la dépense d'éducation ne réduit plus la dette, même en ratio.
    Jusqu'en v0.6.6 le ratio DÉCROISSAIT (somme analytique permanente
    1,2 × Σ profil 1,98 = 2,38 : la hausse du dénominateur l'emportait).
    Portée : ce balayage et le choc de calibrage de
    test_multiplicateurs_centraux_v067.py, pas tout investissement (V2-06).

    Sondé au-delà du curseur (45 < 60, min publié) : la porte PARAM_DOMAINS
    (v0.6.7) est retirée pour que la coupe soit réellement simulée."""
    from budget_simulator.constants import PARAM_DOMAINS
    monkeypatch.delitem(PARAM_DOMAINS, 'education')
    dettes, euros = [], []
    for v in (45, 65, 85):
        df, _, _ = BudgetSimulatorV45(periods=10, mesures={'education': {'budget': v}}).simulate()
        dettes.append(df['Dette/PIB %'].iloc[-1])
        euros.append(df['Dette'].iloc[-1])
    assert dettes[0] < dettes[1] < dettes[2], f"ratio non croissant : {dettes}"
    assert euros[0] < euros[1] < euros[2], f"euros non croissants : {euros}"


def test_balayage_defense_direction():
    """Curseur NON-investissement (défense : dépense courante, coefficient de la
    coupe générique dans les deux sens depuis le lot 5 ; celui des transferts en
    hausse jusque-là) : plus de dépense = plus de dette, en ratio ET en euros."""
    df_base, _, _ = BudgetSimulatorV45(periods=10, mesures={}).simulate()
    df_def, _, _ = BudgetSimulatorV45(periods=10, mesures={'defense': {'budget': 70}}).simulate()
    assert df_def['Dette/PIB %'].iloc[-1] > df_base['Dette/PIB %'].iloc[-1] + 1.5
    assert df_def['Dette'].iloc[-1] > df_base['Dette'].iloc[-1] + 100


def test_residu_pompe_a_pib_borne(monkeypatch):
    """Séquence hausse-puis-coupe de même montant : le résidu de PIB 2035
    (différence seconde) reste borné — mesuré ~0,58 % du PIB (v0.5.1 : ~2 %).
    Un moteur dynamique à états ne peut pas être exactement nul ; le contrat
    borne la régression (revue adverse 24/08).

    Même sonde hors curseur (45) : porte PARAM_DOMAINS retirée (v0.6.7)."""
    from budget_simulator.constants import PARAM_DOMAINS
    monkeypatch.delitem(PARAM_DOMAINS, 'education')
    def pib35(mes):
        df, _, _ = BudgetSimulatorV45(periods=10, mesures=mes).simulate()
        return df['PIB'].iloc[-1]
    p0 = pib35({})
    residu = pib35({'education': {'budget': 85}}) + pib35({'education': {'budget': 45}}) - 2 * p0
    assert abs(residu) / p0 < 0.010, f"résidu de pompe {residu:+.1f} Md€ = {residu/p0*100:.2f} % PIB"
