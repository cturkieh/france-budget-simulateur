"""v0.6.8 — indice de pouvoir d'achat RDB-moteur, dans le moteur complet.

Les 9 tests RED du diagnostic (commit 37db8ba, docs/plans/v068-pouvoir-achat.md
du dépôt parent) mesuraient la part « micro » de la variation de l'ancien
indice (variation − croissance, capturée à l'entrée de `_borner_variation`).
Cette grandeur n'existe plus : l'indice est désormais un NIVEAU, RDB des
ménages / prix de la consommation / UC (engine/rdb.py). Chaque défaut prouvé
est donc re-testé dans la définition B, sur la même identité comptable :

- l'année d'entrée en vigueur (2026), la croissance, l'inflation et la masse
  salariale publique ne réagissent pas encore aux mesures : l'écart d'indice
  au statu quo est l'effet DIRECT, comparable aux euros que le levier déplace.
  Jusqu'au lot 6, l'impulsion budgétaire était laguée d'un an ; depuis, elle
  agit l'année même et ces bancs tournent dans le laboratoire des effets
  directs (``tests/effets_directs.py`` : multiplicateurs nuls), qui rend à
  l'année d'entrée 2026 l'état du moteur d'avant le lot (au bit, colonne
  « Multiplicateur » à part ; mode historique, celui de ces bancs) ;
- l'indice d'une année ne lit que les montants de cette année (aucune
  composition, aucune atténuation calendaire), vérifié sur la décomposition
  non arrondie `sim._rdb_trace`.
"""
import logging

import pytest

import budget_simulator.constants as C
from budget_simulator.constants import (
    CROISSANCE_UC_ANNUELLE,
    HANDLER_FAILED_KEY,
    PART_NETTE_REMUNERATIONS_APU,
    PIB_BASE_2025_MD_EUR,
    REPERCUSSION_BAISSE_FISCALITE_INDIRECTE,
    REPERCUSSION_HAUSSE_FISCALITE_INDIRECTE,
    TAUX_EPARGNE_MENAGES_2025,
)
from budget_simulator.engine import paie_publique as paie_publique_module
from budget_simulator.engine import rdb as rdb_module
import budget_simulator.handlers.montaigne as MT
from budget_simulator.handlers._types import canaux_menages
from budget_simulator.simulator import BudgetSimulatorV45
from effets_directs import SansRetroactionKeynesienne

PA = "Pouvoir d'Achat"
AN1 = 2026


def _run(mesures, periods=10, complet=False):
    """(simulateur, impacts par année {année: {mesure: impacts}}) — non arrondi.
    Laboratoire des effets directs (lot 6) : aucune rétroaction keynésienne ;
    ``complet=True`` pour une propriété du moteur complet (croissance induite
    par les mesures comprise)."""
    sim = (BudgetSimulatorV45 if complet else SansRetroactionKeynesienne)(
        periods=periods, mesures=mesures)
    _, _, rapport = sim.simulate()
    impacts = {an['Année']: an for an in rapport['measure_impacts_by_year']}
    return sim, impacts


@pytest.fixture(scope='module')
def statu_quo():
    return _run({})[0]._rdb_trace


def _ecart_an1(trace, sq):
    """Écart relatif d'indice au statu quo en 2026 (effet direct)."""
    return trace[AN1].indice / sq[AN1].indice - 1


def _standalone(nom):
    import pathlib
    import sys
    sys.path.insert(0, str(pathlib.Path(__file__).parent / 'snapshots'))
    from coverage_scenarios import build_standalone_scenarios
    return build_standalone_scenarios()[nom]


def _conso(an):
    return (1 - TAUX_EPARGNE_MENAGES_2025) * an.rdb_base


def _base_publique_reelle(t):
    """Masse publique de base déflatée par le DÉFLATEUR (le coin fiscal indirect
    est un effet prix des mesures, pas un effet sur la base)."""
    deflateur = t.prix / (1 + t.coin_indirect / _conso(t))
    return (t.rdb_base - t.rdb_prive) / deflateur


# --- Les 9 défauts du diagnostic, re-testés en définition B -----------------

def test_tva_taux_normal_repercussion_sourcee(statu_quo):
    """+1 pt de TVA : la base du handler EST la consommation des ménages
    (0,53 × PIB), donc chaque euro de recette pèse sur elle — identité entre
    le chemin budgétaire (recettes) et le chemin prix : coin = 1,0 (hausse
    répercutée en entier) × 1,0 (part ménages) × Δrecettes, prix + Δrecettes / C.
    v0.6.7 : τ implicite 0,22 (−0,2 %/pt fixe) ; v0.6.8 avant revue : la part
    0,56 (TVA TOTALE) réduisait deux fois une recette déjà « ménages »."""
    sim, impacts = _run({'tva_rate': {'taux': 0.21}})
    an = sim._rdb_trace[AN1]
    assert an.rdb_base == pytest.approx(statu_quo[AN1].rdb_base, rel=1e-12)
    delta_rec = impacts[AN1]['tva_rate']['recettes']
    assert delta_rec > 5.0
    assert an.coin_indirect == pytest.approx(1.0 * 1.0 * delta_rec, rel=1e-12)
    hausse_prix = an.prix / statu_quo[AN1].prix - 1
    assert hausse_prix == pytest.approx(delta_rec / _conso(an), rel=1e-9)
    assert _ecart_an1(sim._rdb_trace, statu_quo) == pytest.approx(1 / (1 + hausse_prix) - 1)


