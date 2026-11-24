"""Effet d'offre de la recherche publique en forme STOCK (lot 2 des corrections d'équations).

Jusqu'au lot 2, le bonus de croissance potentielle du canal « recherche publique » valait pente × Δ, où Δ est
l'écart du budget de l'année au défaut (Md€/an), compté seulement après cinq années consécutives d'écart. Trois
conséquences : une dépense d'une seule année n'avait aucun effet, quelle que soit sa taille ; un programme qui
commence en 2028 n'agissait pas avant 2033, après le mandat ; un surcroît de dépense qui dure n'était jamais
déprécié, alors que le stock de recherche l'est. Aucune source citée ne soutenait le délai de cinq ans :

- Fieldhouse & Mertens (Dallas Fed WP 2305, rév. 11/2024), d'où le moteur tire déjà l'élasticité (0,06 pour la
  recherche civile) : leurs « 8 à 15 ans » séparent un VOTE de crédits de l'effet significatif, et viennent
  surtout du temps que mettent les crédits à devenir dépense, puis stock. Leur équation structurelle relie la
  productivité au stock, sans délai propre (éq. (6) : Δtfp_t = ϕ Δk_t, k_t log du stock de R&D publique) ; ils
  posent ce calendrier puis le vérifient sur leurs réponses estimées (annexe E.1). C'est une hypothèse vérifiée,
  pas un délai mesuré, sur données américaines ; aucune source française n'a été trouvée.
- Khan & Luintel (2006), cités par le moteur pour les délais : des stocks retardés d'un à deux ans.

Arbitrage du mainteneur (15/11/2026) : forme stock, effet à partir de l'année qui suit la dépense, sans délai
ajouté. Contrat verrouillé ici : inventaire permanent exact, ``A_t = (1 − δ) A_{t−1} + Δ_t`` (δ = 15 %/an,
``DEPRECIATION_RD_PUBLIQUE`` : OCDE 2001 et Khan & Luintel 2006 ; 0,16 au BEA selon Fieldhouse & Mertens),
contribution posée en fin d'année et consommée l'année suivante ; effet dès l'année qui suit le début du
programme, dans les deux modes ; gain temporaire pour une dépense d'une seule année ; coupe et hausse en miroir
sur le stock. Les autres canaux (capital public, rénovation, éducation) restent dans le flux.

Forme logarithmique, sans plafond fixe (arbitrage du mainteneur du 16/11/2026, second commit du lot) : la
contribution d'un pas de stock vaut ε × [ln(K + A_t) − ln(K + A_{t−1})], la calibration à élasticité constante
que Fieldhouse & Mertens donnent pour un modèle (p. PDF 31), ε = 0,06, K = 187 Md€ (stock de départ,
``CAPITAL_RD_PUBLIC_MD_EUR``) ; elle s'ajoute hors de tout plafond (le plafond ±0,20 pt, une convention de la
v3.1 sans source, ne s'applique plus qu'à la somme des canaux en flux, dont la forme stock attend une source).
Verrouillé : forme exacte, aucun plafond fixe pour la recherche, niveau acquis
égal à ε × ln(1 + A/K) (positif après une dépense d'une seule année), rendements décroissants doux, coupe un peu
plus lourde qu'une hausse du même montant, stock de départ jamais épuisé sur le domaine du levier. Aucune donnée
du dépôt parent n'est lue.

Re-déclaré le 24/11/2026 sur les décisions du 23/11/2026, même exigence (formes exactes, à 1e-15) :
- le stock de base suit le PIB en valeur de RÉFÉRENCE (f989b3e), K_t = K_2025 × PIB_ref_t / PIB_2025, avec le stock
  et l'usure de l'Insee (14a73c4 : 133,81 Md€, 26,17 / 130,50) ; hors de simulate(), la référence n'existe pas et sa
  lecture est une erreur nommée (6a077ee, règle stricte gardée par décision de la session du 24/11/2026) : les appels
  directs de ce fichier POSENT donc leur PIB de référence, un chemin de laboratoire à +3 % l'an depuis le PIB de 2025
  du moteur, et calculent K_t eux-mêmes depuis ce chemin ;
- la productivité suit la dépense de 6,5 ans (2223570) : la dépense de l'année t entre au stock pour moitié 5 ans
  après, pour moitié 6 ans après ; plus d'effet « dès l'année qui suit ».
Les chiffres publiés de l'asymétrie (4 / 20 / 45 %, 22 % après cinq ans) sont ceux de l'ancienne règle : leur test
(test_asymetrie_publiee_dans_la_methodologie) attend la réécriture de la Documentation.
"""
import math

