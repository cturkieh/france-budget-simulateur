"""TVA dans les prix : comptée UNE fois dans les prix à la consommation (vague du moteur, 23/11/2026).

Arbitrages du mainteneur. Le 18/11/2026 : une seule règle de passage de la fiscalité indirecte dans les prix,
celle du pouvoir d'achat (``engine/rdb.py``, ``repercussion`` : 1,0 à la hausse, 0,5 à la baisse ; règle
elle-même gardée par ``tests/test_tva_dans_les_prix.py``). Le 23/11/2026, état (v) : la TVA passe dans le prix
du PIB (PIB en valeur, dette) ; le prix de la consommation des ménages et leur revenu privé sont calculés HORS
de cette part, la « part de la TVA dans le prix du PIB » (``part_tva_prix_pib``, portée d'année en année), si
bien que la TVA n'entre qu'une fois dans l'indice des prix à la consommation : par le coin fiscal de ``rdb.py``,
l'année où elle s'applique.

Sans cette part, le prix de la consommation (déflateur × coin) portait la TVA deux fois : +0,5 % l'année de la
hausse par le coin, puis +0,25 % l'année suivante par le déflateur (page d'expérience du dépôt parent,
``docs/experiences/2026-11-23-tva-comptee-une-fois.md``).

Deux étages :
- contrat du site (``BudgetSimulatorV45(periods=10, mesures, annee_debut=2028, profils)``), moteur complet :
  propriétés à une tolérance qui laisse passer l'effet d'activité de la mesure ;
- sans rétroaction keynésienne (``tests/effets_directs.py``, chemin réel identique à la référence, vérifié
  ici) : les mêmes propriétés, exactes.

Sans prolongement (dernière section ; réfutation du 23/11/2026, constat E1) : le passage n'entre pas dans
l'inertie des prix ; la part de la TVA dans le prix du PIB vaut le passage direct et ne bouge plus ensuite, comme
le coin du prix de la consommation. Avec le prolongement, la TVA entrait environ 1,5 fois dans le prix du PIB.
"""
import copy
import json
import os
from typing import NamedTuple

import pandas as pd
import pytest

from budget_simulator import constants as C
from budget_simulator.engine import orchestrator as mod_orchestrateur
from budget_simulator.engine.rdb import repercussion
from budget_simulator.simulator import BudgetSimulatorV45
from effets_directs import SansRetroactionKeynesienne

DEBUT = 2028
FIN = DEBUT + 7
HAUSSE = {'tva_rate': {'taux': 0.21}}           # +1 point de taux normal
BAISSE = {'tva_rate': {'taux': 0.19}}           # −1 point
REDUITS = {'fiscalite_indirecte': {'tva_ciblee': 15.0}}
UNE_ANNEE = {'fiscalite_indirecte.tva_ciblee': {'forme': 'annee', 'annee': DEBUT}}


class Sortie(NamedTuple):
    sim: BudgetSimulatorV45
    df: pd.DataFrame
    det: pd.DataFrame
    rapport: dict


_CACHE = {}


def _simuler(mesures, profils=None, labo=False, valide=True):
    """Contrat du site, sorties en pleine précision (arrondi de l'orchestrateur neutralisé, comme
    ``cadre_harness.pleine_precision``) ; ``labo`` : sans rétroaction keynésienne. Mode (strict ou tolérant) :
    celui de l'environnement ; les entrées sont valides, les sorties ne dépendent pas du mode."""
    cle = (json.dumps(mesures, sort_keys=True), json.dumps(profils, sort_keys=True), labo)
    if cle not in _CACHE:
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(mod_orchestrateur, 'round', lambda x, n=None: float(x), raising=False)
            classe = SansRetroactionKeynesienne if labo else BudgetSimulatorV45
            sim = classe(periods=10, mesures=copy.deepcopy(mesures), annee_debut=DEBUT,
                         profils=copy.deepcopy(profils))
            df, det, rapport = sim.simulate()
        _CACHE[cle] = Sortie(sim, df.set_index('Année'), det.set_index(df['Année']), rapport)
    if valide:
        assert _CACHE[cle].rapport['valid'] is True, _CACHE[cle].rapport['warnings']
    return _CACHE[cle]