@pytest.mark.parametrize('mesures, mesure, part, tau', [
    # TVA énergie : base = TOUTE la consommation d'électricité et de gaz (120
    # Md€, entreprises comprises) → part de la TVA nette sur la consommation
    # des ménages, DG Trésor 2022 via Sénat n° 942 : 0,651 × 0,86 ; baisse.
    ({'tva_energie': {'taux': 0.055}}, 'tva_energie', 0.651 * 0.86, 0.5),
    # Taxe carbone : recette TOTALE → part payée par les ménages, 5,3 Md€ sur
    # 8,2 Md€ de composante carbone en 2019 (CGE, « Les outils de régulation
    # économique du carbone », § 5.6) ; hausse.
    ({'transition_ecologique': {'taxe_carbone': 100.0}}, 'transition_ecologique',
     5.3 / 8.2, 1.0),
])
def test_fiscalite_indirecte_part_menages_par_handler(statu_quo, mesures, mesure, part, tau):
    """Revue passe 1, M2 : la part ménages dépend de la BASE de chaque handler,
    posée ici à la main depuis la source : coin = τ × part × recette du levier."""
    sim, impacts = _run(mesures)
    i = impacts[AN1][mesure]
    recette = i['recettes']   # 2026, sans investissement : la recette fiscale seule
    assert abs(recette) > 1.0
    assert sim._rdb_trace[AN1].coin_indirect == pytest.approx(tau * part * recette, rel=1e-9)


@pytest.mark.parametrize('nom', ['impots_production', 'impot_revenu',
                                 'cotisations_salariales', 'csg', 'tva_energie',
                                 'point_indice'])
def test_aucun_levier_ne_transmet_plus_que_ses_euros(statu_quo, nom):
    """|ΔPA| ≤ |Δ euros du levier| / assiette (RDB, ou consommation pour un
    prélèvement indirect) : transmission ≤ 100 %. v0.6.7 : impôts de
    production 160 %, point d'indice 144 %, IR 142 %, cotisations 133 %, TVA
    énergie 133 %, CSG 111 % (borne indulgente RDB = 1 600 Md€)."""
    mesures = ({'fonction_publique': {'point_indice': 3.0}} if nom == 'point_indice'
               else _standalone(nom))
    sim, impacts = _run(mesures)
    an = sim._rdb_trace[AN1]
    mesure = 'fonction_publique' if nom == 'point_indice' else nom
    imp = impacts[AN1][mesure]
    euros = abs(imp.get('recettes', 0.0) - imp.get('depenses', 0.0))
    assert euros > 0.1, 'levier sans euros en 2026 : test sans objet'
    assiette = _conso(an) if nom == 'tva_energie' else an.rdb_base
    ecart = abs(_ecart_an1(sim._rdb_trace, statu_quo))
    assert ecart <= euros / assiette * 1.001, (
        f"PA {ecart:.4%} > borne comptable {euros / assiette:.4%} "
        f"(Δ = {euros:.1f} Md€, transmission {ecart / (euros / assiette):.0%})")


# Levier porteur du canal posé à la main. Pour ``prestations``, un levier de
# TRANSFERT : depuis le lot 5e, le canal ``prestations`` d'un levier qui n'est
# pas de transfert est une part de sa dépense, lue par la croissance (flux au
# traitement des transferts) ; posé sans euro budgétaire sur un tel levier, il
# créerait deux flux opposés. Sur un levier de transfert, seul l'indice le lit.
# Re-déclaré le 23/11/2026 (lot L2, correctif après réfutation) : un levier de transfert dont la prestation est
# EXONÉRÉE de prélèvements sociaux (ASU : nature déclarée, taux 0, engine/prelevements_prestations.py), pour que
# seul l'indice le lise encore ; un levier à composition (prestations aux ménages) doit déclarer le montant de son
# retour, et un levier sans nature déclarée qui émet une prestation est un levier en échec.
_PORTEUR = {'prestations': ('asu', {'asu_activation': 1})}
_PORTEUR_PAR_DEFAUT = ('impot_revenu', {'taux_superieur': 0.5})


def _niveau_constant(monkeypatch, **canaux):
    """Simulation où un levier émet, chaque année dès 2026, un canal ménages
    CONSTANT posé à la main, sans aucun euro budgétaire : la macro (PIB,
    déflateur) reste celle du statu quo, seul l'indice peut bouger."""
    levier, params = _PORTEUR.get(next(iter(canaux), None), _PORTEUR_PAR_DEFAUT)
    sim = BudgetSimulatorV45(periods=10, mesures={levier: params})

    def _constant(measure, params, year, gdp, inflation, unemployment):
        return 0.0, 0.0, {'menages': canaux_menages(**canaux)}

    monkeypatch.setitem(sim.measure_handlers, levier, _constant)
    df, _, _ = sim.simulate()
    return sim._rdb_trace, df.set_index('Année')['PIB']


@pytest.mark.parametrize('canal, montant, effet_rdb', [
    ('prestations', 10.0, 10.0),
    ('prelevements_directs', 10.0, -10.0),
    ('salaires_prives', 10.0, 10.0),
])
def test_un_niveau_permanent_ne_compose_pas(monkeypatch, statu_quo, canal, montant, effet_rdb):
    """Un même montant chaque année (10 Md€, posé à la main) déplace l'indice
    de la même fraction du RDB de base CHAQUE année : ni composition d'une
    année sur l'autre (v0.6.7 : rabot de 7,5 %, 8 années stables, micro cumulé
    −4,50 %), ni atténuation calendaire à partir de 2027 (v0.6.7 : × 0,5 selon
    l'année). Propriété indépendante des handlers."""
    trace, pib = _niveau_constant(monkeypatch, **{canal: montant})
    _, pib_sq = _niveau_constant(monkeypatch)
    for an in range(2026, 2036):
        assert pib[an] == pytest.approx(pib_sq[an], rel=1e-12), an   # macro intacte
        ecart = trace[an].indice / statu_quo[an].indice - 1
        assert ecart == pytest.approx(effet_rdb / statu_quo[an].rdb_base, rel=1e-9), an


