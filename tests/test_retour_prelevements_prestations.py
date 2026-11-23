"""Prélèvements sociaux (CSG, CRDS, Casa) sur les prestations en espèces : retour aux recettes l'année même,
demande et revenu disponible sur le net (arbitrage du mainteneur du 18/11/2026, même mécanique que la règle
unique de la paie publique, ``engine/paie_publique.py``).

Une prestation en espèces versée en plus (en moins) par un levier porte la CSG, la CRDS et la Casa de sa nature ;
elles reviennent aux administrations l'année même. Le moteur la comptait brute partout (recettes, demande,
revenu disponible), alors qu'il compte une rémunération publique à sa part nette.

Propriétés verrouillées ici :
1. taux par nature, lus dans ``constants.py`` : pensions 25,439 / 414 (CSG sur les retraites rapportée aux
   pensions déclarées, DÉDUIT, dénominateur d'un autre périmètre), chômage 0 (faute de source), solidarité
   0,5 % × 65 / 90 (CRDS sur les aides au logement et les prestations familiales de la ligne de 90 Md€),
   exonérées 0 (RSA, AAH, prestations en nature) ;
2. inventaire : chaque émetteur du canal ``prestations`` (dérivé du registre, comme au lot 5e) a un taux
   déclaré, par sa nature ou par sa composition (prestations aux ménages, rabot uniforme), et aucune entrée
   déclarée n'est périmée ;
3. un euro de pension (de solidarité) rend τ aux recettes l'année même et ne crée que (1 − τ) de demande et de
   revenu : toute la trajectoire est celle d'une prestation exonérée de (1 − τ) euro, à 1e-9 près, dans les deux
   sens et cinq états ; recettes et dépenses totales en diffèrent exactement de τ × la prestation ; non-vacuité ;
   le chômage ne rend rien (limite) ;
4. composition : prestations aux ménages (solidarité et pensions, au taux de chacune), rabot uniforme
   (pensions, chômage, minima sociaux, AAH exonérée), SMIC au taux de la solidarité ;
5. unitaires : flux du levier et revenu disponible au net, retour direct ;
6. neutralité (sans prestation en espèces, aucun retour) ; aucune trace sur l'instance ; plafond de 10 % ;
7. Gini non touché (ses coefficients restent sur les montants bruts : à dire dans la Documentation) ; seul
   effet indirect, celui de la désindexation des prestations, dont le Gini suit l'écart d'inflation de l'année.
"""
import pytest

import budget_simulator.constants as C
import budget_simulator.engine.orchestrator as orch
from budget_simulator.depense.lignes import ASSIETTES_RABOT_V091_2025_EN_ATTENTE
from budget_simulator.engine import growth as growth_mod
from budget_simulator.engine import rdb as rdb_mod
from budget_simulator.handlers import montaigne as montaigne_mod
from budget_simulator.handlers._types import canaux_menages
from budget_simulator.simulator import BudgetSimulatorV45, FiscalMultipliers
import tests.test_prestations_hors_transferts as LOT5E

try:   # absent avant la règle : chaque test qui en dépend échoue avec un message explicite
    from budget_simulator.engine import prelevements_prestations as PP
except ImportError:   # pragma: no cover - garde du rouge avant la mise en œuvre
    PP = None

S = BudgetSimulatorV45
NETS = FiscalMultipliers.MESURES_MULTIPLICATEUR_NET
TAUX_PENSIONS = 25.439 / 414.0
TAUX_SOLIDARITE = 0.005 * 65.0 / 90.0
COMPOSES = frozenset({'prestations_menages', 'rabot_uniforme'})
NATURES_ATTENDUES = {'retraites': 'pension', 'chomage_alloc': 'chomage', 'prestations_indexation': 'solidarite',
                     'smic': 'solidarite', 'asu': 'exoneree', 'sante': 'exoneree'}


def _regle():
    assert PP is not None, 'module engine/prelevements_prestations.py absent (règle non mise en œuvre)'
    return PP


def _prestations(impact):
    canaux = impact.get('menages') if isinstance(impact, dict) else None
    return float((canaux or {}).get('prestations', 0) or 0)