import pytest

from budget_simulator import constants as C
from budget_simulator.config import load_default_values
from budget_simulator.engine.growth import GrowthMixin
from budget_simulator.simulator import BudgetSimulatorV45

CLE = 'recherche_publique'
DEFAUT = load_default_values()['recherche_publique']['budget']


EPS, K0 = C.ELASTICITE_PIB_CAPITAL_RD_PUBLIC, C.CAPITAL_RD_PUBLIC_MD_EUR
# La décision du 23/11/2026, écrite en clair (le moteur la déduit de DELAI_EFFET_RD_PUBLIQUE_ANNEES = 6,5) : la
# dépense d'une année entre au stock pour moitié 5 ans après, pour moitié 6 ans après.
ENTREE = ((5, 0.5), (6, 0.5))
PREMIERE_ENTREE = min(k for k, _ in ENTREE)
# Chemin de laboratoire du PIB en valeur de référence : +3 % l'an depuis le PIB de 2025 du moteur.
CROISSANCE_REFERENCE = 0.03


def _k(rang):
    """Stock de base de l'année ``2025 + rang`` sur le chemin de laboratoire : K_2025 × PIB_ref / PIB_2025."""
    return K0 * (1 + CROISSANCE_REFERENCE) ** rang


def _poser_la_reference(sim, annees=80):
    """Pose le PIB en valeur de référence qu'établirait simulate() (appel direct hors simulation)."""
    pib = sim.base_params['pib_base']
    sim._pib_reference = {sim.annee_base + r: pib * (1 + CROISSANCE_REFERENCE) ** r for r in range(annees + 1)}
    return sim


def _niveau(stock, rang):
    return EPS * math.log1p(stock / _k(rang))


def _stocks_attendus(budgets):
    """Stock ajouté après chaque année : A_t = (1 − δ) A_{t−1} + 0,5 Δ_{t−5} + 0,5 Δ_{t−6}."""
    deltas, stock, out = [], 0.0, []
    for b in budgets:
        deltas.append(b - DEFAUT)
        i = len(deltas) - 1
        entree = sum(w * (deltas[i - k] if i >= k else 0.0) for k, w in ENTREE)
        stock = (1 - C.DEPRECIATION_RD_PUBLIQUE) * stock + entree
        out.append(stock)
    return out


def _suite_attendue(budgets):
    """Bonus attendu après chaque année (rang 1, 2, …) : ε × [ln(1 + A_t / K_t) − ln(1 + A_{t−1} / K_{t−1})]."""
    stocks = [0.0] + _stocks_attendus(budgets)
    return [_niveau(stocks[r], r) - _niveau(stocks[r - 1], r - 1) for r in range(1, len(stocks))]


def _suite_obtenue(budgets):
    """Bonus du moteur après chaque année, le budget de recherche suivant ``budgets`` (référence posée)."""
    s = _poser_la_reference(BudgetSimulatorV45(periods=10, mesures={}), annees=len(budgets) + 1)
    out = []
    for y, b in enumerate(budgets, start=1):
        s.mesures = {'recherche_publique': {'budget': b}}
        s.update_potential_growth(0.01, y)
        out.append(s._potential_growth_bonus)
    return out, s