def test_un_prix_permanent_ne_compose_pas(monkeypatch, statu_quo):
    """Même propriété par les prix : +10 Md€ de fiscalité indirecte des ménages
    chaque année (répercussion complète d'une hausse) → prix × (1 + 10 / C(t)),
    sans cumul."""
    trace, _ = _niveau_constant(monkeypatch, prelevements_indirects=10.0)
    for an in range(2026, 2036):
        conso = (1 - 0.179) * statu_quo[an].rdb_base
        assert trace[an].prix / statu_quo[an].prix == pytest.approx(1 + 10.0 / conso, rel=1e-12), an


# --- Arbitrages du mainteneur (v0.6.8) ---------------------------------------

@pytest.mark.parametrize('nom', ['impots_production', 'impot_societes',
                                 'cotisations_patronales', 'niches_sociales_tge',
                                 'exonerations_salaires', 'taxe_superprofits'])
def test_impots_entreprises_sans_effet_direct(statu_quo, nom):
    """Arbitrage 1 : un impôt sur les entreprises n'a AUCUN effet direct sur le
    pouvoir d'achat ; il passe par la croissance et l'emploi. En 2026 la
    croissance n'a pas encore réagi : indice identique au statu quo."""
    sim, impacts = _run(_standalone(nom))
    assert any(abs(imp.get(nom, {}).get('recettes', 0.0)) > 0.1 for imp in impacts.values())
    for an, decomposition in sim._rdb_trace.items():
        assert decomposition.effet_mesures == 0.0 and decomposition.coin_indirect == 0.0, an
    assert sim._rdb_trace[AN1].indice == pytest.approx(statu_quo[AN1].indice, rel=1e-12)


@pytest.mark.parametrize('mesures', [
    {'fonction_publique': {'effectifs': 60_000}},
    {'education': {'enseignants': 20_000, 'budget': 70}},
    {'recherche_publique': {'budget': 18}},
    {'transition_ecologique': {'investissement': 10, 'renovation': 5}},
])
def test_depense_publique_sans_effet_direct(statu_quo, mesures):
    """Arbitrage 2 : investissement, rénovation, recherche, budget de l'éducation, postes comptés en
    volume — aucun effet direct, par la croissance seulement. Règle unique de la paie publique
    (arbitrages du mainteneur du 17/11/2026) : un poste rendu dans un service individuel (tous les postes
    d'enseignants, la part ``PART_SERVICES_INDIVIDUELS_FP`` des postes de la fonction publique) est compté
    comme un prix, exactement comme une hausse de salaire : sa part au canal ``remunerations_publiques``
    a l'effet direct d'une rémunération (part nette), et rien d'autre n'en a. En 2026, sans canal, indice
    identique au statu quo."""
    sim, impacts = _run(mesures)
    for an, d in sim._rdb_trace.items():
        canal = sum(float((v.get('menages') or {}).get('remunerations_publiques', 0) or 0)
                    for k, v in impacts[an].items() if k != 'Année' and isinstance(v, dict))
        assert d.effet_mesures == pytest.approx(PART_NETTE_REMUNERATIONS_APU * canal, rel=1e-12, abs=1e-12), an
    if 'education' in mesures and mesures['education'].get('enseignants'):
        assert any(d.effet_mesures > 0 for d in sim._rdb_trace.values()), 'non-vacuité : postes en prix'
    if not any(k in mesures for k in ('education', 'fonction_publique')):
        assert all(d.effet_mesures == 0.0 for d in sim._rdb_trace.values())
    if sim._rdb_trace[AN1].effet_mesures == 0.0:
        assert sim._rdb_trace[AN1].indice == pytest.approx(statu_quo[AN1].indice, rel=1e-12)


def test_point_d_indice_compte_une_fois_a_sa_part_nette(statu_quo):
    """Arbitrage 2, exception : le point d'indice est un revenu des agents en
    place, compté UNE fois à sa part nette (n ≈ 0,535) ; la masse salariale
    publique de base suit la dépense organique, pas la croissance."""
    sim, impacts = _run({'fonction_publique': {'point_indice': 3.0}})
    cout = impacts[AN1]['fonction_publique']['depenses']
    an = sim._rdb_trace[AN1]
    assert an.effet_mesures == pytest.approx(PART_NETTE_REMUNERATIONS_APU * cout, rel=1e-12)
    assert _ecart_an1(sim._rdb_trace, statu_quo) == pytest.approx(
        PART_NETTE_REMUNERATIONS_APU * cout / an.rdb_base, rel=1e-9)


def test_tva_hausse_et_baisse_asymetriques(statu_quo):
    """Arbitrage 3 : une baisse de TVA est répercutée moitié moins qu'une
    hausse (τ− / τ+ = 0,5, Benzarti et al. 2020), à euros égaux."""
    taus = {}
    for taux in (0.21, 0.19):
        sim, impacts = _run({'tva_rate': {'taux': taux}})
        taus[taux] = sim._rdb_trace[AN1].coin_indirect / impacts[AN1]['tva_rate']['recettes']
    assert taus[0.21] == pytest.approx(1.0, rel=1e-12)
    assert taus[0.19] == pytest.approx(0.5, rel=1e-12)


def test_prelevement_direct_symetrique(statu_quo):
    """Un prélèvement direct est symétrique : ±1 pt de CSG déplace l'indice de
    ±Δ€ / RDB, au même coefficient (aucune asymétrie sans source)."""
    ecarts = {}
    for taux in (0.087, 0.107):
        sim, impacts = _run({'csg': {'taux': taux}})
        delta = impacts[AN1]['csg']['recettes']
        ecarts[taux] = _ecart_an1(sim._rdb_trace, statu_quo) / (-delta / sim._rdb_trace[AN1].rdb_base)
    assert ecarts[0.087] == pytest.approx(1.0, rel=1e-9)
    assert ecarts[0.107] == pytest.approx(1.0, rel=1e-9)


