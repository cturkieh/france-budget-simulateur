"""Chiffres publiés du lot 2 sur l'ampleur de l'effet d'offre, recalculés ici et cherchés tels quels.

METHODOLOGIE (encadré « Forme logarithmique de la recherche et sortie du plafond », limite « Demande et offre »)
publie quatre constats, que ce fichier lie à la mesure ; un chiffre qui cesse de reproduire fait rougir la CI.

1. Une hausse de la recherche publique se rembourse dans le moteur avant la fin du mandat, en part du PIB et en
   euros : 5 Md€ de plus par an sur le droit en vigueur (mode cadre 2028, pleine précision), dette et solde
   2032 en points de PIB et en Md€, première année où la dette en euros passe sous celle de la référence.
2. Le rendement implicite du moteur, ε × PIB / K (euros de PIB par an et par euro de stock de recherche
   ajouté), en 2025 et en 2032 : sous le rendement que l'étude source estime au centre (Fieldhouse & Mertens,
   tableau 2, ligne [1] : 1,71 ; intervalle 1,07 à 2,22).
3. L'échelle du plus gros programme publié : stock de recherche ajouté en 2032 rapporté au stock de départ,
   « de l'ordre d'un tiers » (sauté sans ``scenarios.json`` : aucun programme publié dans le dépôt public).
4. Demande et offre des leviers d'investissement : PIB réel par euro dépensé chaque année, quatre ans après le
   début (15 Md€ par an dès 2026, mode historique, statu quo, pleine précision), pour une dépense de la famille
   investissement sans effet d'offre (l'éducation, levier du banc de calage), l'investissement de l'État ou des
   collectivités et la recherche. La cible du FMI (1,5 à quatre ans) est un effet total, qui contient déjà la
   capacité de production ; le canal d'offre du moteur s'y ajoute.

Aucune donnée du dépôt parent n'est lue, sauf le constat 3.
"""
import copy
import json
import re
import sys
from pathlib import Path

import pytest

import budget_simulator.engine.orchestrator as orch
from budget_simulator import constants as C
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
DEFAUTS = load_default_values()
RENDEMENT_SOURCE = 1.71          # Fieldhouse & Mertens, tableau 2, ligne [1] (η intermédiaire)


@pytest.fixture
def pleine_precision(monkeypatch):
    monkeypatch.setattr(orch, 'round', lambda x, n=None: float(x), raising=False)


def _fr(x, decimales):
    return f'{x:.{decimales}f}'.replace('-', '−').replace('.', ',')


def _texte():
    texte = (RACINE / 'docs' / 'METHODOLOGIE.md').read_text(encoding='utf-8')
    return ' '.join(re.sub(r'\n>\s?', ' ', texte).split())


def _cadre(mesures):
    df, _, _ = BudgetSimulatorV45(periods=10, mesures=copy.deepcopy(mesures), annee_debut=2028).simulate()
    return df.set_index('Année')


def constat_recherche_rembourse():
    """5 Md€ de recherche de plus par an sur le droit en vigueur, mode cadre (programme dès 2028).

    Re-déclaré le 24/11/2026 (délai de 6,5 ans, décision du mainteneur du 23/11/2026, 2223570 ; stock de base sur
    le PIB de référence, f989b3e). Jusque-là : « se rembourse dans le mandat » (dette 2032 plus basse en points et en
    euros, dette en euros sous la référence dès 2030 ou 2031). Désormais la productivité ne suit la dépense qu'à
    partir de 2034 : la dette en EUROS reste au-dessus de la référence et le solde est dégradé chaque année de 2028 à
    2035 (dette 2032 +14,1 Md€, solde 2032 −2,3 Md€, mesures de la tête 9a504d6) ; en points de PIB, la dette 2032 est
    un peu plus basse (−0,07 point), par l'activité et les prix seuls. Rendement implicite du moteur : ε × PIB de
    référence ÷ stock de base, CONSTANT puisque le stock de base suit ce PIB (1,34 €), sous celui de la source."""
    b = _cadre(DROIT)
    v = _cadre({**DROIT, 'recherche_publique': {'budget': DEFAUTS['recherche_publique']['budget'] + 5}})

    def en_md(df, colonne, a):
        return df.at[a, colonne] * df.at[a, 'PIB'] / 100
    dette_pt = v.at[2032, 'Dette/PIB %'] - b.at[2032, 'Dette/PIB %']
    dette_md = en_md(v, 'Dette/PIB %', 2032) - en_md(b, 'Dette/PIB %', 2032)
    solde_md = en_md(v, 'Déficit/PIB %', 2032) - en_md(b, 'Déficit/PIB %', 2032)
    annees = range(2028, 2036)
    assert all(en_md(v, 'Dette/PIB %', a) > en_md(b, 'Dette/PIB %', a) for a in annees)   # jamais sous la référence
    assert all(en_md(v, 'Déficit/PIB %', a) < en_md(b, 'Déficit/PIB %', a) for a in annees)  # solde dégradé
    rendement = C.ELASTICITE_PIB_CAPITAL_RD_PUBLIC * BudgetSimulatorV45(periods=1).base_params['pib_base'] \
        / C.CAPITAL_RD_PUBLIC_MD_EUR
    return dette_pt, dette_md, solde_md, rendement