def _flux(impacts):
    return growth_mod.flux_par_levier(impacts, NETS, leviers_de_transfert=S.TRANSFER_MEASURES,
                                      prestations_non_reclassees=S.PRESTATIONS_NON_RECLASSEES)


class _Capture(BudgetSimulatorV45):
    def apply_measures(self, year, spending, revenues, gdp, inflation, unemployment):
        sp, rv, imp = super().apply_measures(year, spending, revenues, gdp, inflation, unemployment)
        self.__dict__.setdefault('_impacts_vus', []).append((year, imp))
        return sp, rv, imp


def _impacts_annuels(mesures, annee_debut=None, periods=8):
    sim = _Capture(periods=periods, mesures=mesures, annee_debut=annee_debut)
    sim.simulate()
    return sim._impacts_vus


# --- 1. Taux par nature -------------------------------------------------------------------------

def test_taux_par_nature_lus_dans_les_constantes():
    regle = _regle()
    assert C.TAUX_PRELEVEMENTS_PENSIONS == TAUX_PENSIONS
    assert C.TAUX_PRELEVEMENTS_CHOMAGE == 0.0
    assert C.TAUX_PRELEVEMENTS_SOLIDARITE == TAUX_SOLIDARITE
    assert C.TAUX_PRELEVEMENTS_EXONEREES == 0.0
    assert regle.taux_par_nature() == {'pension': TAUX_PENSIONS, 'chomage': 0.0, 'solidarite': TAUX_SOLIDARITE,
                                       'exoneree': 0.0}


# --- 2. Inventaire des émetteurs ----------------------------------------------------------------

def test_chaque_emetteur_du_canal_a_un_taux_declare():
    """Les émetteurs du canal ``prestations`` (registre, chaque paramètre à chaque borne de son domaine) sont
    exactement les leviers à nature déclarée et les leviers à composition ; un émetteur nouveau rougit ici,
    à classer (sans cela il serait compté à 0, sans le dire)."""
    regle = _regle()
    assert dict(regle.NATURE_DES_PRESTATIONS) == NATURES_ATTENDUES
    assert regle.LEVIERS_A_COMPOSITION == COMPOSES
    assert not set(regle.NATURE_DES_PRESTATIONS) & regle.LEVIERS_A_COMPOSITION
    assert LOT5E.emetteurs() == frozenset(regle.NATURE_DES_PRESTATIONS) | regle.LEVIERS_A_COMPOSITION, \
        sorted(LOT5E.emetteurs())
    assert set(regle.NATURE_DES_CATEGORIES) == set(montaigne_mod._CATEGORIES_ESPECES)


PROGRAMME = {'rabot_uniforme': {'taux_reduction': 0.08}, 'prestations_menages': {'solidarite': 12.0, 'pensions': -4.0},
             'smic': {'montant_brut': 2000}, 'retraites': {'age_depart': 63.0}, 'chomage_alloc': {'montant': 30.0},
             'prestations_indexation': {'taux_indexation': 0.5}, 'sante': {'franchise_participation_taux': 200}}


@pytest.mark.parametrize('annee_debut', [None, 2028])
def test_un_levier_a_composition_declare_son_taux_chaque_annee(annee_debut):
    """Chaque année où un levier à composition émet une prestation, son impact porte le taux composé de
    l'année (clé ``CLE_TAUX``) ; les leviers à nature n'en portent pas."""
    regle = _regle()
    vus = 0
    for _annee, impacts in _impacts_annuels(PROGRAMME, annee_debut):
        for levier, imp in impacts.items():
            if not _prestations(imp):
                continue
            if levier in COMPOSES:
                vus += 1
                assert regle.CLE_TAUX in imp, (levier, imp)
            else:
                assert regle.CLE_TAUX not in imp, levier
    assert vus >= 8


# --- 3. Un euro de pension = (1 − τ) euro d'une prestation exonérée ------------------------------

@pytest.fixture(scope='module')
def pleine_precision():
    mp = pytest.MonkeyPatch()
    mp.setattr(orch, 'round', lambda x, n=None: float(x), raising=False)
    yield
    mp.undo()