# --- Formule exacte et ancrage INSEE -----------------------------------------

def test_formule_exacte_rejouee(monkeypatch):
    """La formule publiée (METHODOLOGIE § Indice de pouvoir d'achat), rejouée de bout en
    bout sur un programme mixte à partir des SORTIES publiques (colonnes PIB,
    Déflateur, RDB_Ménages_Md€ et impacts par mesure de l'API) : canaux € de
    l'année, prix = déflateur × coin fiscal, indice par UC. Remplace les tests
    de la formule v0.6.7 (croissance + Σ coefficients × 0,5 après 2026). Lot 5d : le
    déflateur de la formule est le déflateur INTERNE ; le déflateur publié porte en plus
    l'effet prix des rémunérations publiques (ici la part « agents publics » du SMIC),
    qu'on retire depuis les sorties publiées : D = Déflateur × (PIB − coût) / PIB, coût =
    Σ des canaux ``remunerations_publiques`` de l'année au coût employeur (règle unique de la paie
    publique : la part « agents publics » du SMIC, lue au brut, y est portée au coût employeur,
    ``facteur_cout_employeur``). Re-déclaré le 23/11/2026 (lot L2, arbitrage du mainteneur du
    18/11/2026) : les prestations des canaux comptent nettes de leurs prélèvements sociaux
    (``prelevements_prestations.canaux_nets`` : pensions et baisse de prestations du SMIC).
    Re-déclaré le 24/11/2026 (réfutation du 23/11/2026, constat E4 ; arbitrage du mainteneur du
    23/11/2026, TVA comptée une fois) : le prix de la consommation lit le déflateur interne HORS de
    la part de la TVA dans le prix du PIB, D / F, F = colonne publiée ``Part_TVA_Prix_PIB`` du détail
    (le programme relève le taux normal : F > 1 dès 2027) ; toujours depuis les seules sorties
    publiques, jamais la trace interne du moteur."""
    import budget_simulator.engine.orchestrator as orch
    from budget_simulator.engine.prelevements_prestations import canaux_nets
    monkeypatch.setattr(orch, 'round', lambda x, n=None: float(x), raising=False)
    mesures = {'tva_rate': {'taux': 0.22}, 'retraites': {'indexation': 0.8},
               'impot_revenu': {'taux_superieur': 0.50}, 'smic': {'montant_brut': 1900}}
    sim = BudgetSimulatorV45(periods=10, mesures=mesures)
    df, det, rapport = sim.simulate()
    df, det = df.set_index('Année'), det.set_index('Année')
    for i, an in enumerate(range(2025, 2036)):
        leviers = [(k, canaux_nets(k, v)) for k, v in rapport['measure_impacts_by_year'][i].items()
                   if k != 'Année' and 'menages' in v]
        canaux = [c for _k, c in leviers]
        effet = sum(rdb_module.effet_revenu_md_eur(c) for c in canaux)
        coin = sum(rdb_module.coin_indirect_md_eur(c) for c in canaux)
        cout = sum(paie_publique_module.facteur_cout_employeur(k) * float(c.get('remunerations_publiques', 0) or 0)
                   for k, c in leviers)
        deflateur_interne = det.loc[an, 'Déflateur'] * (df.loc[an, 'PIB'] - cout) / df.loc[an, 'PIB']
        part_tva = det.loc[an, 'Part_TVA_Prix_PIB']
        rdb = det.loc[an, 'RDB_Ménages_Md€']
        base = rdb - effet
        prix = deflateur_interne / part_tva * (1 + coin / ((1 - TAUX_EPARGNE_MENAGES_2025) * base))
        attendu = (100 * rdb / rdb_module.RDB_MENAGES_2025_MD_EUR / prix
                   / (1 + CROISSANCE_UC_ANNUELLE) ** i)
        assert df.loc[an, PA] == pytest.approx(attendu, rel=1e-12), an
        assert det.loc[an, 'Prix_Consommation'] == pytest.approx(prix, rel=1e-12), an
    assert det.loc[2030, 'RDB_Effet_Mesures_Md€'] != 0
    # Le rejeu porte bien sur une part non triviale (sinon F = 1 ne prouverait rien).
    assert det.loc[2030, 'Part_TVA_Prix_PIB'] > 1.004


@pytest.mark.parametrize('annee_debut', [None, 2028])
def test_part_tva_prix_pib_publiee(annee_debut):
    """Colonne ``Part_TVA_Prix_PIB`` du détail (réfutation du 23/11/2026, constat E4) : 1,0 EXACTEMENT chaque
    année sans changement de TVA (aucune mesure ; programme sans TVA), > 1 après une hausse du taux normal, < 1
    après une baisse, à partir de l'année qui suit l'entrée en vigueur."""
    kw = {'periods': 10} if annee_debut is None else {'periods': 10, 'annee_debut': annee_debut}
    sans = {'retraites': {'indexation': 0.8}, 'impot_revenu': {'taux_superieur': 0.50}}
    for mesures in ({}, sans):
        _, det, _ = BudgetSimulatorV45(mesures=mesures, **kw).simulate()
        assert 'Part_TVA_Prix_PIB' in det.columns
        assert all(v == 1.0 for v in det['Part_TVA_Prix_PIB']), mesures
    entree = 2026 if annee_debut is None else annee_debut
    for taux, signe in ((0.21, 1), (0.19, -1)):
        _, det, _ = BudgetSimulatorV45(mesures={'tva_rate': {'taux': taux}}, **kw).simulate()
        det = det.set_index('Année')
        assert det.loc[entree, 'Part_TVA_Prix_PIB'] == 1.0
        assert signe * (det.loc[entree + 1, 'Part_TVA_Prix_PIB'] - 1) > 0, taux