def _ecart(s, s0, colonne, annee):
    """Écart d'une colonne (en points de %) entre deux simulations."""
    return float(s.df.at[annee, colonne]) - float(s0.df.at[annee, colonne])


def _prix_du_pib(s, annee):
    """Prix du PIB PUBLIÉ (il porte l'effet prix des rémunérations publiques, lot 5d)."""
    return float(s.df.at[annee, 'PIB']) / float(s.det.at[annee, 'PIB_Réel_Base2025'])


def _prix_du_pib_interne(s, annee):
    """Prix du PIB du moteur (base 2025 = 1), chaîné sur son inflation de chaque année, sans l'effet prix
    des rémunérations publiques du seul PIB publié : celui que lisent la dette interne et le pouvoir
    d'achat."""
    niveau = 1.0
    for a in range(2026, annee + 1):
        niveau *= 1 + s.sim._inflation_par_annee[a]
    return niveau


def _recette_tva_rate(s, annee):
    impacts = {int(a['Année']): a for a in s.rapport['measure_impacts_by_year']}
    return float(impacts[annee]['tva_rate']['recettes'])


def _prix_hors_coin(rdb):
    """Prix de la consommation de ``rdb.py`` sans son coin fiscal : prix / (1 + coin / consommation), la
    consommation étant celle du module, (1 − taux d'épargne) × RDB de base."""
    consommation = (1 - C.TAUX_EPARGNE_MENAGES_2025) * rdb.rdb_base
    return rdb.prix / (1 + rdb.coin_indirect / consommation)


# --- contrat du site, moteur complet ------------------------------------------------------------------

def test_hausse_d_un_point_le_prix_du_pib_porte_le_passage_entier():
    """+1 point : l'année qui suit l'entrée en vigueur (calendrier inchangé, limite déclarée), le prix du PIB
    monte de 1,0 × recette / PIB ≈ 0,25 point, moins l'effet d'activité (≈ 0,02). Jusqu'ici 0,3 × : 0,056."""
    s, s0 = _simuler(HAUSSE), _simuler({})
    assert _ecart(s, s0, 'Inflation %', DEBUT + 1) > 0.20


def test_hausse_d_un_point_les_prix_a_la_consommation_montent_une_fois():
    """+1 point : les prix à la consommation montent d'environ 0,5 % l'année de la hausse (coin fiscal), et
    le passage de l'année suivante, que porte le prix du PIB, ne s'y ajoute pas : l'écart entre les deux
    indices, que l'effet d'activité touche également, vaut ce passage. Sans la part de la TVA retirée du prix
    de la consommation, cet écart était nul (passage compté une seconde fois : +0,23 point en 2029)."""
    s, s0 = _simuler(HAUSSE), _simuler({})
    assert _ecart(s, s0, 'Inflation IPC %', DEBUT) > 0.40
    passage = _ecart(s, s0, 'Inflation %', DEBUT + 1) - _ecart(s, s0, 'Inflation IPC %', DEBUT + 1)
    assert passage > 0.20, passage
    assert _ecart(s, s0, 'Inflation IPC %', DEBUT + 1) < 0.10
    for annee in range(DEBUT + 2, FIN + 1):
        assert abs(_ecart(s, s0, 'Inflation IPC %', annee)) < 0.10, annee


def test_baisse_d_un_point_passe_a_moitie_dans_le_prix_du_pib_et_pas_dans_la_consommation():
    """−1 point : le prix du PIB baisse de 0,5 × recette / PIB ≈ 0,125 point l'année suivante (jusqu'ici :
    rien) ; les prix à la consommation ne le voient pas (ils ont baissé par le coin l'année de la baisse)."""
    s, s0 = _simuler(BAISSE), _simuler({})
    assert _ecart(s, s0, 'Inflation %', DEBUT + 1) < -0.08
    assert _ecart(s, s0, 'Inflation IPC %', DEBUT) < -0.20
    passage = _ecart(s, s0, 'Inflation %', DEBUT + 1) - _ecart(s, s0, 'Inflation IPC %', DEBUT + 1)
    assert passage < -0.10, passage


