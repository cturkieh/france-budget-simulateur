"""Colonnes de croissance potentielle = potentiel CONSOMMÉ par l'année (v0.6.10,
contre-audit externe du 07/10/2026, réserve V2-02).

Constat : dans la boucle annuelle, l'output gap est mis à jour avec le potentiel
de l'année, PUIS ``update_potential_growth`` clôt l'année (hystérèse du
tendanciel, bonus d'offre structurel préparés pour t+1), PUIS la ligne de sortie
relisait l'état. La colonne ``Croissance_Potentielle_Totale %`` publiait donc le
potentiel de l'année SUIVANTE : l'identité de l'output gap n'était pas
reconstructible depuis les sorties (81 scénarios sur 280 au contre-audit).

Cas du contre-audit, ``{"recherche_publique": {"budget": 20}}``, 2030, valeurs
non arrondies : croissance 1,093783 % ; potentiel consommé 1,048206 % ; colonne
publiée 1,248206 % ; output gap 0,200243 %. Le bonus recherche naît à la
5ᵉ année active (fin 2030) : il ne compte qu'à partir de 2031.

Instrumentation (sans modifier le moteur) : ``round`` neutralisé dans
l'orchestrateur, comme au contre-audit, et sous-classe qui photographie
``croissance_potentielle_totale()`` à l'ENTRÉE de ``update_potential_growth``,
c'est-à-dire la valeur que croissance, Okun et output gap viennent de lire.
"""
import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from budget_simulator.engine import orchestrator as orchestrator_module
from budget_simulator.simulator import BudgetSimulatorV45

CAS_AUDIT = {'recherche_publique': {'budget': 20}}
CAS_HYSTERESE = 'levier_rabot_uniforme_8_hysteresis'
ANNEE_AUDIT = 2030
# Re-déclaré le 24/11/2026 : depuis le délai de 6,5 ans de la recherche (décision du 23/11/2026, 2223570), le bonus
# du cas du contre-audit naît à la clôture de 2031 (consommé dès 2032) ; en 2030, le potentiel préparé pour 2031 est
# le même que celui consommé (1,0 %), et le test perdrait son pouvoir. L'année vérifiée est celle qui précède le
# premier bonus consommé : sa colonne publiée (1,0 %) diffère du potentiel préparé pour l'année suivante (1,19 %).
ANNEE_VERIFIEE = 2031