def test_inflation_neutre_sur_le_revenu_de_base(monkeypatch):
    """Deux inflations (0,5 % et 3 %) : la part privée RÉELLE vaut exactement sa
    part 2025 × l'indice du PIB réel, et la part publique RÉELLE suit son seul
    volume tendanciel (0,6 %/an) — l'inflation ne touche le revenu de base qu'à
    travers la croissance réelle. (Constat du réfuteur v0.6.8 : indexée sur la
    catégorie de dépense organique, la masse publique perdait 1,3 % réel l'année
    d'une hausse d'inflation et suivait l'écart de production.)"""
    import budget_simulator.engine.orchestrator as orch
    monkeypatch.setattr(orch, 'round', lambda x, n=None: float(x), raising=False)

    class _Inflation(BudgetSimulatorV45):
        pi = 0.0

        def calculate_inflation(self, year, economic_state):
            return self.pi

    pub = rdb_module.REMUNERATIONS_PUBLIQUES_NETTES_2025_MD_EUR
    prive_2025 = rdb_module.RDB_MENAGES_2025_MD_EUR - pub
    for pi in (0.005, 0.03):
        sim = type('_I', (_Inflation,), {'pi': pi})(periods=10, mesures={})
        _, det, _ = sim.simulate()
        pib_reel = det.set_index('Année')['PIB_Réel_Base2025']
        volume = 1 + sim.spending_growth_rates['masse_salariale']
        for i, (an, t) in enumerate(sim._rdb_trace.items()):
            assert t.rdb_prive / t.prix == pytest.approx(
                prive_2025 * pib_reel[an] / pib_reel[2025], rel=1e-12), (pi, an)
            assert (t.rdb_base - t.rdb_prive) / t.prix == pytest.approx(
                pub * volume ** i, rel=1e-12), (pi, an)


def test_masse_publique_de_base_identique_entre_scenarios(statu_quo):
    """Arbitrage 2 : la masse salariale publique de base, en réel, ne dépend
    d'aucune mesure (ni de la croissance qu'elles induisent) — seuls les canaux
    de rémunération la déplacent. Vérifié sur les dix scénarios publiés."""
    import pathlib
    import sys
    sys.path.insert(0, str(pathlib.Path(__file__).parent / 'snapshots'))
    from run_scenarios_full import SCENARIOS, pour_le_mode
    for nom, mesures in SCENARIOS.items():
        # Mode historique : mesures telles que le mode les accepte (release P).
        trace = _run(pour_le_mode(mesures), complet=True)[0]._rdb_trace
        for an, t in trace.items():
            assert _base_publique_reelle(t) == pytest.approx(
                _base_publique_reelle(statu_quo[an]), rel=1e-12), (nom, an)


def test_ancrage_statu_quo_tendance_longue_insee():
    """Ancrage 1 (tendance) : sans mesure, le pouvoir d'achat par UC croît en
    moyenne de 0,0 à 1,0 %/an sur 2026-2035 — INSEE : +0,4 %/an en 2011-2019
    (« La consommation des ménages en 2025 », fig. 3), +0,5 %/an depuis 2010
    (France portrait social 2025). Tolérance explicite ±0,5 pt autour de 0,5."""
    sim, _ = _run({})
    pa = [t.indice for t in sim._rdb_trace.values()]
    moyenne = ((pa[-1] / pa[0]) ** (1 / (len(pa) - 1)) - 1) * 100
    assert 0.0 <= moyenne <= 1.0, f"{moyenne:.2f} %/an"


def test_ancrage_statu_quo_2026_ordre_de_grandeur_insee():
    """Ancrage 2 (année 1) : INSEE, Note de conjoncture de juin 2026, pouvoir
    d'achat par UC 2026 −0,7 % (après −0,7 % en 2025). Le statu quo du moteur
    sert +0,8 % : l'indice suit le PIB réel par UC (identité vérifiée ici à
    0,15 pt près), et la croissance 2026 du moteur (1,24 %) comme son déflateur
    (1,34 %) précèdent le choc énergétique documenté par l'INSEE en juin 2026
    (inflation +2,4 % sur un an en mai). L'écart vient donc de la MACRO de
    l'année, pas du passage au RDB. Tolérance explicite : 1,6 pt — question
    ouverte (recalage 2026 de la croissance et de l'inflation, release dédiée :
    il bougerait toutes les colonnes)."""
    sim = BudgetSimulatorV45(periods=10, mesures={})
    df, _, _ = sim.simulate()
    pa_uc_2026 = (sim._rdb_trace[2026].indice / 100 - 1) * 100
    croissance = df.set_index('Année').loc[2026, 'Croissance %']
    assert pa_uc_2026 == pytest.approx(croissance - CROISSANCE_UC_ANNUELLE * 100, abs=0.15)
    assert abs(pa_uc_2026 - (-0.7)) <= 1.6, f"{pa_uc_2026:+.2f} % vs INSEE −0,7 %"


# --- Contrat : zéro échec silencieux ----------------------------------------

def test_handler_sans_canaux_menages_echoue_bruyamment(monkeypatch, caplog):
    """Un handler qui déplace des euros sans dire lesquels touchent les ménages
    serait compté nul sans le dire : il échoue (ERROR + HANDLER_FAILED_KEY en
    tolérant)."""
    monkeypatch.delenv('BUDGETLAB_STRICT', raising=False)
    sim = BudgetSimulatorV45(periods=2, mesures={'impot_revenu': {'taux_superieur': 0.5}})

    def _sans_canaux(measure, params, year, gdp, inflation, unemployment):
        return 0.0, 5.0, {'recettes': 5.0}

    monkeypatch.setitem(sim.measure_handlers, 'impot_revenu', _sans_canaux)
    with caplog.at_level(logging.ERROR):
        _, _, rapport = sim.simulate()
    assert rapport['measure_impacts_by_year'][1]['impot_revenu'][HANDLER_FAILED_KEY] is True
    assert any('sans canaux ménages' in r.getMessage() for r in caplog.records)