def test_asymetrie_un_et_un_demi_au_contrat_du_site():
    """Le passage dans le prix du PIB, net de l'effet d'activité (écart des deux indices), vaut à −1 point
    la moitié de celui de +1 point, au signe près (1,0 / 0,5) ; seuls les montants de recette, qui ne sont pas
    exactement symétriques, l'écartent de −0,5."""
    s0 = _simuler({})
    passages = [_ecart(s, s0, 'Inflation %', DEBUT + 1) - _ecart(s, s0, 'Inflation IPC %', DEBUT + 1)
                for s in (_simuler(HAUSSE), _simuler(BAISSE))]
    assert passages[1] / passages[0] == pytest.approx(-C.REPERCUSSION_BAISSE_FISCALITE_INDIRECTE
                                                      / C.REPERCUSSION_HAUSSE_FISCALITE_INDIRECTE, abs=0.02)


@pytest.mark.parametrize('signe', [1, -1], ids=['hausse', 'baisse'])
def test_retrait_symetrique_au_contrat_du_site(signe):
    """TVA à taux réduits de ±15 Md€ pendant la seule année 2028 : une fois la mesure retirée, ni le prix du
    PIB ni les prix à la consommation ne gardent de trace de la TVA. L'effet d'activité, commun aux deux
    indices, s'annule dans leur rapport : il revient au rapport de la référence."""
    s, s0 = _simuler({'fiscalite_indirecte': {'tva_ciblee': signe * 15.0}}, UNE_ANNEE), _simuler({})

    def rapport(x):
        niveau_ipc = 1.0
        for annee in range(2026, FIN + 1):
            niveau_ipc *= 1 + float(x.df.at[annee, 'Inflation IPC %']) / 100
        return _prix_du_pib(x, FIN) / niveau_ipc

    assert s.sim._rdb_trace[DEBUT].coin_indirect * signe > 0   # NON_VACUITÉ : la mesure a bien un coin
    # Tolérance : le passage s'ajoutant au taux d'inflation (et non au niveau), il reste ≈ −passage² ≈ −2e-5
    # (test_hausse_puis_retour_la_part_revient_a_un) ; un retrait qui ne rendrait que la moitié du passage
    # laisserait ≈ 2e-3.
    assert rapport(s) / rapport(s0) == pytest.approx(1.0, abs=1e-4)
    assert s.sim._rdb_trace[FIN].part_tva_prix_pib == pytest.approx(1.0, abs=1e-4)


def _programmes_sans_tva():
    programmes = [{}, {'tva_energie': {'taux': 0.055}},
                  {'fiscalite_indirecte': {'tva_ciblee': 0.0, 'accises_energie': -5.0}},
                  {'csg': {'taux': 0.10}}]
    chemin = (os.environ.get('BUDGETLAB_SCENARIOS_JSON') or '').strip()
    if chemin and os.path.exists(chemin):
        with open(chemin, encoding='utf-8') as f:
            programmes += [(sc['apiMeasures'], sc.get('profils')) for sc in json.load(f).values()]
    return programmes


def test_un_programme_sans_tva_garde_une_part_nulle_au_bit():
    """Un programme qui ne touche ni ``tva_rate`` ni la part TVA des taux réduits (TVA énergie et accises
    comprises, qui ne passent jamais dans le prix du PIB ; scénarios publiés si le fichier est fourni) : la
    part de la TVA dans le prix du PIB vaut 1,0 exactement chaque année. Le pouvoir d'achat divise alors par
    1,0, ce qui est exact : sorties identiques au bit au moteur d'avant la part."""
    vus = 0
    for programme in _programmes_sans_tva():
        mesures, profils = programme if isinstance(programme, tuple) else (programme, None)
        if 'tva_rate' in mesures and mesures['tva_rate'].get('taux', 0.20) != 0.20:
            continue
        if (mesures.get('fiscalite_indirecte') or {}).get('tva_ciblee', 0.0):
            continue
        s = _simuler(mesures, profils, valide=False)
        parts = [s.sim._rdb_trace[a].part_tva_prix_pib for a in range(2025, FIN + 1)]
        assert all(p == 1.0 for p in parts), (mesures, parts)
        assert s.sim.inflation_part_tva == 0.0
        vus += 1
    assert vus >= 4


