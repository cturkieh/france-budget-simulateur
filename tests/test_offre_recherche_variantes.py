"""Variantes de sensibilité de la recherche publique, publiées dans METHODOLOGIE seulement (lot 2).

Re-déclaré le 24/11/2026 (décision de la session sur la question de fond 1 du lot Documentation, mandat de nuit
du mainteneur) : depuis le délai de 6,5 ans (décision du 23/11/2026, 2223570), la variante (i) « effet deux ans
après la dépense » est plus RAPIDE que la version principale et n'a plus d'objet comme sensibilité prudente ; elle
est remplacée par le DÉLAI PRUDENT de la même source, 10 ans (Jones & Summers, NBER WP 27863, p. 14 : « a
conservative estimate would be 10 years ») : la dépense entre au stock 9 ans après (le stock de fin d'année t
sert la productivité de t + 1). La variante (ii) « 30 % en salaires » est gardée. Les deux sont publiées EN 2035
(au contrat du site, aucune dépense de recherche n'agit avant 2034 : en 2032 elles ne s'écartent pas de la
version principale) : dette 2035 / déficit 2035 / croissance moyenne 2031-2035. Le texte d'origine suit.

Arbitrage du mainteneur (16/11/2026) : deux variantes mesurées et publiées, au même gabarit pour tous les
scénarios, sans nom de programme ; aucune n'entre dans la version principale.

- (i) Effet deux ans après la dépense : la dépense entre au stock un an plus tard (``delay`` = 1), hypothèse de
  l'OCDE (Guellec & van Pottelsberghe 2001, DSTI/DOC(2001)3 : un retard de deux ans posé a priori, non estimé,
  pour la recherche publique).
- (ii) « Hausse rapide » : 30 % d'une HAUSSE de dépense de recherche partent en salaires des chercheurs et
  n'entrent pas au stock. Goolsbee (1998, NBER WP 6532), étude américaine citée par la revue des sources de
  novembre 2026 : les études usuelles surestiment l'effet de « 30 to 50% » ; sur la hausse de 1980-1984,
  « 7.6% — 30% smaller » que la hausse de la dépense pour l'ensemble de la recherche, « as much as 40-50% » pour
  les métiers les plus demandés. 30 % est le bas de la fourchette, le cas calculé pour la recherche dans son
  ensemble, que finance le levier. En sensibilité seulement : l'élasticité de Fieldhouse & Mertens est estimée
  sur un échantillon où cet effet a déjà joué en moyenne, l'appliquer dans la version principale le compterait
  deux fois.

Chaque nombre du tableau de METHODOLOGIE (encadré « Forme logarithmique de la recherche et sortie du plafond »)
est recalculé ici et cherché tel quel : écart à la version principale de la dette 2032, du déficit 2032 et de
la croissance moyenne 2028-2032, en mode cadre 2028, pleine précision. Les lignes sont repérées par l'écart de
recherche du programme en 2032, jamais par un nom. La ligne d'illustration (droit en vigueur, +5 Md€ par an de
recherche) tourne sans ``scenarios.json`` ; les lignes des scénarios publiés sont sautées sans lui.
"""
import copy
import json
import re
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest

import budget_simulator.engine.growth as growth_mod
import budget_simulator.engine.orchestrator as orch
from budget_simulator.config import load_default_values
from budget_simulator.simulator import BudgetSimulatorV45

RACINE = Path(__file__).absolute().parent.parent
sys.path.insert(0, str(RACINE / 'tests' / 'snapshots'))
from run_scenarios_full import PROFILS, SCENARIOS, pour_le_mode  # noqa: E402

DROIT = json.loads((RACINE / 'budget_simulator' / 'data' / 'droit_en_vigueur.json')
                   .read_text(encoding='utf-8'))['mesures']