# --- Constats du réfuteur v0.6.8 et leviers dans les deux sens ---------------

@pytest.mark.parametrize('mesures', [
    {'rabot_uniforme': {'taux_reduction': 0.08, 'exclure_dette': 1,
                        'exclure_defense': 1, 'exclure_ue': 1}},
    {'fonction_publique': {'point_indice': 5.0}},
    {'sante': {'effort_hopital': 15, 'effort_ambu': 20, 'effort_prev_org': 10}},
])
def test_constats_1_2_masse_publique_de_base_insensible_aux_mesures(statu_quo, mesures):
    """Réfuteur v0.6.8, constats 1-2 (RED sur 403c549) : indexée sur la catégorie
    de dépense organique, la masse publique de base suivait l'écart de
    production (volume) et l'inflation passée (prix) — rabot 8 % : −16,4 Md€
    nominaux en 2035 ; point d'indice +5 : +2,35 Md€ en 2035 EN PLUS de son
    canal. Désormais identique en réel au statu quo, chaque année."""
    trace = _run(mesures, complet=True)[0]._rdb_trace
    for an, t in trace.items():
        assert _base_publique_reelle(t) == pytest.approx(
            _base_publique_reelle(statu_quo[an]), rel=1e-12), an


def test_constat_5_canal_sans_contrepartie_budgetaire_plafonne(monkeypatch):
    """Réfuteur v0.6.8, constat 5 : un canal ménages sans dépense ni recette
    échappait au plafond de 5 % du PIB par mesure. Il est borné, avec l'avis.
    Re-déclaré le 23/11/2026 (lot L2, correctif après réfutation) : porté par l'ASU (prestation exonérée de
    prélèvements sociaux, nature déclarée) et non plus par l'impôt sur le revenu, levier sans nature déclarée
    pour une prestation, désormais en échec s'il en émet une (engine/prelevements_prestations.py)."""
    sim = BudgetSimulatorV45(periods=2, mesures={'asu': {'asu_activation': 1}})

    def _sans_budget(measure, params, year, gdp, inflation, unemployment):
        return 0.0, 0.0, {'menages': canaux_menages(prestations=1.0e6)}

    monkeypatch.setitem(sim.measure_handlers, 'asu', _sans_budget)
    df, _, rapport = sim.simulate()
    pib_2026 = df.set_index('Année').loc[2026, 'PIB']
    assert sim._rdb_trace[2026].effet_mesures == pytest.approx(0.05 * pib_2026, rel=1e-3)
    assert any('plafonné à 5 % du PIB' in w for w in rapport['warnings'])


def test_constat_5_rdb_de_base_non_positif_leve():
    with pytest.raises(ValueError):
        rdb_module.rdb_annee({}, 0.0, 2900.0, 1.0, 0.0, 1)


def _canal_et_trace(mesures, mesure, canal):
    sim, impacts = _run(mesures)
    return sim._rdb_trace, {an: imp[mesure] for an, imp in impacts.items() if mesure in imp}


@pytest.mark.parametrize('plafonnement', [0.5, 0.65, 0.7])
def test_asu_identite_et_signe(plafonnement):
    """ASU : transfert = effort × montée en charge + recours (identité),
    toujours ≥ 0 (le handler n'a pas de barème moins généreux que l'actuel :
    effort ∈ [0 ; 2] Md€ sur le domaine) ; l'indice le lit tel quel."""
    from budget_simulator.constants import asu_cout_recours_md_eur, asu_effort_perenne_md_eur
    from budget_simulator.handlers._phasing import asu_phasing
    mesures = {'asu': {'asu_activation': 1, 'asu_plafonnement': plafonnement}}
    trace, imp = _canal_et_trace(mesures, 'asu', 'prestations')
    for an, i in imp.items():
        ph = asu_phasing(mesures, an)
        attendu = asu_effort_perenne_md_eur(plafonnement) * ph + asu_cout_recours_md_eur(ph)
        assert i['menages']['prestations'] == pytest.approx(attendu, abs=1e-12), an
        assert i['menages']['prestations'] >= 0
        assert trace[an].effet_mesures == pytest.approx(attendu, abs=1e-12), an


# Indexation et durée seules : âge à la loi (clé « la loi » ; re-déclaré le 23/11/2026, sans âge le bloc porte le
# gel de 62,75, dont le coût l'emporte sur une durée de 44 ans dès 2033).
@pytest.mark.parametrize('params, signe', [
    ({'indexation': 0.8, 'age_suit_la_loi': 1}, -1), ({'indexation': 1.2, 'age_suit_la_loi': 1}, +1),
    ({'age_depart': 64.0}, -1), ({'age_depart': 61.0}, +1),
    ({'duree_cotisation': 44.0, 'age_suit_la_loi': 1}, -1), ({'duree_cotisation': 41.0, 'age_suit_la_loi': 1}, +1),
])
def test_retraites_deux_sens(statu_quo, params, signe):
    """Retraites : pensions non versées (ou versées en plus) = la dépense du
    levier, chaque année (identité), de signe attendu dans les deux sens ;
    l'année où le canal s'ouvre, l'écart d'indice au statu quo est −Δ€/RDB
    (le revenu d'activité des seniors maintenus en emploi passe par la
    croissance, laguée). Re-déclaré le 23/11/2026 (lot L2, arbitrage du mainteneur
    du 18/11/2026) : le revenu disponible compte la pension NETTE de sa CSG,
    (1 − C.TAUX_PRELEVEMENTS_PENSIONS) × la dépense."""
    sim, impacts = _run({'retraites': params})
    actives = [an for an, i in impacts.items()
               if abs(i.get('retraites', {}).get('depenses', 0.0)) > 1e-9]
    assert actives, 'levier sans effet : test sans objet'
    for an in actives:
        i = impacts[an]['retraites']
        assert i['menages']['prestations'] == pytest.approx(i['depenses'], rel=1e-12), an
        assert sim._rdb_trace[an].effet_mesures == pytest.approx(
            (1.0 - C.TAUX_PRELEVEMENTS_PENSIONS) * i['depenses'], rel=1e-12), an
        assert signe * i['menages']['prestations'] > 0, an