def _offre_consommee(mesures, annee_debut=None):
    """{année: offre structurelle CONSOMMÉE par l'année} (photographie ``potentiel_de_l_annee``), pour la simulation
    demandée seulement : la simulation de référence (programme vide, ``_est_reference``) est une autre instance de la
    même classe, que l'espion de classe verrait aussi."""
    journal = []

    def espion(self):
        photo = GrowthMixin.potentiel_de_l_annee(self)
        if not self._est_reference:
            journal.append(photo.offre_structurelle)
        return photo

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(BudgetSimulatorV45, 'potentiel_de_l_annee', espion)
        df, _, _ = BudgetSimulatorV45(periods=10, mesures=mesures, annee_debut=annee_debut).simulate()
    return dict(zip((int(a) for a in df['Année']), journal))


def test_canal_recherche_en_forme_stock_au_delai_de_la_decision():
    """Forme stock, décalage d'entrée = 6,5 − 1 ans (2223570 : le stock de fin d'année t sert la productivité de
    t + 1), usure de l'Insee. Jusqu'au 23/11/2026 : aucun délai ajouté (``delay == 0``). Ancien nom :
    test_canal_recherche_en_forme_stock_sans_delai_ajoute (re-déclaré le 24/11/2026)."""
    cfg = BudgetSimulatorV45.SUPPLY_EFFECTS[CLE]
    assert cfg['forme'] == 'stock'
    assert cfg['delay'] == C.DELAI_EFFET_RD_PUBLIQUE_ANNEES - 1 == sum(k * w for k, w in ENTREE)
    assert cfg['deprec'] == C.DEPRECIATION_RD_PUBLIQUE == 26.17 / 130.50   # Insee 2025 (arbitrage du 23/11/2026)
    assert (cfg['measure_id'], cfg['param']) == ('recherche_publique', 'budget')
    # Les autres canaux restent dans le flux : leur dépréciation et leur délai, en forme stock, n'ont pas
    # de source arrêtée (METHODOLOGIE, « Limites dites »).
    autres = {k: v for k, v in BudgetSimulatorV45.SUPPLY_EFFECTS.items() if k != CLE}
    assert all(v.get('forme') != 'stock' for v in autres.values()), autres


@pytest.mark.parametrize('budgets', [
    [DEFAUT + 10] * 12,                                   # hausse soutenue
    [DEFAUT - 6] * 12,                                    # coupe soutenue
    [DEFAUT + 4, DEFAUT + 9, DEFAUT + 15, DEFAUT + 15, DEFAUT, DEFAUT, DEFAUT - 3, DEFAUT, DEFAUT, DEFAUT,
     DEFAUT, DEFAUT],
])
def test_inventaire_permanent_exact(budgets):
    """Chaque année : A_t = (1 − δ) A_{t−1} + 0,5 Δ_{t−5} + 0,5 Δ_{t−6}, bonus = contribution du pas de stock sur le
    stock de base de l'année (K_t sur le PIB de référence), à 1e-15."""
    obtenu, s = _suite_obtenue(budgets)
    assert obtenu == pytest.approx(_suite_attendue(budgets), abs=1e-15)
    assert s._supply_stock[CLE] == pytest.approx(_stocks_attendus(budgets)[-1], abs=1e-12)
    assert obtenu[:PREMIERE_ENTREE] == [0.0] * PREMIERE_ENTREE        # rien avant que la dépense entre au stock
    assert all(b != 0.0 for b in obtenu[PREMIERE_ENTREE:])


def test_une_seule_annee_donne_un_gain_temporaire():
    """Une hausse d'une seule année : rien pendant cinq ans, un gain les deux années où la dépense entre au stock
    (6 et 7 ans après la dépense, 6,5 en moyenne), puis le stock s'use (contributions négatives) et le niveau acquis
    s'efface au rythme de la dépréciation."""
    obtenu, s = _suite_obtenue([DEFAUT + 10] + [DEFAUT] * 11)
    gain = obtenu[PREMIERE_ENTREE:PREMIERE_ENTREE + len(ENTREE)]
    assert obtenu[:PREMIERE_ENTREE] == [0.0] * PREMIERE_ENTREE
    assert all(b > 0 for b in gain), obtenu
    assert all(b < 0 for b in obtenu[PREMIERE_ENTREE + len(ENTREE):]), obtenu
    d = C.DEPRECIATION_RD_PUBLIQUE
    assert s._supply_stock[CLE] == pytest.approx(((1 - d) * 5 + 5) * (1 - d) ** 5, rel=1e-12)
    assert sum(obtenu) < sum(gain)