# --- sans rétroaction keynésienne : les mêmes propriétés, exactes -------------------------------------

LABO = [(HAUSSE, None), (BAISSE, None), (REDUITS, UNE_ANNEE),
        ({'fiscalite_indirecte': {'tva_ciblee': -15.0}}, UNE_ANNEE)]
IDS = ['hausse', 'baisse', 'reduits_hausse_une_annee', 'reduits_baisse_une_annee']


@pytest.mark.parametrize('mesures,profils', LABO, ids=IDS)
def test_labo_le_chemin_reel_est_celui_de_la_reference(mesures, profils):
    """Précondition des tests exacts : sans rétroaction, la TVA ne touche pas le chemin réel."""
    s, s0 = _simuler(mesures, profils, labo=True), _simuler({}, labo=True)
    for colonne in ('Croissance %', 'Chômage %'):
        assert s.df[colonne].tolist() == s0.df[colonne].tolist(), colonne
    for colonne in ('Output_Gap %', 'PIB_Réel_Base2025'):
        assert s.det[colonne].tolist() == s0.det[colonne].tolist(), colonne


@pytest.mark.parametrize('mesures', [HAUSSE, BAISSE], ids=['hausse', 'baisse'])
def test_labo_le_prix_du_pib_passe_au_taux_du_pouvoir_d_achat(mesures):
    """L'année qui suit l'entrée en vigueur, l'inflation du prix du PIB s'écarte de la référence de
    τ × recette de l'année d'entrée / PIB en valeur de cette année, τ lu dans ``rdb.py`` (1,0 / 0,5)."""
    s, s0 = _simuler(mesures, labo=True), _simuler({}, labo=True)
    recette = _recette_tva_rate(s, DEBUT)
    pib = s0.sim._pib_nominal_par_annee[DEBUT]
    assert s.sim._pib_nominal_par_annee[DEBUT] == pib
    attendu = repercussion(recette) * recette / pib
    ecart = s.sim._inflation_par_annee[DEBUT + 1] - s0.sim._inflation_par_annee[DEBUT + 1]
    assert ecart == pytest.approx(attendu, abs=1e-15)


@pytest.mark.parametrize('mesures,profils', LABO, ids=IDS)
def test_labo_la_part_de_tva_est_l_ecart_du_prix_du_pib(mesures, profils):
    """La part de la TVA dans le prix du PIB, portée par le moteur, est exactement le rapport du prix du PIB
    au prix du PIB de la référence (même chemin réel) : tout ce que la TVA ajoute au prix du PIB, et rien
    d'autre."""
    s, s0 = _simuler(mesures, profils, labo=True), _simuler({}, labo=True)
    for annee in range(2025, FIN + 1):
        assert s.sim._rdb_trace[annee].part_tva_prix_pib == pytest.approx(
            _prix_du_pib_interne(s, annee) / _prix_du_pib_interne(s0, annee), rel=1e-12), annee
    assert abs(s.sim._rdb_trace[DEBUT + 1].part_tva_prix_pib - 1) > 1e-4   # NON_VACUITÉ


@pytest.mark.parametrize('mesures,profils', LABO, ids=IDS)
def test_labo_le_prix_de_la_consommation_ne_porte_la_tva_que_par_son_coin(mesures, profils):
    """Hors de son coin fiscal, le prix de la consommation est celui de la référence, chaque année : la TVA
    n'y entre qu'une fois, par le coin, l'année où elle s'applique."""
    s, s0 = _simuler(mesures, profils, labo=True), _simuler({}, labo=True)
    for annee in range(2025, FIN + 1):
        assert _prix_hors_coin(s.sim._rdb_trace[annee]) == pytest.approx(
            s0.sim._rdb_trace[annee].prix, rel=1e-12), annee