def test_la_recherche_ne_se_rembourse_pas_dans_le_mandat(pleine_precision):
    """Ancien nom : test_la_recherche_se_rembourse_dans_le_mandat (voir constat_recherche_rembourse). Les
    phrases cherchées dans METHODOLOGIE sont à écrire par le lot Documentation (temps 2)."""
    dette_pt, dette_md, solde_md, rendement = constat_recherche_rembourse()
    assert dette_md > 0 > solde_md
    assert rendement < RENDEMENT_SOURCE, rendement
    texte = _texte()
    attendu = (f"dette 2032 plus haute de {_fr(dette_md, 1)} Md€ et solde 2032 dégradé de {_fr(-solde_md, 1)} Md€ ; "
               f"en points de PIB, dette 2032 {'+' if dette_pt >= 0 else ''}{_fr(dette_pt, 2)} point ; la dette en euros reste au-dessus de "
               f"celle de la référence jusqu'en 2035")
    assert attendu in texte, attendu
    attendu = f"rendement implicite du moteur : {_fr(rendement, 2)} € par an et par euro de stock, chaque année"
    assert attendu in texte, attendu


def test_echelle_du_plus_gros_programme_publie(pleine_precision):
    """Re-déclaré le 24/11/2026 (délai de 6,5 ans, décision du mainteneur du 23/11/2026, 2223570 ; stock et usure de
    l'Insee, 14a73c4 ; stock de base sur le PIB de référence, f989b3e). Jusque-là : stock ajouté de 2032 « de l'ordre
    d'un tiers du stock de départ en cinq ans », inventaire sans délai sur le stock figé (0,46 avec le stock de
    l'Insee). Désormais aucune dépense n'entre au stock avant 2033 (moitié de celle de 2028) : le stock ajouté de
    2032 est NUL pour tous les programmes publiés ; à la fin de l'horizon (2035), le plus gros programme ajoute de
    l'ordre d'un huitième du stock de base de l'année (12,5 % mesuré à la tête 9a504d6). Inventaire recalculé ici
    (entrée : moitié 5 ans, moitié 6 ans après la dépense), contrôlé contre l'état du moteur en 2035. Phrase cherchée
    dans METHODOLOGIE à écrire par le lot Documentation (temps 2)."""
    if not SCENARIOS:
        pytest.skip("scenarios.json introuvable (fork moteur public seul)")
    entree = ((5, 0.5), (6, 0.5))
    parts_2032, parts_2035 = [], []
    for sid, mesures in SCENARIOS.items():
        s = BudgetSimulatorV45(periods=10, mesures=pour_le_mode(mesures, 2028), annee_debut=2028,
                               profils=PROFILS.get(sid) or None)
        s.simulate()
        flux = s._supply_flux.get('recherche_publique', [])
        stock, stocks = 0.0, {}
        for i in range(len(flux)):
            stock = (1 - C.DEPRECIATION_RD_PUBLIQUE) * stock + sum(w * (flux[i - k] if i >= k else 0.0)
                                                                    for k, w in entree)
            stocks[s.annee_base + i + 1] = stock
        assert stocks[2035] == pytest.approx(s._supply_stock.get('recherche_publique', 0.0), abs=1e-9), sid
        parts_2032.append(stocks[2032])
        if s._pib_reference:
            base_2035 = C.CAPITAL_RD_PUBLIC_MD_EUR * s._pib_reference[2035] / s.base_params['pib_base']
            parts_2035.append(stocks[2035] / base_2035)
    assert all(a == 0.0 for a in parts_2032), parts_2032
    assert parts_2035 and 0.10 < max(parts_2035) < 0.15, parts_2035
    assert "stock ajouté de l'ordre d'un huitième du stock de base en 2035" in _texte()


def constat_demande_et_offre():
    x = 15.0
    base = BudgetSimulatorV45(periods=12, mesures={}).simulate()[1].set_index('Année')
    leviers = {'sans_offre': {'education': {'budget': DEFAUTS['education']['budget'] + x}},
               'etat': {'transition_ecologique': {'investissement': x}},
               'collectivites': {'collectivites': {'investissement': x}},
               'recherche': {'recherche_publique': {'budget': DEFAUTS['recherche_publique']['budget'] + x}}}
    out = {}
    for nom, mesures in leviers.items():
        a = BudgetSimulatorV45(periods=12, mesures=mesures).simulate()[1].set_index('Année')
        out[nom] = (a.at[2030, 'PIB_Réel_Base2025'] - base.at[2030, 'PIB_Réel_Base2025']) / x
    return out


def test_demande_et_offre_des_leviers_d_investissement(pleine_precision):
    """Re-déclaré le 24/11/2026 (délai de 6,5 ans, décision du mainteneur du 23/11/2026, 2223570) : en 2030, la
    recherche n'agit plus que par la demande (sa productivité arrive en 2034) ; son effet par euro est EXACTEMENT
    celui d'une dépense de la famille investissement sans effet d'offre (1,22 € mesuré à la tête 9a504d6), sous
    celui de l'investissement de l'État ou des collectivités (1,51 €), qui ont leur canal d'offre. Jusque-là, la
    recherche avait l'effet le plus fort (offre dès l'année qui suit la dépense)."""
    m = constat_demande_et_offre()
    assert m['sans_offre'] == m['recherche'] < 1.5 < min(m['etat'], m['collectivites']), m
    if _fr(m['etat'], 2) == _fr(m['collectivites'], 2):
        investissement = f"{_fr(m['etat'], 2)} € pour l'investissement de l'État ou des collectivités"
    else:   # tant que le levier de l'État garde une recette propre (avant le retrait du retour fiscal)
        investissement = (f"{_fr(m['etat'], 2)} € pour l'investissement de l'État, {_fr(m['collectivites'], 2)} € "
                          f"pour celui des collectivités")
    attendu = (f"{_fr(m['sans_offre'], 2)} € pour une dépense de la famille investissement sans effet d'offre "
               f"(le levier du banc de calage), {investissement}, {_fr(m['recherche'], 2)} € pour la recherche")
    assert attendu in _texte(), attendu