def _injecte(etat, levier, x0):
    """Prestation durable de x0 × PIB versée par ``levier`` (dépense ET canal ``prestations``), en montée en
    charge sur trois ans, dans l'état ``etat`` du lot 5e ; montants injectés gardés par année."""
    e = LOT5E.ETATS[etat]

    class _Banc(BudgetSimulatorV45):
        def _reset_state(self):
            super()._reset_state()
            if 'ecart' in e:
                self.output_gap_courant = e['ecart']

        def apply_measures(self, year, spending, revenues, gdp, inflation, unemployment):
            sp, rv, imp = super().apply_measures(year, spending, revenues, gdp, inflation, unemployment)
            if year >= e['debut']:
                x = x0 * gdp * min(1.0, (year - e['debut'] + 1) / 3)
                imp = dict(imp)
                bloc = dict(imp.get(levier) or {})
                bloc['depenses'] = float(bloc.get('depenses', 0) or 0) + x
                bloc['recettes'] = float(bloc.get('recettes', 0) or 0)
                canaux = dict(bloc.get('menages') or canaux_menages())
                canaux['prestations'] = canaux.get('prestations', 0.0) + x
                bloc['menages'] = canaux
                imp[levier] = bloc
                sp += x
                self.__dict__.setdefault('_injecte', {})[year] = x
            return sp, rv, imp

    sim = _Banc(periods=10, mesures={}, annee_debut=e['annee_debut'])
    if 'dette' in e:
        sim.base_params['dette_ratio'] = e['dette']
    df, det, _ = sim.simulate()
    return df.set_index('Année'), det.set_index('Année'), sim.__dict__.get('_injecte', {})


def _colonnes_egales(a, b):
    """Toutes les colonnes numériques, hors recettes et dépenses (qui portent le retour) et hors
    « Multiplicateur » : cette colonne de journal est le rapport Σ(−k·Δ) / Σ|Δ| des impulsions de l'année,
    sans échelle ; après la montée en charge, les Δ ne sont plus que des résidus d'arrondi (1e-17 du PIB),
    dont le signe diffère entre deux montants égaux calculés dans un ordre différent. L'effet des impulsions
    est comparé, lui, par le PIB, la croissance et l'écart de production."""
    for table_a, table_b in zip(a[:2], b[:2]):
        for col in table_a.columns:
            if 'Recettes' in col or 'Dépenses' in col or col == 'Multiplicateur':
                continue
            for an in table_a.index:
                x, y = float(table_a.loc[an, col]), float(table_b.loc[an, col])
                assert x == pytest.approx(y, rel=1e-12, abs=1e-9), (col, an, x, y)


CAS_NATURES = [('retraites', TAUX_PENSIONS), ('prestations_indexation', TAUX_SOLIDARITE)]


@pytest.mark.parametrize('signe', [+1, -1])
@pytest.mark.parametrize('etat', list(LOT5E.ETATS))
@pytest.mark.parametrize('levier, taux', CAS_NATURES, ids=[c[0] for c in CAS_NATURES])
def test_un_euro_de_prestation_vaut_1_moins_tau_d_une_prestation_exoneree(pleine_precision, levier, taux, etat,
                                                                          signe):
    """±1 point de PIB de pension (de prestation de solidarité) : toute la trajectoire (dette, déficit, PIB,
    croissance, prix, chômage, pouvoir d'achat, Gini, écart de production, taux) est celle d'une prestation
    exonérée (allocation sociale unique) de (1 − τ) × le montant ; recettes et dépenses totales en diffèrent
    exactement de τ × le montant, l'année même. Rouge avant la règle : la prestation était comptée brute."""
    _regle()
    a = _injecte(etat, levier, 0.01 * signe)
    b = _injecte(etat, 'asu', 0.01 * signe * (1.0 - taux))
    _colonnes_egales(a, b)
    assert a[2], 'non-vacuité : la prestation doit être injectée'
    for an, x in a[2].items():
        assert a[1].loc[an, 'Recettes_Totales'] - b[1].loc[an, 'Recettes_Totales'] == pytest.approx(
            taux * x, rel=1e-9), (an, x)
        assert a[1].loc[an, 'Dépenses_Totales'] - b[1].loc[an, 'Dépenses_Totales'] == pytest.approx(
            taux * x, rel=1e-9), (an, x)