@pytest.mark.parametrize('mesures,profils', LABO, ids=IDS)
def test_labo_le_revenu_prive_ne_porte_pas_la_part_de_tva(mesures, profils):
    """Le revenu privé des ménages (part « privée et de base » de ``rdb.py``, au PIB en valeur) est celui de
    la référence : la TVA ne verse aucun revenu aux ménages."""
    s, s0 = _simuler(mesures, profils, labo=True), _simuler({}, labo=True)
    for annee in range(2025, FIN + 1):
        assert s.sim._rdb_trace[annee].rdb_prive == pytest.approx(
            s0.sim._rdb_trace[annee].rdb_prive, rel=1e-12), annee


# --- la part de la TVA dans l'inflation de l'année (calculate_inflation) ------------------------------

def _etat(**autres):
    return {'output_gap': 0.0, 'unemployment_gap': 0.0, 'tva_impact': 0.0, 'annee_pass_through_tva': 2,
            'pib_nominal': 3300.0, **autres}


@pytest.mark.parametrize('ecart_production,precedente,part_precedente,entrees', [
    (0.0, 0.015, 0.0, {'tva_impact': 0.0025}),                     # année du passage, hausse
    (0.0, 0.015, 0.0, {'tva_impact': -0.0025}),                    # année du passage, baisse
    (0.0, 0.0175, 0.0025, {}),                                     # année qui suit le passage
    (0.0, 0.015, 0.0, {'tva_reduite_recette_md': 20.0}),           # taux réduits
    (0.035, 0.029, 0.0, {'tva_impact': 0.0075}),                   # borne haute : 2,80 % + 0,75 point
    (-0.055, -0.002, 0.0, {'tva_impact': -0.0075}),                # borne basse : −0,21 % − 0,375 point
], ids=['hausse', 'baisse', 'annee_suivante', 'taux_reduits', 'borne_haute', 'borne_basse'])
def test_l_inflation_hors_part_de_tva_suit_la_courbe_seule(ecart_production, precedente, part_precedente,
                                                           entrees):
    """Inflation de l'année moins sa part de TVA = inflation du même état sans TVA, l'inflation précédente
    prise hors de sa part de TVA : la part est tout ce que la TVA ajoute, borne comprise (près d'une borne,
    elle vaut ce que la borne laisse passer)."""
    avec, sans = BudgetSimulatorV45(periods=1), BudgetSimulatorV45(periods=1)
    avec.inflation_precedente, avec.inflation_part_tva = precedente, part_precedente
    sans.inflation_precedente, sans.inflation_part_tva = precedente - part_precedente, 0.0
    pi = avec.calculate_inflation(2, _etat(output_gap=ecart_production, **entrees))
    pi_sans = sans.calculate_inflation(2, _etat(output_gap=ecart_production))
    assert pi - avec.inflation_part_tva == pytest.approx(pi_sans, abs=1e-15)
    assert sans.inflation_part_tva == 0.0
    if entrees:
        assert avec.inflation_part_tva != 0.0                                       # NON_VACUITÉ
    if abs(ecart_production) > 0.01:
        assert pi in (-0.003, 0.030), pi                                            # la borne a mordu


def test_sans_tva_la_part_de_l_inflation_est_nulle_au_bit():
    sim = BudgetSimulatorV45(periods=1)
    for annee in (1, 2, 3):
        sim.calculate_inflation(annee, _etat(output_gap=0.01))
        assert sim.inflation_part_tva == 0.0


# --- sans prolongement : la TVA passe une fois dans le prix du PIB aussi (réfutation, constat E1) -------

PERMANENTS = [HAUSSE, BAISSE, REDUITS, {'fiscalite_indirecte': {'tva_ciblee': -15.0}}]
IDS_PERMANENTS = ['hausse', 'baisse', 'reduits_hausse', 'reduits_baisse']


def _passage_direct(s):
    """τ × recette de TVA de l'année d'entrée / PIB en valeur de cette année (``tva_rate``, ou part TVA des
    taux réduits), τ lu dans ``rdb.py`` : ce que la règle fait passer dans l'inflation de l'année suivante."""
    impacts = {int(a['Année']): a for a in s.rapport['measure_impacts_by_year']}[DEBUT]
    recette = float(impacts['tva_rate']['recettes'] if impacts.get('tva_rate')
                    else impacts['fiscalite_indirecte']['recettes_tva'])
    return repercussion(recette) * recette / s.sim._pib_nominal_par_annee[DEBUT]