@pytest.mark.parametrize('intensite', [-0.3, 0.3])
def test_fiscalite_patrimoine_deux_sens(statu_quo, intensite):
    """IFI + part ménages de la foncière (impôts courants des ménages) entrent
    au RDB, pas les droits de succession (transfert en capital, INSEE) ni la
    foncière des entreprises (arbitrage 1) ; signe opposé à l'intensité,
    symétrique."""
    sim, impacts = _run({'fiscalite_patrimoine': {'intensite': intensite}})
    i = impacts[AN1]['fiscalite_patrimoine']
    # À la main, depuis la source (Insee, comptes nationaux 2025, tableau 3.217 ;
    # lot 3) : IFI 2,714 Md€ + taxe foncière payée par les ménages 27,015 Md€
    # (sur 44,179 ; le reste est payé surtout par les entreprises — revue passe
    # 1, L3) ; successions et donations 21,052 Md€ exclues (transfert en capital ;
    # arbitrage du mainteneur). L'assiette
    # suit le PIB nominal depuis 2025 (indice de l'année).
    indice = sim._pib_nominal_par_annee[AN1] / PIB_BASE_2025_MD_EUR
    assert i['recettes'] == pytest.approx((2.714 + 21.052 + 44.179) * intensite * indice, rel=1e-12)
    assert i['menages']['prelevements_directs'] == pytest.approx(
        intensite * (2.714 + 27.015) * indice, rel=1e-12)
    ecart = _ecart_an1(sim._rdb_trace, statu_quo)
    assert ecart == pytest.approx(-i['menages']['prelevements_directs']
                                  / sim._rdb_trace[AN1].rdb_base, rel=1e-9)
    assert ecart * intensite < 0


# Part EN ESPÈCES de chaque catégorie de prestations du rabot, posée À LA MAIN
# depuis les sources (pas depuis le code) : pensions, allocations chômage et
# minima sociaux sont des revenus ; la santé est un transfert EN NATURE (hors
# RDB, comme dans le levier santé) ; « dépendance » (APA + AAH, 35 Md€) n'est
# en espèces que pour l'AAH, 15,9 Md€ en 2025 (Sénat, avis PLF 2025 n° 147
# t. V) — l'APA est une prestation en nature (DREES).
_PART_ESPECES_ATTENDUE = {'retraites': 1.0, 'chomage': 1.0, 'minima_sociaux': 1.0,
                          'dependance': 15.9 / 35.0, 'sante': 0.0}


@pytest.mark.parametrize('taux', [0.05, 0.10])
def test_rabot_details_coupes(taux):
    """Rabot uniforme : seules les coupes de prestations EN ESPÈCES entrent au
    RDB, au montant de l'année (recalculé depuis les masses nominales du
    moteur et les parts posées à la main) ; linéaire dans le taux. Lot 3 :
    assiette en euros de l'année, défense de la note (2,7 % du PIB) retirée au
    prorata des catégories autres que l'équipement, contribution à l'UE hors de
    l'assiette de « autres »."""
    sim = BudgetSimulatorV45(periods=1, mesures={'rabot_uniforme': {'taux_reduction': taux}})
    _, _, rapport = sim.simulate()
    canal = rapport['measure_impacts_by_year'][1]['rabot_uniforme']['menages']['prestations']
    phasing_2026 = 0.5
    # Re-déclaré le 23/11/2026 (nouveau découpage des lignes) : masses de l'assiette EN ATTENTE du rabot (question
    # Q2 du plan de la vague du moteur), les treize lignes de la version 0.9.1 × facteur organique de la ligne
    # homonyme × indice de prix ; jusque-là, les masses des lignes du moteur, qui étaient ces mêmes lignes.
    indice = sim.indice_prix_depenses()
    masses = {c: b * sim._spending_factors[c] * indice for c, b in MT.ASSIETTES_RABOT_V091_2025_EN_ATTENTE.items()}
    surplus = C.MONTAIGNE_DEFENSE_PART_PIB * sim._pib_nominal_par_annee[AN1] - masses['defense_equipement']
    ue = C.CONTRIBUTION_UE_2025_MD * sim._spending_factors['autres'] * sim.indice_prix_depenses()
    part_coupee = 1 - surplus / (sum(m for c, m in masses.items() if c != 'defense_equipement') - ue)
    attendu = -sum(masses[c] * part for c, part in _PART_ESPECES_ATTENDUE.items()) * part_coupee * taux * phasing_2026
    assert canal == pytest.approx(attendu, rel=1e-12)
    assert canal < 0
    # Re-déclaré le 23/11/2026 (lot L2, arbitrage du mainteneur du 18/11/2026) : le revenu disponible
    # compte la coupe NETTE de ses prélèvements sociaux, dont le rabot déclare le montant (Md€ ; correctif
    # du même jour après réfutation : un montant, plus un taux composé).
    retour = rapport['measure_impacts_by_year'][1]['rabot_uniforme']['prelevements_sur_prestations']
    assert C.TAUX_PRELEVEMENTS_PENSIONS * canal < retour < 0.0
    assert sim._rdb_trace[AN1].effet_mesures == pytest.approx(canal - retour, rel=1e-12)


