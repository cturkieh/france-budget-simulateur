"""Recherche publique : le stock de base suit le PIB en valeur de référence (arbitrages du mainteneur du 23/11/2026).

Le stock net de R&D des administrations publiques est une part stable du PIB : 4,42 à 4,55 % chaque année de 2010 à
2025 hors 2020-2021 (Eurostat, nama_10_nfa_bs, S13, N1171N, prix courants, et nama_10_gdp). Le canal ne le fige donc plus
à sa valeur de 2025 : K_t = (K_2025 / PIB_2025) × PIB_ref_t, et la contribution de l'année t (consommée en t + 1) vaut
ε × [ln(1 + A_t / K_t) − ln(1 + A_{t−1} / K_{t−1})], A le stock ajouté par le programme (inventaire permanent, inchangé).
PIB_ref est le PIB en valeur du programme VIDE simulé dans le même mode et avec le même début de cadre : en mode cadre,
le budget voté. Le même pour tous les programmes : la même dépense de recherche rapporte la même chose quel que soit le
reste du programme (lecture mesurée et acceptée par le mainteneur). Avec un stock de base figé, un euro de stock
rapportait de plus en plus à mesure que le PIB grandissait (ε × PIB / K : 1,37 en 2026, 1,73 en 2035 au budget voté) ;
il rapporte désormais ε × PIB_ref_t / K_t = ε × PIB_2025 / K_2025 ≈ 1,34 chaque année.

Contrat verrouillé ici : la contribution de chaque année est la forme ci-dessus, le PIB de référence étant relevé sur le
bloc « demande » du chemin principal d'une simulation du programme vide lancée à part (autre voie que celle du code) ;
une dépense de recherche donnée a la même contribution quel que soit le reste du programme ; sans programme,
contribution nulle au bit, sans lire de PIB ; avec un programme, une référence indisponible est une erreur nommée,
jamais un stock figé.
"""
import math

import pytest

from budget_simulator import constants as C
from budget_simulator.simulator import BudgetSimulatorV45

CLE = 'recherche_publique'


class _Releve(BudgetSimulatorV45):
    """Relève le PIB en valeur du chemin principal de chaque année, et après chaque clôture d'année le stock ajouté et
    la contribution du canal recherche."""

    def _niveaux_hors_effet_propre(self, *args):
        self.__dict__['_hors'] = True
        try:
            return super()._niveaux_hors_effet_propre(*args)
        finally:
            self.__dict__['_hors'] = False

    def _demande_de_l_annee(self, year, *args, **kwargs):
        demande = super()._demande_de_l_annee(year, *args, **kwargs)
        if not self.__dict__.get('_hors'):
            self.__dict__.setdefault('_pib_releve', {})[year] = demande.gdp_nominal
        return demande

    def update_potential_growth(self, growth, year):
        super().update_potential_growth(growth, year)
        self.__dict__.setdefault('_canal', []).append(
            (self.annee_base + year, self._supply_stock.get(CLE, 0.0), self._supply_bonus_by_key.get(CLE)))


MODES = {'cadre_2028': {'annee_debut': 2028}, 'cadre_2031': {'annee_debut': 2031}, 'historique': {}}


# Quinze ans : depuis le délai de 6,5 ans (tests/test_recherche_delai.py), un programme qui commence en 2031 ne
# déplace le stock qu'à partir de 2036.
PERIODES = 15


def _simuler(mesures, mode):
    sim = _Releve(periods=PERIODES, mesures=mesures, **MODES[mode])
    sim.simulate()
    return sim


def _pib_de_reference(mode):
    """PIB en valeur, année par année, du budget voté dans le même mode (2025 : PIB de base du moteur) : la requête
    qui n'a que la clé « la loi » de l'âge (simulator.REQUETE_DE_REFERENCE). Re-déclaré le 23/11/2026 : c'était la
    requête vide, qui porte désormais 62 ans et 9 mois demandés chaque année, atteints en 2032."""
    ref = _simuler({'retraites': {'age_suit_la_loi': 1}}, mode)
    return {ref.annee_base: ref.base_params['pib_base'], **ref.__dict__['_pib_releve']}