# « Le droit en vigueur » = le budget voté tel que le moteur le tient : droit + la clé « la loi » de l'âge (règle de la
# session du 24/11/2026 ; depuis le lot « âge de la retraite », 1b0ec71, sans âge posé le bloc retraites du droit
# porterait 62 ans et 9 mois demandés chaque année, atteints en 2032).
DROIT = {**DROIT, 'retraites': {**DROIT['retraites'], 'age_suit_la_loi': 1}}
DEFAUT = load_default_values()['recherche_publique']['budget']
PART_SALAIRES = 0.30            # Goolsbee 1998, ensemble de la recherche (« 30% smaller »), bas de la fourchette 30-50 %
HAUSSE_ILLUSTRATION = 5.0       # Md€ par an, sur le droit en vigueur
DELAI_PRUDENT_ANNEES = 10       # Jones & Summers 2020, p. 14, « conservative estimate » (variante (i), 24/11/2026)


@contextmanager
def _variante(nom):
    """Variante en mémoire ; ``None`` = version principale."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(orch, 'round', lambda x, n=None: float(x), raising=False)
        if nom == 'delai_10_ans':
            table = dict(BudgetSimulatorV45.SUPPLY_EFFECTS)
            table['recherche_publique'] = {**table['recherche_publique'], 'delay': DELAI_PRUDENT_ANNEES - 1}
            mp.setattr(BudgetSimulatorV45, 'SUPPLY_EFFECTS', table)
        elif nom == 'salaires':
            vraie = growth_mod.validate_param_domains

            def porte(measure_id, params, *a, **k):
                propre = vraie(measure_id, params, *a, **k)
                hausse = propre.get('budget', DEFAUT) - DEFAUT if measure_id == 'recherche_publique' else 0
                if hausse > 0:
                    propre = {**propre, 'budget': DEFAUT + (1 - PART_SALAIRES) * hausse}
                return propre
            mp.setattr(growth_mod, 'validate_param_domains', porte)
        yield


def _indicateurs(mesures, profils=None):
    df, _, _ = BudgetSimulatorV45(periods=10, mesures=copy.deepcopy(mesures), annee_debut=2028,
                                  profils=copy.deepcopy(profils) or None).simulate()
    d = df.set_index('Année')
    return (float(d.at[2035, 'Dette/PIB %']), float(d.at[2035, 'Déficit/PIB %']),
            float(d.loc[2031:2035, 'Croissance %'].mean()))


def _ecarts(cas):
    """{variante: (Δdette, Δdéficit, Δcroissance)} contre la version principale, pour une liste de cas
    (mesures, profils) dont on retient la somme des écarts — un seul cas en pratique."""
    out = {}
    for nom in (None, 'delai_10_ans', 'salaires'):
        with _variante(nom):
            out[nom] = _indicateurs(*cas)
    return {nom: tuple(v - b for v, b in zip(out[nom], out[None])) for nom in ('delai_10_ans', 'salaires')}, out[None]


def _fr(x, decimales, signe=True):
    t = f'{x:+.{decimales}f}' if signe else f'{x:.{decimales}f}'
    return t.replace('-', '−').replace('.', ',')


def _cellule(e):
    return f"{_fr(e[0], 2)} / {_fr(e[1], 2)} / {_fr(e[2], 3)}"


def _ecart_recherche_2032(sid):
    profil = (PROFILS.get(sid) or {}).get('recherche_publique.budget')
    if profil:
        assert profil.get('forme') == 'valeurs', profil   # seule forme rencontrée ; une autre doit être lue
        return float(profil['valeurs']['2032']) - DEFAUT
    return float((SCENARIOS[sid].get('recherche_publique') or {}).get('budget', DEFAUT)) - DEFAUT


def lignes_des_scenarios_publies():
    """Lignes du tableau pour les scénarios publiés, repérées par leur écart de recherche en 2032."""
    lignes, sans = [], []
    for sid, mesures in sorted(SCENARIOS.items()):
        ecart = _ecart_recherche_2032(sid)
        e, _ = _ecarts((pour_le_mode(mesures, 2028), PROFILS.get(sid)))
        if ecart == 0:
            sans.append(e)
            continue
        lignes.append((ecart, f"| +{_fr(ecart, 1, signe=False)} Md€ | {_cellule(e['delai_10_ans'])} | "
                              f"{_cellule(e['salaires'])} |"))
    return [l for _, l in sorted(lignes, reverse=True)], sans


def ligne_d_illustration():
    plus = {**DROIT, 'recherche_publique': {'budget': DEFAUT + HAUSSE_ILLUSTRATION}}
    e, principale = _ecarts((plus, None))
    with _variante(None):
        reference = _indicateurs(DROIT)
    effet = tuple(p - r for p, r in zip(principale, reference))
    return (f"| droit en vigueur, +5 Md€ par an (version principale : {_cellule(effet)}) | "
            f"{_cellule(e['delai_10_ans'])} | {_cellule(e['salaires'])} |"), effet, e


def _texte():
    texte = (RACINE / 'docs' / 'METHODOLOGIE.md').read_text(encoding='utf-8')
    return [' '.join(l.split()) for l in texte.splitlines()]


def test_ligne_d_illustration_liee_a_la_mesure():
    """Tourne sans ``scenarios.json`` : droit en vigueur livré avec le moteur."""
    ligne, effet, e = ligne_d_illustration()
    assert effet[0] < 0 < effet[1] and effet[2] > 0   # la hausse de recherche baisse la dette, en version principale
    # Deux sensibilités PRUDENTES (24/11/2026) : chacune laisse la dette 2035 plus haute que la version principale.
    assert e['delai_10_ans'][0] > 0 and e['salaires'][0] > 0, e
    assert ' '.join(ligne.split()) in _texte(), ligne


def test_lignes_des_scenarios_publies_liees_a_la_mesure():
    if not SCENARIOS:
        pytest.skip("scenarios.json introuvable (fork moteur public seul)")
    lignes, sans = lignes_des_scenarios_publies()
    texte = _texte()
    assert lignes, 'aucun scénario publié ne modifie la recherche : le tableau serait vide'
    # Les scénarios sans écart de recherche ne bougent pas, au bit : ligne « aucun ». (Propriété vérifiée avant le
    # texte, 24/11/2026 : elle tient pendant que la Documentation réécrit le tableau.)
    assert all(v == 0.0 for e in sans for c in e.values() for v in c), sans
    for ligne in lignes:
        assert ' '.join(ligne.split()) in texte, ligne
    nombre = {3: 'trois', 4: 'quatre', 5: 'cinq', 6: 'six', 7: 'sept', 8: 'huit', 9: 'neuf'}[len(sans)]
    assert f"| aucun ({nombre} scénarios) | 0 | 0 |" in texte


def test_variantes_hors_de_la_version_principale():
    """Garde : la version principale n'a ni le décalage de la variante (i) ni de part salariale (une hausse entre en
    entier au stock). Re-déclaré le 24/11/2026 (décision du 23/11/2026, 2223570) : le décalage de la version
    principale n'est plus 0 mais celui du délai de 6,5 ans (5,5 : moitié de la dépense 5 ans après, moitié 6 ans
    après), différent de celui de la variante (i), 9 (délai prudent de 10 ans depuis le 24/11/2026 ; 1 avant) ; la hausse entre en entier, pour moitié la sixième année
    (2 Md€ pour 4), sans part salariale (1,4 Md€ sinon). PIB de référence posé : appel direct hors simulate()
    (6a077ee, règle stricte gardée)."""
    from budget_simulator import constants as C
    delai = BudgetSimulatorV45.SUPPLY_EFFECTS['recherche_publique']['delay']
    assert delai == C.DELAI_EFFET_RD_PUBLIQUE_ANNEES - 1 == 5.5
    with _variante('delai_10_ans'):
        assert BudgetSimulatorV45.SUPPLY_EFFECTS['recherche_publique']['delay'] != delai
    s = BudgetSimulatorV45(periods=10, mesures={'recherche_publique': {'budget': DEFAUT + 4}})
    s._pib_reference = {s.annee_base + r: s.base_params['pib_base'] * 1.03 ** r for r in range(8)}
    for annee in range(1, 6):
        s.update_potential_growth(0.01, annee)
        assert s._supply_stock['recherche_publique'] == 0.0
    s.update_potential_growth(0.01, 6)
    assert s._supply_stock['recherche_publique'] == 0.5 * 4
    texte = ' '.join(re.sub(r'\n>\s?', ' ', (RACINE / 'docs' / 'METHODOLOGIE.md').read_text(encoding='utf-8')).split())
    assert 'en sensibilité seulement' in texte