@pytest.mark.parametrize('mesures', PERMANENTS, ids=IDS_PERMANENTS)
def test_la_part_de_tva_du_prix_du_pib_ne_bouge_plus_apres_le_passage(mesures):
    """Mesure permanente : l'année du passage, la part de la TVA dans le prix du PIB vaut 1 + passage / (1 + π hors
    TVA) — le passage direct ajouté au taux d'inflation, limite du second ordre déclarée dans engine/inflation.py ;
    ensuite elle ne bouge plus, au bit (le passage n'entre pas dans l'inertie des prix). Avec le prolongement, elle
    montait encore : 1,00247 en 2029, 1,00364 en 2032 pour +1 point."""
    s = _simuler(mesures)
    passage, annee = _passage_direct(s), DEBUT + 1
    hors_tva = s.sim._inflation_par_annee[annee] - passage          # aucune borne ne mord ici
    part = {a: s.sim._rdb_trace[a].part_tva_prix_pib for a in range(annee, FIN + 1)}
    assert part[annee] == pytest.approx(1 + passage / (1 + hors_tva), abs=1e-15)
    assert abs(part[annee] - 1) > 1e-3                                              # NON_VACUITÉ
    for a in range(annee + 1, FIN + 1):
        assert part[a] == part[annee], (a, part)


@pytest.mark.parametrize('mesures', [HAUSSE, BAISSE], ids=['hausse', 'baisse'])
def test_labo_le_prix_du_pib_et_le_prix_de_la_consommation_recoivent_le_meme_passage(mesures):
    """Chaque année à partir du passage, la part de la TVA dans le prix du PIB rapportée à la recette (taux du
    passage) et le coin du prix de la consommation rapporté aux prélèvements indirects des ménages valent le même
    τ de ``rdb.py`` : 1,0 à la hausse, 0,5 à la baisse, une fois, sans rien ajouter les années suivantes.
    (F − 1) × (1 + π hors TVA de l'année du passage) est le passage ajouté à l'inflation de cette année-là."""
    s, s0 = _simuler(mesures, labo=True), _simuler({}, labo=True)
    impacts = {int(a['Année']): a for a in s.rapport['measure_impacts_by_year']}
    recette = float(impacts[DEBUT]['tva_rate']['recettes'])
    tau, pib = repercussion(recette), s.sim._pib_nominal_par_annee[DEBUT]
    hors_tva = s0.sim._inflation_par_annee[DEBUT + 1]
    for annee in range(DEBUT + 1, FIN + 1):
        taux_pib = (s.sim._rdb_trace[annee].part_tva_prix_pib - 1) * (1 + hors_tva) / (recette / pib)
        indirects = float(impacts[annee]['tva_rate']['menages']['prelevements_indirects'])
        taux_consommation = s.sim._rdb_trace[annee].coin_indirect / indirects
        assert taux_pib == pytest.approx(tau, rel=1e-12), (annee, taux_pib)
        assert taux_consommation == pytest.approx(tau, rel=1e-12), (annee, taux_consommation)


@pytest.mark.parametrize('signe', [1, -1], ids=['hausse', 'baisse'])
def test_hausse_puis_retour_la_part_revient_a_un(signe):
    """Taux réduits de ±15 Md€ la seule année 2028 : le passage de 2029 est rendu en 2030 (le même montant,
    dans l'inflation de l'année), puis plus rien. Limite du second ordre déclarée dans engine/inflation.py (le
    passage s'ajoute au taux d'inflation, pas au niveau) : l'année du passage, la part vaut 1 + passage / (1 + π
    hors TVA) ; après le retour, elle s'écarte de 1 de moins que passage² (mesuré : −2,0e-5 à +15 Md€, −5,1e-6 à
    −15 Md€), puis elle reste strictement constante."""
    s = _simuler({'fiscalite_indirecte': {'tva_ciblee': signe * 15.0}}, UNE_ANNEE)
    passage = _passage_direct(s)
    hors_tva = s.sim._inflation_par_annee[DEBUT + 1] - passage      # aucune borne ne mord ici
    part = {a: s.sim._rdb_trace[a].part_tva_prix_pib for a in range(DEBUT, FIN + 1)}
    assert part[DEBUT + 1] == pytest.approx(1 + passage / (1 + hors_tva), abs=1e-15)
    assert abs(part[DEBUT + 1] - 1) > 1e-3                                          # NON_VACUITÉ
    assert abs(part[DEBUT + 2] - 1) <= passage ** 2, (part, passage ** 2)
    for a in range(DEBUT + 3, FIN + 1):
        assert part[a] == part[DEBUT + 2], (a, part)