def test_l_equivalence_n_est_pas_vide(pleine_precision):
    """Non-vacuité : une pension et une prestation exonérée du MÊME montant n'ont pas la même trajectoire."""
    a = _injecte('banc_historique', 'retraites', 0.01)
    b = _injecte('banc_historique', 'asu', 0.01)
    assert abs(a[0]['Dette/PIB %'].values[-1] - b[0]['Dette/PIB %'].values[-1]) > 0.01


def test_le_chomage_ne_rend_rien_faute_de_source(pleine_precision):
    """Limite déclarée : allocations de chômage à 0 (taux effectif de l'Unédic non rouvert) ; une allocation
    et une prestation exonérée du même montant ont la même trajectoire, recettes comprises."""
    a = _injecte('banc_historique', 'chomage_alloc', 0.01)
    b = _injecte('banc_historique', 'asu', 0.01)
    for table_a, table_b in zip(a[:2], b[:2]):
        for col in table_a.columns:
            assert list(table_a[col].astype(float)) == pytest.approx(list(table_b[col].astype(float)),
                                                                      rel=1e-12, abs=1e-9), col


# --- 4. Composition des leviers à plusieurs natures ---------------------------------------------

@pytest.mark.parametrize('params', [{'solidarite': -16.5289, 'pensions': -13.2783}, {'solidarite': 22.8},
                                    {'solidarite': 12.0, 'pensions': -4.0}, {'pensions': 7.0}])
def test_prestations_aux_menages_au_taux_de_chaque_nature(params):
    """Programmes publiés (LR : solidarité et pensions en baisse ; LFI : solidarité) et deux cas mêlés : le
    retour de l'année vaut solidarité × τ_solidarité + pensions × τ_pensions."""
    regle = _regle()
    s, p = params.get('solidarite', 0.0), params.get('pensions', 0.0)
    vus = 0
    for _annee, impacts in _impacts_annuels({'prestations_menages': params}):
        imp = impacts.get('prestations_menages')
        if not _prestations(imp):
            continue
        vus += 1
        assert imp[regle.CLE_TAUX] == pytest.approx((s * TAUX_SOLIDARITE + p * TAUX_PENSIONS) / (s + p), rel=1e-12)
        assert regle.retour_direct({'prestations_menages': imp}) == pytest.approx(
            s * TAUX_SOLIDARITE + p * TAUX_PENSIONS, rel=1e-12)
    assert vus >= 5


def test_rabot_uniforme_au_taux_des_prestations_coupees():
    """Institut Montaigne (8 %) : le taux du rabot est la moyenne des taux des natures coupées, pondérée par
    leur masse de l'année (même part coupée pour toutes) : pensions, chômage (0), minima sociaux (solidarité),
    AAH (exonérée)."""
    regle = _regle()
    masses = []

    class _Espion(_Capture):
        def _apply_rabot_uniforme(self, *args):
            sortie = super()._apply_rabot_uniforme(*args)
            # Re-déclaré le 23/11/2026 (nouveau découpage des lignes) : masses de l'assiette EN ATTENTE du rabot
            # (lignes de la version 0.9.1 × facteur organique × indice, question Q2 du plan de la vague du moteur).
            indice = self.indice_prix_depenses()
            m = {c: ASSIETTES_RABOT_V091_2025_EN_ATTENTE[c] * self._spending_factors[c] * indice
                 for c in ('retraites', 'chomage', 'minima_sociaux')}
            m['aah'] = C.AAH_2025_MD_EUR * self._spending_factors.get('dependance', 1.0) * self.indice_prix_depenses()
            masses.append((sortie[2], m))
            return sortie
    _Espion(periods=8, mesures={'rabot_uniforme': {'taux_reduction': 0.08}}, annee_debut=2028).simulate()
    vus = 0
    for imp, m in masses:
        if not _prestations(imp):
            continue
        vus += 1
        attendu = (m['retraites'] * TAUX_PENSIONS + m['minima_sociaux'] * TAUX_SOLIDARITE) / sum(m.values())
        assert imp[regle.CLE_TAUX] == pytest.approx(attendu, rel=1e-12)
    assert vus >= 5