def test_coupe_et_hausse_en_miroir_sur_le_stock():
    hausse, sh = _suite_obtenue([DEFAUT + 7] * 8)
    coupe, sc = _suite_obtenue([DEFAUT - 7] * 8)
    assert sc._supply_stock[CLE] == -sh._supply_stock[CLE] != 0
    assert hausse[:PREMIERE_ENTREE] == coupe[:PREMIERE_ENTREE] == [0.0] * PREMIERE_ENTREE
    assert all(b > 0 for b in hausse[PREMIERE_ENTREE:]) and all(b < 0 for b in coupe[PREMIERE_ENTREE:])


@pytest.mark.parametrize('annee_debut', [None, 2028], ids=['historique', 'cadre2028'])
def test_effet_6_ans_et_demi_apres_le_debut_du_programme(annee_debut):
    """Le programme commence en 2026 (historique) ou en 2028 (cadre) : rien n'est consommé jusqu'à début + 5
    incluse (la dépense entre au stock pour moitié 5 ans après, consommée l'année suivante), l'offre est positive
    chaque année ensuite jusqu'à 2035. Jusqu'au 23/11/2026 (2223570) : positive dès l'année qui suit le début.
    Ancien nom : test_effet_des_l_annee_qui_suit_le_debut_du_programme (re-déclaré le 24/11/2026)."""
    debut = annee_debut or C.POLICY_START_YEAR
    b = _offre_consommee({'recherche_publique': {'budget': DEFAUT + 10}}, annee_debut)
    assert max(b) == 2035
    assert all(v == 0.0 for a, v in b.items() if a <= debut + PREMIERE_ENTREE), b
    assert any(a > debut + PREMIERE_ENTREE for a in b), b
    assert all(v > 0 for a, v in b.items() if a > debut + PREMIERE_ENTREE), b


def test_budget_par_defaut_stock_nul():
    """Budget de recherche au défaut chaque année : écart nul, stock nul, bonus 0,0. Le droit en vigueur, qui
    garde ce budget, est couvert à part (``test_effet_offre_echelle_v0612.py``, W6-10)."""
    obtenu, s = _suite_obtenue([DEFAUT] * 10)
    assert obtenu == [0.0] * 10
    assert s._supply_stock[CLE] == 0.0


def test_deux_simulations_du_meme_objet_identiques():
    """Le stock ajouté et les écarts de dépense de chaque année sont remis à zéro entre deux simulations du
    même simulateur (``_reset_state``) : la seconde redonne la première au bit, et le stock d'après la seconde
    est celui d'une seule simulation. Sans remise à zéro, le stock de la première s'ajouterait à la seconde
    (mesuré : 4,5 points de dette 2035 d'écart entre les deux simulations de ce programme)."""
    s = BudgetSimulatorV45(periods=10, mesures={'recherche_publique': {'budget': DEFAUT + 10}})
    premiere = s.simulate()
    stock = s._supply_stock[CLE]
    seconde = s.simulate()
    assert premiere[0].equals(seconde[0]) and premiere[1].equals(seconde[1])
    assert s._supply_stock[CLE] == stock and len(s._supply_flux[CLE]) == len(premiere[0]) - 1


# --- Forme logarithmique, sans plafond fixe (second commit du lot 2) ---------------------------------

def test_forme_logarithmique_du_canal():
    cfg = BudgetSimulatorV45.SUPPLY_EFFECTS[CLE]
    assert cfg['elasticite'] == C.ELASTICITE_PIB_CAPITAL_RD_PUBLIC == 0.06
    assert cfg['stock'] == C.CAPITAL_RD_PUBLIC_MD_EUR
    assert 'pente' not in cfg


