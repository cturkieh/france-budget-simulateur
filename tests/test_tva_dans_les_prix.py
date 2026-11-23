"""TVA dans les prix : une seule règle, celle du pouvoir d'achat (vague du moteur, 23/11/2026).

Décision du 18/11/2026, arbitrage du mainteneur : la règle déjà sourcée du bloc pouvoir d'achat
(``engine/rdb.py``, ``repercussion`` : 1,0 à la hausse, 0,5 à la baisse, constantes
``REPERCUSSION_HAUSSE/BAISSE_FISCALITE_INDIRECTE`` de ``constants.py``, sources citées là) remplace la
règle du déflateur, qui n'en avait aucune (30 % à la hausse, zéro à la baisse, plafond de 0,2 point).
Pour ``tva_rate`` : un seul passage, τ × recette / PIB, l'année de l'horloge du levier. Pour la part TVA
des taux réduits (``fiscalite_indirecte``) : lecture « en niveau », celle de ``rdb.py`` (le taux suit le
SIGNE du niveau de la mesure) : chaque écart à zéro passe au taux de son signe, un retour vers zéro rend
au prorata ce qui avait passé, un passage de positif à négatif rend d'abord tout. Sans plafond.

Ce qui ne change pas, et reste une LIMITE déclarée : le calendrier. Le passage a lieu l'année qui SUIT
l'entrée en vigueur, parce que l'inflation de l'année t est calculée avant les mesures de t
(``engine/orchestrator.py``) ; son retrait est un commit séparé de l'orchestrateur.
"""
import ast
import pathlib

import pytest

from budget_simulator import constants as C
from budget_simulator.engine import inflation as inflation_mod
from budget_simulator.engine.rdb import coin_indirect_md_eur, repercussion
from budget_simulator.handlers._types import canaux_menages
from budget_simulator.simulator import BudgetSimulatorV45

PIB = 3300.0


def _etat(**autres):
    """État au point fixe, écart nul : l'inflation reste loin de la borne, si bien que l'écart entre
    deux appels égale exactement le passage ajouté."""
    return {'output_gap': 0.0, 'unemployment_gap': 0.0, 'tva_impact': 0.0, 'annee_pass_through_tva': 2,
            'pib_nominal': PIB, **autres}


def _ecart(annee, **entrees):
    avec, sans = BudgetSimulatorV45(periods=1), BudgetSimulatorV45(periods=1)
    avec.inflation_precedente = sans.inflation_precedente = 0.015
    return avec.calculate_inflation(annee, _etat(**entrees)) - sans.calculate_inflation(annee, _etat())


def _suite(recettes):
    """Passage dans les prix, année par année, d'une suite de recettes de TVA à taux réduits (Md€). Chaque
    année part du même état pour les deux moteurs : inflation précédente fixée, sans part de TVA ; l'écart
    mesure le passage de l'année seul, que l'inertie le prolonge ou non les années suivantes."""
    avec, sans = BudgetSimulatorV45(periods=1), BudgetSimulatorV45(periods=1)
    out = []
    for i, r in enumerate(recettes, start=1):
        avec.inflation_precedente = sans.inflation_precedente = 0.015
        avec.inflation_part_tva = sans.inflation_part_tva = 0.0
        out.append(avec.calculate_inflation(i, _etat(tva_reduite_recette_md=r))
                   - sans.calculate_inflation(i, _etat()))
    return out


# --- tva_rate ---------------------------------------------------------------------------------------

@pytest.mark.parametrize('impact', [0.0025, 0.0075, 0.012])
def test_hausse_de_tva_passe_en_entier_sans_plafond(impact):
    """0,0075 et 0,012 dépassaient l'ancien plafond (0,2 point) ; 0,0025 = +1 point de taux normal."""
    assert _ecart(2, tva_impact=impact) == pytest.approx(C.REPERCUSSION_HAUSSE_FISCALITE_INDIRECTE * impact,
                                                         abs=1e-15)


@pytest.mark.parametrize('impact', [-0.0025, -0.0075, -0.012])
def test_baisse_de_tva_passe_a_moitie_sans_plafond(impact):
    """Rouge avant le 23/11/2026 : une baisse ne passait pas du tout."""
    assert _ecart(2, tva_impact=impact) == pytest.approx(C.REPERCUSSION_BAISSE_FISCALITE_INDIRECTE * impact,
                                                         abs=1e-15)


def test_un_seul_passage_pour_tva_rate_l_annee_de_son_horloge():
    for annee in (1, 3, 4):
        assert _ecart(annee, tva_impact=0.0075) == 0.0
        assert _ecart(annee, tva_impact=-0.0075) == 0.0
    assert _ecart(4, tva_impact=0.0075, annee_pass_through_tva=4) > 0


# --- taux réduits, lecture « en niveau » -----------------------------------------------------------------

def test_taux_reduits_hausse_entiere_sans_plafond():
    p = _suite([0.0, 30.0, 60.0, 60.0])
    assert p[0] == 0.0 and p[3] == 0.0
    assert p[1] == pytest.approx(30.0 / PIB, abs=1e-15)   # jusqu'ici : plafond de 0,2 point
    assert p[2] == pytest.approx(30.0 / PIB, abs=1e-15)


def test_taux_reduits_baisse_passe_a_moitie_et_revient_au_retrait():
    p = _suite([0.0, -15.0, -15.0, 0.0, 0.0])
    assert p[1] == pytest.approx(-0.5 * 15.0 / PIB, abs=1e-15)   # jusqu'ici : 0
    assert p[2] == 0.0 and p[4] == 0.0
    assert p[3] == pytest.approx(-p[1], abs=1e-15)                # baisse retirée : passage rendu