@pytest.mark.parametrize('signe', [1, -1], ids=['hausse', 'baisse'])
def test_labo_l_annee_du_retour_rend_exactement_le_passage(signe):
    """Sans rétroaction : l'inflation du prix du PIB s'écarte de la référence de +passage l'année du passage, de
    −passage l'année du retour, de rien ensuite (le prolongement laissait ρ × passage, puis ρ², …)."""
    s = _simuler({'fiscalite_indirecte': {'tva_ciblee': signe * 15.0}}, UNE_ANNEE, labo=True)
    s0 = _simuler({}, labo=True)
    passage = _passage_direct(s)
    ecart = {a: s.sim._inflation_par_annee[a] - s0.sim._inflation_par_annee[a] for a in range(DEBUT, FIN + 1)}
    assert ecart[DEBUT] == 0.0
    assert ecart[DEBUT + 1] == pytest.approx(passage, abs=1e-15)
    assert ecart[DEBUT + 2] == pytest.approx(-passage, abs=1e-15)
    for a in range(DEBUT + 3, FIN + 1):
        assert ecart[a] == pytest.approx(0.0, abs=1e-15), (a, ecart)


@pytest.mark.parametrize('ecart_production,precedente,entrees', [
    (0.0, 0.015, {'tva_impact': 0.0025}),                          # hausse de taux normal
    (0.0, 0.015, {'tva_impact': -0.0025}),                         # baisse
    (0.0, 0.015, {'tva_reduite_recette_md': 20.0}),                # taux réduits
    (0.035, 0.029, {'tva_impact': 0.0075}),                        # la borne haute mord l'année du passage
    (-0.055, -0.002, {'tva_impact': -0.0075}),                     # la borne basse mord l'année du passage
], ids=['hausse', 'baisse', 'taux_reduits', 'borne_haute', 'borne_basse'])
def test_l_annee_qui_suit_le_passage_ne_porte_rien_de_la_tva(ecart_production, precedente, entrees):
    """Deux moteurs au même état ; l'un porte une mesure permanente dont le passage tombe l'année 1 : l'année 2,
    leurs inflations sont égales et la part de TVA est nulle au bit, borne mordue ou non l'année 1. Quand la borne
    mord, la part de l'année 1 est ce que la borne laisse passer, moins que le passage direct, et le reste est
    perdu : il ne revient pas les années suivantes."""
    avec, sans = BudgetSimulatorV45(periods=1), BudgetSimulatorV45(periods=1)
    for sim in (avec, sans):
        sim.inflation_precedente, sim.inflation_part_tva = precedente, 0.0
    etat = dict(output_gap=ecart_production, annee_pass_through_tva=1)
    pi1 = avec.calculate_inflation(1, _etat(**etat, **entrees))
    pi1_sans = sans.calculate_inflation(1, _etat(**etat))
    part1 = avec.inflation_part_tva
    assert part1 == pytest.approx(pi1 - pi1_sans, abs=1e-15) and part1 != 0.0
    if abs(ecart_production) > 0.01:
        direct = repercussion(entrees['tva_impact']) * entrees['tva_impact']
        assert pi1 in (-0.003, 0.030) and 0 < part1 / direct < 1, (pi1, part1, direct)   # la borne a mordu
    pi2 = avec.calculate_inflation(2, _etat(**etat, **entrees))    # mesure permanente, aucun nouveau passage
    pi2_sans = sans.calculate_inflation(2, _etat(**etat))
    assert pi2 == pytest.approx(pi2_sans, abs=1e-15)
    assert avec.inflation_part_tva == 0.0