@pytest.mark.parametrize('budget', [0.0, 4.0, 20.0, 37.0])
@pytest.mark.parametrize('mode', list(MODES))
def test_contribution_annuelle_avec_un_stock_de_base_qui_suit_le_pib_de_reference(budget, mode):
    sim = _simuler({CLE: {'budget': budget}}, mode)
    cfg = BudgetSimulatorV45.SUPPLY_EFFECTS[CLE]
    part = cfg['stock'] / sim.base_params['pib_base']
    pib = _pib_de_reference(mode)
    canal = sim.__dict__['_canal']
    assert [a for a, _, _ in canal] == list(range(2026, 2026 + PERIODES))
    avant = 0.0
    for annee, stock, contribution in canal:
        attendu = cfg['elasticite'] * (math.log1p(stock / (part * pib[annee]))
                                       - math.log1p(avant / (part * pib[annee - 1])))
        assert contribution == pytest.approx(attendu, rel=1e-12, abs=1e-15), (annee, contribution, attendu)
        avant = stock
    assert any(s != 0.0 for _, s, _ in canal)
    # Non-vacuité : le PIB en valeur de 2035 dépasse celui de 2025 de plus de 15 %, le stock de base aussi ; et le PIB
    # du programme s'écarte de la référence (ce n'est pas le PIB du programme qui est lu).
    assert pib[2035] > 1.15 * pib[2025]
    assert sim.__dict__['_pib_releve'][2035] != pib[2035]


@pytest.mark.parametrize('mode', list(MODES))
def test_meme_depense_de_recherche_meme_contribution_quel_que_soit_le_reste_du_programme(mode):
    """20 Md€ de recherche seuls, ou avec 30 Md€ d'investissement vert qui relèvent le PIB en valeur : contribution du
    canal recherche identique au bit chaque année."""
    seule = _simuler({CLE: {'budget': 20.0}}, mode)
    avec = _simuler({CLE: {'budget': 20.0}, 'transition_ecologique': {'investissement': 30.0}}, mode)
    assert [c for _, _, c in seule.__dict__['_canal']] == [c for _, _, c in avec.__dict__['_canal']]
    assert any(c != 0.0 for _, _, c in seule.__dict__['_canal'])
    # Non-vacuité : l'investissement vert relève le PIB en valeur de 2032 de plus de 0,5 %.
    assert avec.__dict__['_pib_releve'][2032] > 1.005 * seule.__dict__['_pib_releve'][2032]


def test_la_reference_est_refaite_a_chaque_simulation():
    """Deux simulate() successifs du même objet, le second dans un autre mode : la référence lue est celle du second
    mode (jamais la référence gardée de la simulation précédente)."""
    sim = BudgetSimulatorV45(periods=PERIODES, mesures={CLE: {'budget': 20.0}}, annee_debut=2031)
    sim.simulate()
    cadre_2031 = dict(sim._pib_reference)
    sim.annee_debut = None
    sim.simulate()
    pib = _pib_de_reference('historique')
    assert {a: v for a, v in sim._pib_reference.items()} == {a: v for a, v in pib.items() if a != 2025}
    assert sim._pib_reference != cadre_2031