def test_aucun_plafond_fixe():
    """La recherche sort du plafond ±0,20 pt : la borne haute du levier donne, la première année où la dépense entre
    au stock (moitié de l'écart de la première année), le gain de sa forme, au-delà de 0,20 pt. Le plafond reste
    celui des seuls canaux en flux : avec une forte hausse d'investissement en plus, la part de ces canaux reste
    sous ±0,20 pt et la recherche s'y ajoute."""
    assert not hasattr(C, 'OFFRE_PENTE_RD_PUBLIQUE')
    from budget_simulator.engine._param_domain import PARAM_DOMAINS
    haut = PARAM_DOMAINS['recherche_publique']['budget'][1]
    obtenu, _ = _suite_obtenue([haut] * (PREMIERE_ENTREE + 1))
    premier = obtenu[PREMIERE_ENTREE]
    assert premier == pytest.approx(EPS * math.log1p(0.5 * (haut - DEFAUT) / _k(PREMIERE_ENTREE + 1)), abs=1e-15)
    assert premier > C.OFFRE_PLAFOND
    s = _poser_la_reference(BudgetSimulatorV45(periods=10, mesures={}))
    for y in range(1, 8):
        s.mesures = {'recherche_publique': {'budget': haut}, 'transition_ecologique': {'investissement': 50}}
        s.update_potential_growth(0.01, y)
    assert s._supply_bonus_by_key[CLE] > C.OFFRE_PLAFOND
    flux = s._potential_growth_bonus - s._supply_bonus_by_key[CLE]
    assert 0 < flux < C.OFFRE_PLAFOND
    assert flux == pytest.approx(C.OFFRE_PLAFOND * math.tanh(C.OFFRE_PENTE_CAPITAL_PUBLIC * 50 / C.OFFRE_PLAFOND),
                                 abs=1e-15)


def test_niveau_acquis_egal_a_l_elasticite_du_stock():
    """Les contributions s'additionnent sans écrêtage : le niveau acquis après n années vaut
    ε × ln(1 + A_n / K_n) (somme télescopique, K_n le stock de base de l'année n), positif après une dépense d'une
    seule année. Dans l'état du premier commit du lot 2, la saturation du pas annuel le rendait négatif."""
    budgets = [DEFAUT + 10] + [DEFAUT] * 11
    obtenu, s = _suite_obtenue(budgets)
    assert sum(obtenu) == pytest.approx(_niveau(s._supply_stock[CLE], len(budgets)), abs=1e-15)
    gain = obtenu[PREMIERE_ENTREE] + obtenu[PREMIERE_ENTREE + 1]
    assert 0 < sum(obtenu) < gain


def test_rendements_decroissants_doux_sans_borne_fixe():
    """Niveau après 40 ans d'une hausse soutenue de x Md€ : ε × ln(1 + A_40 / K_40). Croissant en x, mais moins que
    proportionnellement, et jamais ramené à une borne commune."""
    def niveau(x, annees=40):
        obtenu, _ = _suite_obtenue([DEFAUT + x] * annees)
        return sum(obtenu)
    n5, n10, n20 = niveau(5), niveau(10), niveau(20)
    assert 0 < n5 < n10 < n20
    assert n10 < 2 * n5 and n20 < 2 * n10
    assert n20 / n10 > 1.5          # pas de saturation : doubler le montant ajoute encore plus de moitié