def test_taux_reduits_passage_de_positif_a_negatif():
    p = _suite([0.0, 15.0, -15.0, -15.0])
    assert p[2] == pytest.approx(-p[1] - 0.5 * 15.0 / PIB, abs=1e-15)
    assert p[3] == 0.0


def test_taux_reduits_passage_de_negatif_a_positif():
    p = _suite([0.0, -10.0, 20.0])
    assert p[2] == pytest.approx(-p[1] + 20.0 / PIB, abs=1e-15)


# --- cohérence déflateur ↔ rdb.py : un seul taux de passage --------------------------------------------

@pytest.mark.parametrize('recettes', [
    [0.0, 12.0, 12.0],                 # hausse
    [0.0, -12.0, -12.0],               # baisse
    [0.0, 12.0, 4.0, 0.0],             # hausse puis retrait (partiel, puis total)
    [0.0, 12.0, -6.0, -18.0, -6.0],    # passage de positif à négatif, puis aller-retour dans le négatif
], ids=['hausse', 'baisse', 'hausse_puis_retrait', 'positif_vers_negatif'])
def test_le_deflateur_fait_passer_la_tva_au_taux_du_pouvoir_d_achat(recettes):
    """À PIB constant, le niveau de prix porté par le déflateur (somme des passages) vaut, chaque année,
    le coin fiscal que ``rdb.py`` calcule pour la même mesure (``coin_indirect_md_eur``, importé), rapporté
    au PIB : même taux, même signe, même retour."""
    cumul = 0.0
    for r, passage in zip(recettes, _suite(recettes)):
        cumul += passage
        attendu = coin_indirect_md_eur(canaux_menages(prelevements_indirects=r)) / PIB
        assert cumul == pytest.approx(attendu, abs=1e-15), (recettes, r, cumul, attendu)


@pytest.mark.parametrize('impact', [0.0025, -0.0025])
def test_tva_rate_passe_au_taux_du_pouvoir_d_achat(impact):
    attendu = coin_indirect_md_eur(canaux_menages(prelevements_indirects=impact * PIB)) / PIB
    assert _ecart(2, tva_impact=impact) == pytest.approx(attendu, abs=1e-15)
    assert repercussion(impact * PIB) in (C.REPERCUSSION_HAUSSE_FISCALITE_INDIRECTE,
                                          C.REPERCUSSION_BAISSE_FISCALITE_INDIRECTE)


def test_le_taux_de_passage_n_est_jamais_recopie():
    """``engine/inflation.py`` lit la règle de ``rdb.py`` (fonction ``repercussion`` importée) et ne porte
    aucun littéral de l'ancienne règle ni de la nouvelle (0,3, 0,002, 0,5, 1,0)."""
    arbre = ast.parse(pathlib.Path(inflation_mod.__file__).read_text(encoding='utf-8'))
    imports = {(n.module, a.name) for n in ast.walk(arbre) if isinstance(n, ast.ImportFrom) for a in n.names}
    assert ('rdb', 'repercussion') in imports, imports
    litteraux = sorted({n.value for n in ast.walk(arbre)
                        if isinstance(n, ast.Constant) and isinstance(n.value, float)
                        and n.value in (0.3, 0.002, 0.5, 1.0)})
    assert not litteraux, litteraux


# --- bout en bout : calendrier inchangé (limite déclarée), TVA énergie et accises hors du déflateur ---------

def _inflation_cadre(mesures):
    df, _, _ = BudgetSimulatorV45(periods=6, mesures=mesures, annee_debut=2028).simulate()
    return df.set_index('Année')['Inflation %']


def test_hausse_de_tva_passe_l_annee_qui_suit_son_entree_en_vigueur():
    """Mode cadre 2028, +1 point de taux normal : rien en 2028 au-delà de l'effet d'activité, puis le
    passage entier en 2029 (≈ 0,25 point ; jusqu'ici 0,3 × 0,25 = 0,075 point, moins l'effet d'activité).
    LIMITE déclarée : l'année de l'entrée en vigueur ne porte pas le passage (ordre du calcul de
    l'orchestrateur) ; ce test se re-déclare avec le commit qui retirera ce retard."""
    ecart = _inflation_cadre({'tva_rate': {'taux': 0.21}}) - _inflation_cadre({'tva_rate': {'taux': 0.20}})
    assert abs(ecart[2028]) < 0.01, ecart.to_dict()
    assert ecart[2029] > 0.20, ecart.to_dict()


def test_tva_energie_et_accises_ne_passent_pas_dans_le_deflateur():
    """Seules la recette de ``tva_rate`` et la part TVA (``recettes_tva``) de ``fiscalite_indirecte``
    entrent dans le passage : la TVA énergie et les accises jamais (vérifié le 23/11/2026, à écrire)."""
    vus = []
    original = inflation_mod.InflationMixin.calculate_inflation

    def espion(self, year, etat):
        vus.append((etat.get('tva_impact', 0.0), etat.get('tva_reduite_recette_md', 0.0)))
        return original(self, year, etat)

    for mesures in ({'tva_energie': {'taux': 0.055}},
                    {'fiscalite_indirecte': {'tva_ciblee': 0.0, 'accises_energie': -5.0}}):
        vus.clear()
        inflation_mod.InflationMixin.calculate_inflation = espion
        try:
            BudgetSimulatorV45(periods=4, mesures=mesures, annee_debut=2028).simulate()
        finally:
            inflation_mod.InflationMixin.calculate_inflation = original
        assert vus and all(v == (0.0, 0.0) for v in vus), (mesures, vus)