def test_smic_au_taux_de_la_solidarite():
    """La baisse de prime d'activité, d'aides au logement et de prestations familiales d'une hausse du SMIC
    (tableau 8 du Trésor) rend le taux de la solidarité ; santé (prestation en nature) et ASU (RSA, prime
    d'activité, APL, répartition non publiée) ne rendent rien."""
    regle = _regle()
    vus = 0
    for _annee, impacts in _impacts_annuels({'smic': {'montant_brut': 2000},
                                             'sante': {'franchise_participation_taux': 200}}):
        if _prestations(impacts.get('smic')):
            vus += 1
            assert regle.retour_direct({'smic': impacts['smic']}) == pytest.approx(
                TAUX_SOLIDARITE * _prestations(impacts['smic']), rel=1e-15)
        if _prestations(impacts.get('sante')):
            assert regle.retour_direct({'sante': impacts['sante']}) == 0.0
    assert vus >= 5


# --- 5. Unitaires : flux, revenu, retour ---------------------------------------------------------

def test_flux_du_levier_et_revenu_disponible_au_net():
    """Pension de 10 (levier de transfert) : flux de dépense −10 + τ × 10 ; coupe de rabot de 8 sur 20 (levier
    reclassé, taux déclaré 0,05) : flux de prestations −8 + 0,05 × 8, le reste de la dépense inchangé ; santé
    (en nature) inchangée. Revenu disponible : la pension compte (1 − τ) × 10, la prestation exonérée 10."""
    regle = _regle()
    impacts = {'retraites': {'depenses': 10.0, 'recettes': 0.0, 'menages': canaux_menages(prestations=10.0)},
               'rabot_uniforme': {'depenses': -20.0, 'recettes': 0.0, regle.CLE_TAUX: 0.05,
                                  'menages': canaux_menages(prestations=-8.0)},
               'sante': {'depenses': 3.0, 'recettes': 0.0, 'menages': canaux_menages(prestations=1.0)}}
    f = _flux(impacts)
    assert f[('retraites', 'depenses')] == -10.0 + TAUX_PENSIONS * 10.0
    assert f[('rabot_uniforme', 'prestations')] == 8.0 + 0.05 * -8.0
    assert f[('rabot_uniforme', 'depenses')] == -(-20.0 - (-8.0))
    assert f[('sante', 'depenses')] == -3.0 and ('sante', 'prestations') not in f
    assert regle.retour_direct(impacts) == pytest.approx(TAUX_PENSIONS * 10.0 + 0.05 * -8.0, rel=1e-15)
    pib = C.PIB_BASE_2025_MD_EUR
    seule = rdb_mod.rdb_annee({'retraites': impacts['retraites']}, pib, pib, 1.0, 1.0, 1)
    assert seule.effet_mesures == (1.0 - TAUX_PENSIONS) * 10.0
    exoneree = rdb_mod.rdb_annee({'asu': {'menages': canaux_menages(prestations=10.0)}}, pib, pib, 1.0, 1.0, 1)
    assert exoneree.effet_mesures == 10.0


# --- 6. Neutralité, aucune trace, plafond --------------------------------------------------------

def test_sans_prestation_en_especes_aucun_retour(monkeypatch):
    """Programme sans prestation en espèces (impôts, défense, investissement ; mode historique) : chaque année
    le retour direct est nul au bit."""
    regle = _regle()
    rendus = []
    origine = regle.retour_direct

    def espion(impacts):
        r = origine(impacts)
        rendus.append(r)
        return r
    monkeypatch.setattr(regle, 'retour_direct', espion)
    BudgetSimulatorV45(periods=10, mesures={'tva_rate': {'taux': 0.21}, 'defense': {'budget': 60},
                                             'cotisations_salariales': {'montant_md': 5.0}}).simulate()
    assert len(rendus) == 10 and all(r == 0.0 for r in rendus), rendus