def test_une_coupe_pese_plus_qu_une_hausse_du_meme_montant():
    """Stock exactement en miroir ; effet logarithmique asymétrique (concavité de ln) : la perte d'une coupe dépasse
    le gain d'une hausse du même montant, exactement −ln(1 − A_n / K_n) / ln(1 + A_n / K_n) fois (sommes
    télescopiques), d'autant plus que le stock ajouté est grand devant le stock de base."""
    n = PREMIERE_ENTREE + 3
    hausse, sh = _suite_obtenue([DEFAUT + 7] * n)
    coupe, sc = _suite_obtenue([DEFAUT - 7] * n)
    a = sh._supply_stock[CLE]
    assert sc._supply_stock[CLE] == -a and a > 0
    rapport = -sum(coupe) / sum(hausse)
    assert rapport == pytest.approx(-math.log1p(-a / _k(n)) / math.log1p(a / _k(n)), rel=1e-12)
    assert rapport > 1
    petit, _ = _suite_obtenue([DEFAUT + 1] * n)
    petite_coupe, _ = _suite_obtenue([DEFAUT - 1] * n)
    assert 1 < -sum(petite_coupe) / sum(petit) < rapport


def test_asymetrie_publiee_dans_la_methodologie():
    """Chiffres publiés de l'asymétrie de long terme (stock ajouté x / δ sur le stock de base de 2025) :
    −ln(1 − x / (δK)) / ln(1 + x / (δK)) − 1, recalculé depuis les constantes. Re-déclaré le 24/11/2026 (texte du lot
    Documentation, temps 2) : stock et usure de l'Insee (14a73c4) → 4 % pour 1 Md€ par an, 21 % pour 5 Md€, 47 % pour
    10 Md€ (4 / 20 / 45 avec le stock de 187 Md€ et l'usure de 15 %) ; « après cinq ans, 22 % pour cette coupe » est
    retiré : depuis le délai de 6,5 ans (2223570), rien n'est encore entré au stock après cinq ans (propriété gardée
    ici). Séparé le 24/11/2026 du test de la propriété (test_une_coupe_pese_plus_qu_une_hausse_du_meme_montant)."""
    dk = C.DEPRECIATION_RD_PUBLIQUE * K0
    ecarts = {x: round(100 * (-math.log1p(-x / dk) / math.log1p(x / dk) - 1)) for x in (1, 5, 10)}
    assert ecarts == {1: 4, 5: 21, 10: 47}, ecarts
    assert DEFAUT == 10   # « 10 Md€, la plus forte coupe du levier » : budget ramené à 0
    cinq_ans, _ = _suite_obtenue([0.0] * PREMIERE_ENTREE)
    assert cinq_ans == [0.0] * PREMIERE_ENTREE        # rien au stock pendant cinq ans : plus de chiffre « après cinq ans »
    from pathlib import Path
    import re
    texte = (Path(__file__).absolute().parent.parent / 'docs' / 'METHODOLOGIE.md').read_text(encoding='utf-8')
    texte = ' '.join(re.sub(r'\n>\s?', ' ', texte).split())
    assert (f'de {ecarts[1]} % pour 1 Md€ par an, {ecarts[5]} % pour 5 Md€, {ecarts[10]} % pour 10 Md€, la plus forte '
            f'coupe du levier') in texte


def test_stock_de_depart_jamais_epuise_sur_le_domaine():
    """Coupe maximale du levier (budget à la borne basse) soutenue 60 ans : le stock ajouté tend vers −défaut / δ,
    au-dessus de −K_t chaque année ; la forme reste définie, le bonus fini, le niveau acquis négatif."""
    from budget_simulator.engine._param_domain import PARAM_DOMAINS
    bas = PARAM_DOMAINS['recherche_publique']['budget'][0]
    budgets = [bas] * 60
    obtenu, s = _suite_obtenue(budgets)
    stocks = _stocks_attendus(budgets)
    assert (bas - DEFAUT) / C.DEPRECIATION_RD_PUBLIQUE > -K0
    assert all(_k(r) + a > 0 for r, a in enumerate(stocks, start=1))
    assert s._supply_stock[CLE] == pytest.approx(stocks[-1], abs=1e-12)
    assert all(math.isfinite(b) for b in obtenu)
    assert obtenu[:PREMIERE_ENTREE] == [0.0] * PREMIERE_ENTREE and obtenu[PREMIERE_ENTREE] < 0
    assert sum(obtenu) == pytest.approx(_niveau(stocks[-1], len(budgets)), abs=1e-15) and sum(obtenu) < 0