def test_le_rendement_d_un_euro_de_stock_ne_croit_plus_avec_le_pib():
    """Pente à l'origine de la contribution, en € de PIB de référence par an et par euro de stock : ε × PIB_t / K_t =
    ε × PIB_2025 / K_2025 chaque année (≈ 1,34), et non ε × PIB_t / K_2025."""
    sim = BudgetSimulatorV45(periods=10, mesures={})
    cfg = BudgetSimulatorV45.SUPPLY_EFFECTS[CLE]
    sim._pib_reference = {2026: 3100.0, 2030: 3500.0}
    for annee, pib in sim._pib_reference.items():
        assert cfg['elasticite'] * pib / sim._stock_de_base_du_canal(cfg, annee) == pytest.approx(
            cfg['elasticite'] * C.PIB_BASE_2025_MD_EUR / C.CAPITAL_RD_PUBLIC_MD_EUR, rel=1e-14)
    assert sim._stock_de_base_du_canal(cfg, sim.annee_base) == C.CAPITAL_RD_PUBLIC_MD_EUR


def test_sans_programme_contribution_nulle_sans_lire_le_pib():
    """Stock ajouté nul : contribution 0,0 au bit, même hors simulation (aucun PIB enregistré)."""
    sim = BudgetSimulatorV45(periods=10, mesures={})
    assert sim._pib_nominal_par_annee == {}
    for y in range(1, 6):
        sim.mesures = {CLE: {'budget': 10.0}}
        sim.update_potential_growth(0.01, y)
        assert sim._supply_bonus_by_key[CLE] == 0.0


def test_hors_simulation_la_reference_est_une_erreur_nommee():
    """Hors simulation (aucun mode établi), aucune référence : une erreur nommée, jamais un stock de base figé."""
    from budget_simulator.engine.growth import PibDeReferenceIndisponible
    sim = BudgetSimulatorV45(periods=10, mesures={CLE: {'budget': 20.0}})
    with pytest.raises(PibDeReferenceIndisponible, match='référence'):
        sim._stock_de_base_du_canal(BudgetSimulatorV45.SUPPLY_EFFECTS[CLE], 2026)


def test_une_annee_absente_de_la_reference_est_une_erreur_nommee():
    from budget_simulator.engine.growth import PibDeReferenceIndisponible
    sim = BudgetSimulatorV45(periods=10, mesures={})
    sim._pib_reference = {2026: 3050.0}
    with pytest.raises(PibDeReferenceIndisponible, match='2027'):
        sim._stock_de_base_du_canal(BudgetSimulatorV45.SUPPLY_EFFECTS[CLE], 2027)


def test_l_erreur_de_reference_remonte_hors_de_la_garde_de_l_offre():
    """La garde générale d'``update_potential_growth`` (``except Exception``, qui éteint tous les canaux d'offre de
    l'année) ne l'absorbe pas : l'erreur remonte à l'appelant (correction A3 de la réfutation)."""
    from budget_simulator.engine.growth import PibDeReferenceIndisponible
    sim = BudgetSimulatorV45(periods=10, mesures={CLE: {'budget': 20.0}})
    with pytest.raises(PibDeReferenceIndisponible):
        for annee in range(1, 8):   # le stock ne bouge qu'au bout du délai d'entrée (6,5 − 1 ans)
            sim.update_potential_growth(0.01, annee)


CAS_SANS_ERREUR = ([(debut, 10, b) for debut in (None, 2027, 2028, 2029, 2030, 2031, 2032) for b in (0.0, 20.0, 37.0)]
                   + [(debut, n, b) for debut in (None, 2028) for n in (5, 15) for b in (0.0, 20.0, 37.0)])


@pytest.mark.parametrize('debut,periodes,budget', CAS_SANS_ERREUR)
def test_aucune_simulation_ne_manque_de_reference(debut, periodes, budget, caplog):
    """Tous les débuts de cadre et le mode historique, trois horizons, trois budgets de recherche : simulate() ne lève
    pas et la garde de l'offre ne journalise aucune erreur."""
    kw = {} if debut is None else {'annee_debut': debut}
    with caplog.at_level('ERROR', logger='budget_simulator.engine.growth'):
        df, _, _ = BudgetSimulatorV45(periods=periodes, mesures={CLE: {'budget': budget}}, **kw).simulate()
    assert len(df) == periodes + 1
    assert not [r for r in caplog.records if r.levelname == 'ERROR'], caplog.records