@pytest.mark.parametrize('annee_debut', [None, 2028])
def test_l_evaluation_hors_effet_propre_ne_laisse_aucune_trace(annee_debut):
    """Un programme qui touche tous les émetteurs : l'évaluation hors effet propre ne laisse aucun attribut sur
    l'instance (la règle ne garde aucun état)."""
    _regle()
    traces = []

    class _Espion(BudgetSimulatorV45):
        def _niveaux_hors_effet_propre(self, *args):
            avant = set(vars(self))
            niveaux = super()._niveaux_hors_effet_propre(*args)
            traces.append(set(vars(self)) ^ avant)
            return niveaux
    _Espion(periods=10, mesures=PROGRAMME, annee_debut=annee_debut).simulate()
    assert len(traces) == 10 and not any(traces), traces


def test_plafond_de_10_pct_le_retour_suit_la_prestation_reduite(monkeypatch):
    """Mode « reduction » du plafond de 10 % du PIB : le taux déclaré par le levier est celui du mode sans
    réduction ; le retour suit donc la prestation réduite."""
    regle = _regle()
    from tests.test_remunerations_publiques_transferts import PROGRAMME_AU_DELA_DU_PLAFOND
    programme = dict(PROGRAMME_AU_DELA_DU_PLAFOND, prestations_menages={'solidarite': 20.0, 'pensions': 10.0})
    vus = {}
    for mode in ('reduction', 'avertissement'):
        with monkeypatch.context() as mp:
            mp.setattr(orch, 'PLAFOND_TOTAL_MODE', mode)
            vus[mode] = _impacts_annuels(programme)
    reduits = 0
    for (annee, imp_r), (_a, imp_e) in zip(vus['reduction'], vus['avertissement']):
        r, e = imp_r.get('prestations_menages'), imp_e.get('prestations_menages')
        if not (_prestations(r) and _prestations(e)):
            continue
        assert r[regle.CLE_TAUX] == e[regle.CLE_TAUX], annee
        assert regle.retour_direct({'prestations_menages': r}) == pytest.approx(
            r[regle.CLE_TAUX] * _prestations(r), rel=1e-15)
        reduits += abs(_prestations(r)) < abs(_prestations(e))
    assert reduits, 'non-vacuité : le plafond doit réduire la prestation'


# --- 7. Gini non touché --------------------------------------------------------------------------

SANS_GINI_CONJONCTUREL = {lev: p for lev, p in PROGRAMME.items() if lev != 'prestations_indexation'}


@pytest.mark.parametrize('annee_debut', [None, 2028])
def test_le_gini_n_est_pas_touche(monkeypatch, annee_debut):
    """La règle n'ajoute aucun effet sur le Gini : les coefficients par Md€ de chaque handler restent sur les
    montants bruts. Programme de tous les émetteurs dont le Gini ne lit pas l'état macroéconomique : avec les
    taux de la règle ou tous les taux à 0, la colonne Gini est la même au bit ; la dette, elle, change
    (non-vacuité). Seule exception, indirecte : le Gini de la désindexation des prestations
    (``prestations_indexation``) suit l'écart d'inflation de l'année, que le retour déplace (à dire)."""
    _regle()
    avec = BudgetSimulatorV45(periods=10, mesures=SANS_GINI_CONJONCTUREL, annee_debut=annee_debut).simulate()[0]
    with monkeypatch.context() as mp:
        for nom in ('TAUX_PRELEVEMENTS_PENSIONS', 'TAUX_PRELEVEMENTS_SOLIDARITE'):
            mp.setattr(C, nom, 0.0)
        sans = BudgetSimulatorV45(periods=10, mesures=SANS_GINI_CONJONCTUREL, annee_debut=annee_debut).simulate()[0]
    assert list(avec['Gini']) == list(sans['Gini'])
    assert list(avec['Dette/PIB %']) != list(sans['Dette/PIB %'])