def _rabot_direct(base_sante=None, base_dependance=None):
    """Handler du rabot appelé seul (facteurs de volume à 1), bases modifiables.
    Lot 3 : niveau nominal aligné sur les bases (indice de prix 1) et défense non
    exclue, pour lire l'effet d'un euro de catégorie seul. Re-déclaré le
    23/11/2026 (nouveau découpage des lignes) : les bases modifiées sont celles
    de l'assiette EN ATTENTE du rabot (ASSIETTES_RABOT_V091_2025_EN_ATTENTE,
    question Q2 du plan de la vague du moteur), que le rabot lit à la place des
    lignes du moteur."""
    sim = BudgetSimulatorV45(periods=1, mesures={})
    table = dict(MT.ASSIETTES_RABOT_V091_2025_EN_ATTENTE)
    if base_sante is not None:
        table['sante'] = base_sante
    if base_dependance is not None:
        table['dependance'] = base_dependance
    sim.depenses_primaires_precedentes = sum(sim.spending_categories_base.values())
    ancienne = MT.ASSIETTES_RABOT_V091_2025_EN_ATTENTE
    MT.ASSIETTES_RABOT_V091_2025_EN_ATTENTE = table
    try:
        dep, _, imp = sim._apply_rabot_uniforme({}, {'taux_reduction': 0.08, 'exclure_defense': 0},
                                                2027, 3000.0, 0.02, 0.075)
    finally:
        MT.ASSIETTES_RABOT_V091_2025_EN_ATTENTE = ancienne
    return dep, imp['menages']['prestations']


def test_meme_euro_de_sante_meme_effet_rabot_et_levier_sante():
    """Revue passe 1, M1 : un euro de dépense de santé économisé vaut le MÊME
    effet direct sur le RDB par le rabot et par le levier santé — zéro (transfert
    en nature, hors RDB INSEE ; seules les franchises touchent le revenu)."""
    sim = BudgetSimulatorV45(periods=1, mesures={})
    dep_sante, _, imp_sante = sim._apply_sante(
        {}, {'effort_hopital': 50, 'effort_ambu': 50}, 2028, 3000.0, 0.02, 0.075)
    assert dep_sante < -1.0
    par_euro_levier = imp_sante['menages']['prestations'] / dep_sante

    dep_a, canal_a = _rabot_direct(base_sante=250.0)
    dep_b, canal_b = _rabot_direct(base_sante=350.0)
    assert dep_b - dep_a == pytest.approx(-0.08 * 100.0)
    par_euro_rabot = (canal_b - canal_a) / (dep_b - dep_a)
    assert par_euro_rabot == pytest.approx(par_euro_levier, abs=1e-12)
    assert par_euro_levier == 0.0


def test_rabot_dependance_seule_l_aah_est_un_revenu():
    """Un euro de dépendance coupé retire 15,9/35 € de revenu (part AAH) : la
    part APA, prestation en nature, n'entre pas au RDB."""
    dep_a, canal_a = _rabot_direct()
    dep_b, canal_b = _rabot_direct(base_dependance=45.0)
    # La part en espèces suit le niveau d'AAH (15,9 Md€), pas la base : 10 Md€
    # de dépendance en plus sont 10 Md€ de prestations en nature.
    assert dep_b - dep_a == pytest.approx(-0.08 * 10.0)
    assert canal_b - canal_a == pytest.approx(0.0, abs=1e-12)
    _, canal = _rabot_direct()
    assert canal == pytest.approx(-0.08 * (380 + 15.9 + 90 + _chomage_base()), rel=1e-12)


def _chomage_base():
    # Chômage de l'assiette du rabot (re-déclaré le 23/11/2026, voir _rabot_direct).
    return MT.ASSIETTES_RABOT_V091_2025_EN_ATTENTE['chomage']


@pytest.mark.parametrize('cible, avis_attendu', [
    ('recettes', True), ('mixte', True), ('depenses', False)])
def test_formule_hors_contrat_menages_avis_explicite(cible, avis_attendu, monkeypatch):
    """Revue passe 1, L2 : une mesure « formule » (ASTEVAL) ne pose aucun canal
    ménages. Côté dépenses, zéro est l'arbitrage 2 ; côté recettes (une taxe),
    zéro serait un oubli silencieux : avis explicite dans la réponse.

    v0.6.10 : le levier synthétique déclare aussi son contrat de NOMS (porte des
    noms, V2-04) — un levier absent du module généré est un bug moteur, en
    production il vient toujours de policy_measures.json."""
    from budget_simulator.engine._noms_parametres import NOMS_PARAMETRES_ADMIS
    monkeypatch.setitem(NOMS_PARAMETRES_ADMIS, 'formule_test', frozenset({'x'}))
    sim = BudgetSimulatorV45(periods=2, mesures={'formule_test': {'x': 3.0}})
    sim.measure_registry['formule_test'] = {
        'type': 'formule', 'formule': "p.get('x', 0)", 'cible': cible, 'parametres': {}}
    _, _, rapport = sim.simulate()
    avis = [w for w in rapport['warnings']
            if 'formule_test' in w and "pouvoir d'achat" in w]
    assert bool(avis) is avis_attendu, rapport['warnings']
    assert len(avis) <= 1


def test_formules_du_registre_toutes_cote_depenses():
    """État du registre publié : les mesures « formule » sont toutes côté
    dépenses (zéro effet direct = arbitrage 2), aucun avis ne s'affiche."""
    sim = BudgetSimulatorV45(periods=1, mesures={})
    formules = {k: m for k, m in sim.measure_registry.items()
                if m.get('type') == 'formule' and k not in sim.measure_handlers}
    assert formules, 'aucune formule : test sans objet'
    assert {m.get('cible') for m in formules.values()} == {'depenses'}