class _SimulateurInstrumente(BudgetSimulatorV45):
    """Photographie le potentiel consommé, juste avant la clôture de l'année."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.potentiel_consomme = {}
        self.potentiel_lu_par_la_croissance = {}

    def calculate_growth(self, year, economic_state):
        # Oracle indépendant de la photographie : le potentiel que la loi de
        # croissance vient de lire (aucun écrivain d'offre ne doit suivre).
        growth = super().calculate_growth(year, economic_state)
        self.potentiel_lu_par_la_croissance[self.annee_base + year] = (
            self.croissance_potentielle_totale())
        return growth

    def update_potential_growth(self, growth, year):
        self.potentiel_consomme[self.annee_base + year] = {
            'total': self.croissance_potentielle_totale(),
            'tendanciel': self.base_params['croissance_potentielle'],
            'offre_structurelle': self._potential_growth_bonus,
            'offre_travail': self._labour_supply_bonus,
        }
        super().update_potential_growth(growth, year)


def _simuler_brut(mesures):
    """Simulation 10 ans, colonnes NON arrondies, plus le potentiel consommé."""
    df, detail, sim = _simuler_brut_avec_simulateur(mesures)
    return df, detail, sim.potentiel_consomme


def _simuler_brut_avec_simulateur(mesures):
    """Comme ``_simuler_brut``, en rendant le simulateur (état d'entrée)."""
    sim = _SimulateurInstrumente(periods=10, mesures=mesures)
    with patch.object(orchestrator_module, 'round', lambda x, n=None: float(x), create=True):
        df, detail, _ = sim.simulate()
    return df.set_index('Année'), detail.set_index('Année'), sim


def test_v2_02_colonne_potentiel_total_2030_est_le_potentiel_consomme():
    """Rouge sur v0.6.9 : colonne 1,248206 % contre 1,048206 % consommé."""
    df, detail, consomme = _simuler_brut(CAS_AUDIT)

    # Les chiffres du contre-audit se reproduisent (6 décimales publiées), re-déclarés
    # en v0.7.2 (dette de départ 115,7 %, tendanciel dérivé +0,0005 pt) : croissance
    # 1,093783 → 1,093757, potentiel consommé 1,048206 → 1,048180, gap inchangé.
    # Lot 1 (15/11/2026, terme d'effort de l'inflation retiré : la relance a
    # moins d'inflation, donc plus de dette et de traînée de dette sur le
    # potentiel) : croissance 1,093757 → 1,093171, gap 0,200243 → 0,200526,
    # potentiel consommé 1,048180 → 1,047454. Puis éviction retirée (la relance
    # de recherche n'en subit plus) : croissance 1,093171 → 1,093483, gap
    # 0,200526 → 0,202340, potentiel consommé 1,047454 → 1,047476 (traînée de
    # dette seule). Lot 6 (16/11/2026, calendrier de l'impulsion : le budget
    # agit dès son année, la relance de 2026 arrive en 2026 et non en 2027 ;
    # en 2030, l'effet de la relance est plus avancé dans son profil) :
    # croissance 1,093483 → 1,047881, gap 0,202340 → 0,142556, potentiel
    # consommé 1,047476 → 1,049378 ; puis coefficients recalés (release de
    # paramètres du même lot : la relance de recherche porte k = 1,31) :
    # croissance 1,047881 → 1,043124, gap 0,142556 → 0,176807, potentiel
    # consommé 1,049378 → 1,050130 ; puis profil de l'investissement calé sur le
    # tableau du FMI (release de paramètres du même lot : la relance de recherche
    # porte moins de demande en 2027-2029, plus en 2030) : croissance 1,043124 →
    # 1,102540, gap 0,176807 → 0,153337, potentiel consommé 1,050130 → 1,047831
    # (lot 6 seul). Lot 2 (recherche en forme stock puis logarithmique, hors
    # plafond), mesuré seul sur le lot 1 : croissance 1,272968, gap 0,198552,
    # potentiel consommé 1,227719. Pile d'intégration (lot 2 puis lot 6 entier) :
    # croissance 1,282173, gap 0,149757, potentiel consommé 1,228071 ; le potentiel
    # préparé pour 2031 diffère (1,186554) : le test garde son pouvoir.
    # Vague du moteur assemblée (23/11/2026, re-déclaré par le lot L11, mesure de la
    # tête d'intégration, étapes dans l'ordre de l'assemblage) : suppléments datés
    # retirés → 1,282340 / 0,149756 / 1,228239 ; ancre du taux des émissions →
    # 1,280968 / 0,149764 / 1,226865 ; pente de Phillips 0,33 → 1,279754 / 0,150356 /
    # 1,225578 ; écart de départ +0,2 % (au lieu de −0,7 %) → 1,202640 / 0,450903 /
    # 1,223892 ; rythmes de la santé et de la dépendance → 1,203303 / 0,450901 /
    # 1,224556 ; loi militaire et contribution européenne dans la base → 1,192096 /
    # 0,450954 / 1,213325 ; transition → 1,192421 / 0,450952 / 1,213651 ; rythmes hors
    # prix → 1,197168 / 0,450933 / 1,218407 ; découpage des lignes → 1,196443 /
    # 0,450936 / 1,217681 ; ligne handicap → croissance 1,196713, gap 0,450935,
    # potentiel consommé 1,217951 ; préparé pour 2031 : 1,173840 (pouvoir gardé).
    # Décisions du mainteneur du 23/11/2026 (re-déclaré le 24/11/2026, mesure de la tête
    # 9a504d6, valeurs non arrondies) : traînée de dette retirée (7dd4976), facteurs de
    # conjoncture retirés, potentiel de la prévision année par année (5688698 : 1,1 % en
    # 2026, 1,2 % en 2027-2028, 1,0 % dès 2029), stock de recherche de l'Insee sur le PIB
    # de référence et délai de 6,5 ans (2223570 : le bonus de ce cas naît à la clôture de
    # 2031). Année vérifiée 2031 (ANNEE_VERIFIEE) : croissance 0,916838, gap 0,370382,
    # potentiel consommé 1,000000 ; préparé pour 2032 : 1,188388 (pouvoir gardé).
    # Simulation sans bloc retraites (mode historique) : re-mesurée à la tête c6d6163, inchangée.
    # Lot de corrections sourcées (26/11/2026, re-déclaré le même jour) : croissance potentielle de 2025 et 2026 à
    # 1,2 % au lieu de 1,1 % (avis du HCFP n° 2026-3, tableau 11, et n° 2026-5, tableau 17) : croissance
    # 0,916838 → 0,916916, gap 0,370382 → 0,370035, potentiel consommé 1,000000 inchangé ; préparé pour 2032 :
    # 1,188388 → 1,188205 (pouvoir gardé).
    assert df.loc[ANNEE_VERIFIEE, 'Croissance %'] == pytest.approx(0.916916, abs=5e-7)
    assert detail.loc[ANNEE_VERIFIEE, 'Output_Gap %'] == pytest.approx(0.370035, abs=5e-7)
    assert consomme[ANNEE_VERIFIEE]['total'] * 100 == pytest.approx(1.000000, abs=5e-7)
    assert abs(consomme[ANNEE_VERIFIEE + 1]['total'] - consomme[ANNEE_VERIFIEE]['total']) * 100 > 0.01

    # La colonne publiée est le potentiel consommé, pas celui préparé pour l'année suivante.
    assert detail.loc[ANNEE_VERIFIEE, 'Croissance_Potentielle_Totale %'] == pytest.approx(
        consomme[ANNEE_VERIFIEE]['total'] * 100, abs=1e-12)


# ---------------------------------------------------------------------------
# Tests-propriétés durables : l'identité du gap se reconstruit depuis les SEULES
# colonnes de sortie, pour les programmes publiés, le statu quo et cinq leviers
# isolés qui touchent le potentiel (offre structurelle, offre de travail).
# ---------------------------------------------------------------------------
def _programmes_publies():
    """{id: apiMeasures} de scenarios.json (vide dans un clone du moteur seul)."""
    chemin = (os.environ.get('BUDGETLAB_SCENARIOS_JSON') or '').strip()
    if not chemin or not Path(chemin).exists():
        return {}
    # Mode historique : mesures telles que le mode les accepte (release P :
    # sans la recette d'une seule année, cadre_harness.pour_le_mode).
    from cadre_harness import pour_le_mode
    return {k: pour_le_mode(v['apiMeasures'])
            for k, v in json.loads(Path(chemin).read_text(encoding='utf-8')).items()}


CAS = {
    **_programmes_publies(),
    'statu_quo': {},
    # Offre structurelle (SUPPLY_EFFECTS) : naissance du bonus à des dates différentes.
    'levier_recherche_20': CAS_AUDIT,
    'levier_transition_invest_30': {'transition_ecologique': {'investissement': 30}},
    'levier_renovation_20': {'transition_ecologique': {'renovation': 20}},
    'levier_recherche_coupe_0': {'recherche_publique': {'budget': 0}},
    # Offre de travail (canal emploi seniors), posée en tête d'année.
    'levier_retraites_age_65': {'retraites': {'age_depart': 65}},
    # Hystérèse du tendanciel : seul cas PUBLIC qui le fait bouger (les
    # programmes qui le déclenchent exigent scenarios.json, absent du dépôt
    # public) — sans lui, `Croissance_Potentielle %` n'y serait pas testée.
    # Lot 6 (calendrier de l'impulsion) : l'investissement de 50 Md€ ne la
    # déclenche plus (son pic de croissance arrive un an plus tôt, avant la
    # 4e année, où commence le rebond) ; le rabot uniforme de 8 % la
    # déclenche (rebond des années 4 à 10, après la consolidation).
    CAS_HYSTERESE: {'rabot_uniforme': {'taux_reduction': 0.08}},
}

# Demi-unité du dernier chiffre publié (round(·, 2) en points de %) : borne de
# l'erreur d'arrondi de chaque colonne, en taux. Marge flottante 1e-12.
DEMI_UNITE_ARRONDI = 0.5 * 10 ** -2 / 100 + 1e-12


def _residu(gap_prec, croissance, potentiel, gap):
    return (1 + gap) - (1 + gap_prec) * (1 + croissance) / (1 + potentiel)


def test_les_cas_couvrent_les_programmes_publies_quand_ils_sont_disponibles():
    """Garde anti-skip silencieux : avec scenarios.json, les 10 programmes."""
    if (os.environ.get('BUDGETLAB_SCENARIOS_JSON') or '').strip():
        assert len(CAS) == len(_programmes_publies()) + 7
        assert len(_programmes_publies()) >= 10


def test_un_cas_public_deplace_le_tendanciel_par_hysteresis():
    """Garde de couverture : sans scenarios.json, la colonne tendancielle
    n'est testée que si un levier public déclenche l'hystérèse. Si une
    recalibration la rendait inerte pour ce cas, ce test le dit (au lieu
    de laisser `Croissance_Potentielle %` sans protection en silence)."""
    _, _, consomme = _simuler_brut(CAS[CAS_HYSTERESE])
    tendanciels = {etat['tendanciel'] for etat in consomme.values()}
    assert len(tendanciels) > 1, f"{CAS_HYSTERESE} : tendanciel constant {tendanciels}"


@pytest.mark.parametrize('cas', sorted(CAS))
def test_identite_du_gap_depuis_les_colonnes_non_arrondies(cas):
    """Résidu ≤ 1e-12 : même opération flottante que la récurrence du moteur."""
    df, detail, _ = _simuler_brut(CAS[cas])
    for an in df.index[1:]:
        r = _residu(detail.loc[an - 1, 'Output_Gap %'] / 100, df.loc[an, 'Croissance %'] / 100,
                    detail.loc[an, 'Croissance_Potentielle_Totale %'] / 100,
                    detail.loc[an, 'Output_Gap %'] / 100)
        assert abs(r) <= 1e-12, f"{cas} {an} : résidu {r:.3e}"


@pytest.mark.parametrize('cas', sorted(CAS))
def test_identite_du_gap_depuis_les_colonnes_publiees(cas):
    """Colonnes arrondies à 2 décimales, telles que servies par l'API.

    Tolérance CALCULÉE, pas devinée : chaque colonne est à au plus une
    demi-unité d'arrondi (0,005 pt) de sa valeur exacte. Le résidu est
    monotone en chaque variable (croissant en gap_t et en g*, décroissant en
    gap_{t−1} et en g) : son image sur la boîte d'arrondi est l'intervalle
    borné par les deux coins opposés. L'identité exacte (résidu nul) doit
    tomber dans cet intervalle — sa demi-largeur vaut ≈ 4 × 5e-5 = 2e-4, à
    comparer à l'écart de 2e-3 que produisait la colonne de t+1 (v0.6.9).
    """
    df, detail, _ = BudgetSimulatorV45(periods=10, mesures=CAS[cas]).simulate()
    df, detail = df.set_index('Année'), detail.set_index('Année')
    e = DEMI_UNITE_ARRONDI
    for an in df.index[1:]:
        g0 = detail.loc[an - 1, 'Output_Gap %'] / 100
        g = df.loc[an, 'Croissance %'] / 100
        p = detail.loc[an, 'Croissance_Potentielle_Totale %'] / 100
        g1 = detail.loc[an, 'Output_Gap %'] / 100
        bas = _residu(g0 + e, g + e, p - e, g1 - e)
        haut = _residu(g0 - e, g - e, p + e, g1 + e)
        assert bas <= 0.0 <= haut, (
            f"{cas} {an} : identité hors de la boîte d'arrondi [{bas:.2e} ; {haut:.2e}]")


@pytest.mark.parametrize('cas', sorted(CAS))
def test_chaque_colonne_de_potentiel_est_la_valeur_consommee(cas):
    """Les quatre colonnes de potentiel = l'état lu par croissance, Okun et
    output gap de l'année, photographié avant la clôture d'année — et ce
    total est bien celui que la loi de croissance a lu (aucun écrivain
    d'offre entre les deux) ; et la
    colonne totale = tendanciel + offre structurelle + offre de travail,
    exactement, sans autre terme (re-déclaré le 24/11/2026 : la traînée de
    dette, quatrième terme sans colonne propre, est retirée par la décision du
    mainteneur du 23/11/2026, 7dd4976)."""
    _, detail, sim = _simuler_brut_avec_simulateur(CAS[cas])
    consomme = sim.potentiel_consomme
    colonnes = {'Croissance_Potentielle %': 'tendanciel',
                'Bonus_Potentiel_Supply %': 'offre_structurelle',
                'Bonus_Offre_Travail %': 'offre_travail',
                'Croissance_Potentielle_Totale %': 'total'}
    assert sorted(consomme) == list(detail.index[1:])
    lu = sim.potentiel_lu_par_la_croissance
    assert sorted(lu) == sorted(consomme)
    for an, etat in consomme.items():
        assert etat['total'] == lu[an], f"{cas} {an} : potentiel muté après la croissance"
        for colonne, cle in colonnes.items():
            assert detail.loc[an, colonne] == pytest.approx(etat[cle] * 100, abs=1e-12), (
                f"{cas} {an} {colonne}")
        assert etat['total'] == pytest.approx(
            etat['tendanciel'] + etat['offre_structurelle'] + etat['offre_travail'], abs=1e-15)


@pytest.mark.parametrize('cas', sorted(CAS))
def test_ligne_de_l_annee_de_base_publie_le_potentiel_d_entree(cas):
    """Ligne 2025 (branche de l'année de base, sans clôture d'année) : le
    potentiel publié est celui d'ENTRÉE de la simulation — tendanciel saisi,
    aucun bonus d'offre (ni structurelle, ni travail : leurs producteurs ne
    tournent qu'à partir de 2026 ; la traînée de dette n'existe plus depuis
    le 23/11/2026). Oracle
    indépendant de la photographie : la valeur saisie, conservée par le
    simulateur dans ``_pre_simulate_croissance_potentielle``.
    """
    _, detail, sim = _simuler_brut_avec_simulateur(CAS[cas])
    base = detail.index[0]
    assert base == sim.annee_base
    tendanciel_saisi = sim._pre_simulate_croissance_potentielle * 100
    assert tendanciel_saisi > 0
    assert detail.loc[base, 'Croissance_Potentielle %'] == pytest.approx(tendanciel_saisi, abs=1e-12)
    assert detail.loc[base, 'Croissance_Potentielle_Totale %'] == pytest.approx(
        tendanciel_saisi, abs=1e-12)
    assert detail.loc[base, 'Bonus_Potentiel_Supply %'] == 0.0
    assert detail.loc[base, 'Bonus_Offre_Travail %'] == 0.0


class _SimulateurPhotographies(BudgetSimulatorV45):
    """Garde chaque photographie rendue par ``potentiel_de_l_annee()``."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.photographies = []

    def potentiel_de_l_annee(self):
        photo = super().potentiel_de_l_annee()
        self.photographies.append(photo)
        return photo


@pytest.mark.parametrize('cas', sorted(CAS))
def test_la_photographie_du_potentiel_est_en_float_python_toutes_les_annees(cas):
    """Une seule convention d'arrondi par colonne : ``round(·, 2)`` traite un
    demi-centième différemment pour un ``float`` et pour un ``numpy.float64``
    (l'état devient float64 après le ``np.clip`` de la clôture d'année).
    Toutes les années publient donc des ``float`` Python."""
    sim = _SimulateurPhotographies(periods=10, mesures=CAS[cas])
    sim.simulate()
    assert len(sim.photographies) == 11
    for an, photo in enumerate(sim.photographies, start=sim.annee_base):
        types = {champ: type(v).__name__ for champ, v in photo._asdict().items()}
        assert set(types.values()) == {'float'}, f"{cas} {an} : {types}"
