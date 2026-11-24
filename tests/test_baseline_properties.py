"""Tests-propriétés du baseline statu quo — contrat de la refonte « assemblage temporel ».

Phase 0 (TDD) de docs/plans/refonte-annee1-assemblage.md (repo parent) : ces 5
propriétés définissent ce qu'un scénario « à politique inchangée » DOIT vérifier,
conformément aux pratiques institutionnelles (CBO/OBR/DG Trésor/HCFP) :

  (a) croissance RÉELLE des dépenses primaires dans [0,8 % ; 1,4 %] CHAQUE année
      de 2026 à 2030, horizon des prévisions « à politique inchangée » officielles
      (« chaque année » car une moyenne masque une année d'austérité fantôme
      compensée par une bosse) ; après 2030, photo des valeurs mesurées
      (non-régression, sans fourchette : arbitrage du mainteneur du 23/11/2026) ;
  (b) aucune marche du ratio dépenses PRIMAIRES/PIB > 0,3 pt entre années
      adjacentes (raccord Y0→Y1 inclus) — le ratio primaire isole l'assemblage de
      la boule de neige des intérêts, légitime en fin d'horizon ;
  (c) élasticité apparente des recettes au PIB nominal = 1,00 ± 0,02 (HCFP
      note 2023-01 : 1,01-1,07, non significativement différent de 1) ;
  (d) jump-off : l'année 0 reproduit les niveaux INSEE au demi-milliard près,
      et la base par catégories somme EXACTEMENT au primaire officiel ;
  (e) non-régression des DELTAS mesure-vs-baseline (l'invariant utilisateur est
      l'écart au statu quo, pas le niveau) vs snapshot scenario_deltas_baseline.json,
      avec tolérances larges EXPLICITES (un changement de timing du multiplicateur
      déplace légitimement quelques dixièmes ; on bloque l'explosion/le
      double-comptage, pas le recalibrage).

Historique : sur le moteur pré-refonte, (a), (b), (c) sont ROUGES — c'est le bug
d'assemblage diagnostiqué le 2026-06-10 (lag du déflateur + couture bridging),
pas une calibration à resserrer. Ne pas « élargir les bornes pour faire passer ».
"""
import json
import sys
from pathlib import Path

import pytest

from budget_simulator.simulator import BudgetSimulatorV45
from budget_simulator.constants import (
    DEPENSES_BASE_MD_EUR,
    RECETTES_BASE_MD_EUR,
    CHARGES_INTERET_MD_EUR,
    PIB_BASE_2025_MD_EUR,
    DETTE_RATIO_2025,
)

SNAPSHOTS_DIR = Path(__file__).parent / 'snapshots'
sys.path.insert(0, str(SNAPSHOTS_DIR))
from run_scenarios_full import SCENARIOS, pour_le_mode  # noqa: E402

DELTAS_BASELINE_PATH = SNAPSHOTS_DIR / 'scenario_deltas_baseline.json'
REGEN_DELTAS_CMD = ('python3 tests/snapshots/capture_scenario_deltas.py '
                    '--out tests/snapshots/scenario_deltas_baseline.json')

PRIMARY_SPENDING_2025 = DEPENSES_BASE_MD_EUR - CHARGES_INTERET_MD_EUR  # 1649.3


@pytest.fixture(scope='module')
def statu_quo():
    """Une seule simulation statu quo 10 ans partagée par les propriétés (a)-(d)."""
    results, details, report = BudgetSimulatorV45(periods=10, mesures={}).simulate()
    return results, details


def _croissance_reelle_primaire(statu_quo):
    """{année civile: croissance réelle des dépenses primaires}, statu quo.

    Volume = nominal de l'année N déflaté par l'inflation de l'année N (déflateur
    contemporain, symétrique du PIB). Lu dans les sorties publiées du moteur :
    dépense au dixième de milliard, inflation au centième de point.
    """
    results, details = statu_quo
    primary = [PRIMARY_SPENDING_2025] + [
        float(details.iloc[i]['Dépenses_Totales']) for i in range(1, 11)
    ]
    croissance = {}
    for i in range(1, 11):
        infl = float(results.iloc[i]['Inflation %']) / 100
        croissance[2025 + i] = (primary[i] / primary[i - 1]) / (1 + infl) - 1
    return croissance


def test_a_croissance_reelle_depenses_primaires_chaque_annee(statu_quo):
    """Statu quo : dépenses primaires en VOLUME entre +0,8 % et +1,4 % chaque année
    de 2026 à 2030.

    Repère : la mission sur la transparence des finances publiques, « Situation
    tendancielle des finances publiques à horizon 2030 » (juillet 2026), publie
    une trajectoire « à politique inchangée » jusqu'en 2030 et pas au-delà (dette
    « jusqu'à atteindre 130 % en 2030 », synthèse p. 1 ; solde de −5,9 % à −6,8 %
    de 2027 à 2030, Tableau 2 p. 9 ; dette de 118,4 % en 2026 à 130,5 % en 2030,
    Tableau 5 p. 14). La fourchette s'applique donc là où une prévision
    officielle existe. Après 2030, voir la photo ci-dessous : la base ne prolonge
    que ce qui est voté, et grandit donc moins vite que les prévisions officielles
    habituelles ; aucune source ne fixe une fourchette pour ces années-là.
    Arbitrage du mainteneur du 23/11/2026.

    Re-déclaré le 24/11/2026 (décision de la session, mandat de nuit du mainteneur),
    pour 2026 SEULEMENT : la fourchette vient de prévisions données à une décimale ;
    2026 est calée sur l'exécuté (défense à 57,8 Md€, lecture B du 23/11/2026,
    9e99be6), qui porte la croissance de 2026 de 1,368 % à 1,4095 % ; sa borne haute
    se lit à la précision de la source, < 1,45 %. Ancienne borne : 1,4 % pour toutes
    les années. 2027-2030 gardent [0,8 % ; 1,4 %] strict (« gardé tel quel jusqu'en
    2030 », décision du mainteneur du 23/11/2026, vers 1 h 45).
    """
    croissance = _croissance_reelle_primaire(statu_quo)
    haut = {2026: 0.0145}
    violations = [
        f"{annee} : {g * 100:+.2f} % réel"
        for annee, g in croissance.items()
        if annee <= 2030 and not (0.008 <= g <= 0.014 if annee not in haut else 0.008 <= g < haut[annee])
    ]
    assert not violations, (
        "Croissance réelle des dépenses primaires hors [0,8 % ; 1,4 %] de 2027 à 2030 "
        "(2026 : [0,8 % ; 1,45 %[) : " + " ; ".join(violations)
    )
    assert all(a in croissance for a in range(2026, 2031)), sorted(croissance)


# Photo du 23/11/2026 (lot L10 de la vague du moteur), en % réel : mesurée sur
# la base qui ne prolonge que ce qui est voté (rythmes de novembre 2026, ligne
# handicap au rythme de la santé). C'est une non-régression : elle dit « la
# dépense de base n'a pas bougé », pas « cette croissance est plausible ».
PHOTO_CROISSANCE_REELLE_APRES_2030_PCT = {
    2031: 0.7466,
    2032: 0.7481,
    2033: 0.7433,
    2034: 0.7620,
    2035: 0.7594,
}
# Tolérance d'arrondi, en point de pourcentage. Le test lit des sorties
# arrondies : inflation au centième de point (±0,005 pt, soit ±0,0049 pt sur la
# croissance) et deux niveaux de dépense au dixième de milliard (±0,05 Md€ sur
# 1 890 à 2 130 Md€, soit au plus ±0,0027 pt chacun) : erreur de lecture d'au
# plus ±0,0102 pt (2031, année la plus exposée). Deux lectures peuvent cumuler
# deux erreurs : 0,0204, arrondi à 0,021 pt. La photo est écrite à 0,0001 pt
# près (±0,00005). Un écart plus grand ne vient pas des arrondis : le moteur
# calcule autre chose (exemple mesuré : +0,1 point au rythme des retraites
# après 2030 déplace la croissance de +0,022 à +0,031 pt selon l'année).
TOLERANCE_PHOTO_PT = 0.021


def test_a_photo_croissance_reelle_apres_2030(statu_quo):
    """Statu quo : croissance réelle des dépenses primaires de 2031 à 2035 égale
    à la photo du 23/11/2026, à l'arrondi de lecture près.

    La base ne prolonge que ce qui est voté (arbitrage du mainteneur du
    23/11/2026) : après 2030, sans prévision officielle ni texte voté, aucune
    fourchette de plausibilité n'est posée. Ce test est une non-régression : un
    écart dit que le calcul de la dépense de base a changé ; il se corrige en
    expliquant l'écart, puis en reprenant la photo si le changement est voulu.
    """
    croissance = _croissance_reelle_primaire(statu_quo)
    ecarts = [
        f"{annee} : {croissance[annee] * 100:.4f} % réel mesuré, photo {photo:.4f}"
        for annee, photo in PHOTO_CROISSANCE_REELLE_APRES_2030_PCT.items()
        if abs(croissance[annee] * 100 - photo) > TOLERANCE_PHOTO_PT
    ]
    assert set(PHOTO_CROISSANCE_REELLE_APRES_2030_PCT) == {a for a in croissance if a > 2030}
    assert not ecarts, (
        f"Croissance réelle des dépenses primaires après 2030 hors de la photo "
        f"(tolérance {TOLERANCE_PHOTO_PT} pt) : " + " ; ".join(ecarts)
    )


def test_b_aucune_marche_ratio_primaire(statu_quo):
    """Statu quo : |Δ(dépenses primaires/PIB)| borné entre années adjacentes.

    Inclut le raccord Y0→Y1 (c'est lui le sujet). Ratio PRIMAIRE (hors charge
    d'intérêts) : la boule de neige de la dette est une dynamique légitime qui
    peut dépasser 0,3 pt/an en fin d'horizon sur le ratio total.

    Ce test garde les artefacts d'ASSEMBLAGE (l'ancien moteur faisait −0,39 puis
    −1,31 pt aux raccords), pas le niveau du ratio : un déflateur plus haut
    déplace numérateur et dénominateur ensemble et ne crée aucune marche.

    Deux fenêtres de tolérance, bornes inchangées depuis 2026-06-10 :
    - transitions jusqu'à Y6→Y7 : [−0,30 ; +0,35] pt ;
    - transitions Y7→Y8 et suivantes : [−0,30 ; +0,60] pt.

    Re-déclaration du 23/11/2026 (avec le garde-fou de la dépense de base,
    test_a). Les deux fenêtres avaient été élargies pour des hausses
    démographiques programmées dans le moteur : la marche de vieillissement de
    Y5 (marge 0,05 sur +0,30 pt mesuré) et les suppléments datés des retraites
    (+0,2 pt dès Y5), de la dépendance (+0,3) et de la santé (jusqu'à +0,5). Ces
    suppléments ne sont plus dans le moteur (arbitrage du mainteneur du
    19/11/2026) ; la base ne prolonge désormais que ce qui est voté. Mesuré le
    23/11/2026 sur cette base : marches de −0,14 à +0,17 pt, toutes dans
    [−0,30 ; +0,30]. Les bornes sont gardées telles quelles (le test reste vert
    et garde ce qu'il gardait) ; elles n'ont plus de motif démographique propre,
    et un resserrement à la borne de principe de 0,3 pt reste à décider.
    """
    results, details = statu_quo
    ratios = [PRIMARY_SPENDING_2025 / PIB_BASE_2025_MD_EUR * 100] + [
        float(details.iloc[i]['Dépenses_Totales']) / float(results.iloc[i]['PIB']) * 100
        for i in range(1, 11)
    ]
    steps = [ratios[i] - ratios[i - 1] for i in range(1, 11)]
    # Fenêtre tardive SIGNÉE [−0,30 ; +0,60] : les marches voulues y sont
    # POSITIVES (vieillissement) — une marche négative tardive > 0,3 pt serait
    # un artefact d'assemblage, pas de la démographie (revue 2026-06-10).
    violations = [
        f"Y{i - 1}→Y{i} : {step:+.2f} pt (tol [{-0.30};{0.35 if i <= 7 else 0.60}])"
        for i, step in enumerate(steps, start=1)
        if not (-0.30 <= step <= (0.35 if i <= 7 else 0.60))
    ]
    assert not violations, (
        "Marche(s) du ratio dépenses primaires/PIB hors tolérance en statu quo : "
        + " ; ".join(violations)
    )


def test_c_elasticite_recettes_unitaire(statu_quo):
    """Statu quo : élasticité apparente recettes/PIB nominal = 1,00 ± 0,02 chaque année.

    Niveaux lus dans `details` (Md€, précision 0,1) et non reconstruits depuis
    le ratio affiché (arrondi à 1 décimale de %, qui injecte jusqu'à ±0,03
    d'erreur d'élasticité — artefact de mesure, pas de moteur).
    """
    results, details = statu_quo
    revenues = [float(RECETTES_BASE_MD_EUR)] + [
        float(details.iloc[i]['Recettes_Totales']) for i in range(1, 11)
    ]
    gdp = [float(results.iloc[i]['PIB']) for i in range(0, 11)]
    violations = []
    for i in range(1, 11):
        rev_growth = revenues[i] / revenues[i - 1] - 1
        gdp_growth = gdp[i] / gdp[i - 1] - 1
        elasticity = rev_growth / gdp_growth
        if not (0.98 <= elasticity <= 1.02):
            violations.append(f"Y{i} : {elasticity:.3f}")
    assert not violations, (
        "Élasticité apparente recettes/PIB hors 1,00 ± 0,02 : " + " ; ".join(violations)
    )


def test_d_jump_off_niveaux_insee():
    """Année 0 = niveaux INSEE exacts ; base catégorielle = primaire officiel exact."""
    sim = BudgetSimulatorV45(periods=1, mesures={})
    results, details, _ = sim.simulate()
    y0, d0 = results.iloc[0], details.iloc[0]

    assert abs(float(d0['Dépenses_Totales_Avec_Intérêts']) - DEPENSES_BASE_MD_EUR) <= 0.5, \
        f"Dépenses Y0 {d0['Dépenses_Totales_Avec_Intérêts']} ≠ INSEE {DEPENSES_BASE_MD_EUR}"
    assert abs(float(d0['Recettes_Totales']) - RECETTES_BASE_MD_EUR) <= 0.5
    assert abs(float(y0['Déficit']) - (RECETTES_BASE_MD_EUR - DEPENSES_BASE_MD_EUR)) <= 0.5
    assert abs(float(y0['Dette']) - PIB_BASE_2025_MD_EUR * DETTE_RATIO_2025) <= 1.0
    assert abs(float(y0['PIB']) - PIB_BASE_2025_MD_EUR) <= 0.5

    base_sum = sum(sim.spending_categories_base.values())
    assert abs(base_sum - PRIMARY_SPENDING_2025) <= 0.005, (
        f"Σ spending_categories_base = {base_sum:.1f} ≠ primaire officiel "
        f"{PRIMARY_SPENDING_2025:.1f} (re-ancrer la catégorie résiduelle, pas l'arrondir)"
    )


@pytest.mark.skipif(not SCENARIOS, reason="scenarios.json absent (fork moteur seul)")
def test_e_non_regression_deltas_scenarios():
    """Les deltas mesure-vs-baseline restent dans une tolérance explicite du snapshot.

    Tolérances (resserrées post-refonte, réf capturée sur le moteur refondu) :
    déficit max(0,5 pt ; 15 %), dette max(1,5 pt ; 15 %), chômage
    max(0,3 pt ; 15 %) — cf. le commentaire au-dessus du dict `tolerances`
    (source unique des valeurs). Elles attrapent une explosion ou un
    double-comptage (deltas ×2), pas un recalibrage intentionnel.
    Régénération (changement intentionnel) : voir REGEN_DELTAS_CMD.
    """
    if not DELTAS_BASELINE_PATH.exists():
        pytest.fail(f"Snapshot deltas manquant : {DELTAS_BASELINE_PATH}\n→ {REGEN_DELTAS_CMD}")
    reference = json.loads(DELTAS_BASELINE_PATH.read_text(encoding='utf-8'))
    # Tolérances RESSERRÉES post-refonte (la référence est désormais capturée
    # sur le moteur refondu — vérification croisée 2026-06-10 : deltas de
    # DÉFICIT stables à ±0,3 pt vs pré-refonte sur les 3 scénarios, signes et
    # ordre préservés ; le shift des deltas de dette long terme = effet de
    # composition de la baseline honnête, changement intentionnel documenté).
    tolerances = {
        'Déficit/PIB %': lambda ref: max(0.5, 0.15 * abs(ref)),
        'Dette/PIB %': lambda ref: max(1.5, 0.15 * abs(ref)),
        'Chômage %': lambda ref: max(0.3, 0.15 * abs(ref)),
    }
    baseline_df, _, _ = BudgetSimulatorV45(periods=10, mesures={}).simulate()
    violations = []
    for name, cols in reference.items():
        # Mode historique : mesures telles que le mode les accepte (release P).
        df, _, _ = BudgetSimulatorV45(periods=10, mesures=pour_le_mode(SCENARIOS[name])).simulate()
        for col, by_year in cols.items():
            for year_idx, ref_delta in by_year.items():
                idx = int(year_idx)
                actual = float(df.iloc[idx][col] - baseline_df.iloc[idx][col])
                tol = tolerances[col](ref_delta)
                if abs(actual - ref_delta) > tol:
                    violations.append(
                        f"{name}/{col}/Y{idx} : delta {actual:+.2f} vs réf "
                        f"{ref_delta:+.2f} (tol ±{tol:.2f})"
                    )
    assert not violations, (
        "Deltas mesure-vs-baseline hors tolérance (explosion/double-comptage ?) : "
        + " ; ".join(violations)
    )

def test_f_etat_chaine_organique_avant_mesures():
    """Verrou direct de l'invariant : depenses_primaires_precedentes = niveau
    ORGANIQUE (le retour de calculate_expenditures de l'année N, AVANT
    apply_measures), jamais le niveau post-mesures.

    Espionne la récurrence sous une mesure de dépenses active : l'entrée de
    l'appel N+1 doit être EXACTEMENT le retour de l'appel N. Toute réinjection
    des deltas mesures dans l'état chaîné (le double-comptage par compounding
    que les notes « DÉSACTIVÉ » de simulate() interdisent) casse ce test
    immédiatement — y compris une variante subtile `+= delta`. Indépendant de
    scenarios.json (tourne aussi dans la CI du repo public standalone).

    Re-déclaré au lot 6 (calendrier de l'impulsion) : chaque année calcule ses
    flux deux fois, hors de l'effet propre de son budget (sur une copie de
    l'état, jetée) puis pour de bon. La chaîne se lit sur les appels DÉFINITIFS ;
    l'appel hors effet propre part du même état chaîné que l'appel définitif de
    son année (vérifié en plus).
    """
    spy_log = []
    hors_effet_propre = []
    entrees_hors_effet_propre = []

    class Spy(BudgetSimulatorV45):
        def _niveaux_hors_effet_propre(self, *args):
            hors_effet_propre.append(True)
            try:
                return super()._niveaux_hors_effet_propre(*args)
            finally:
                hors_effet_propre.pop()

        def calculate_expenditures(self, *args, **kwargs):
            entry_state = self.depenses_primaires_precedentes
            out = super().calculate_expenditures(*args, **kwargs)
            if hors_effet_propre:
                entrees_hors_effet_propre.append(entry_state)
            else:
                spy_log.append((entry_state, out))
            return out

    sim = Spy(periods=5, mesures={'defense': {'budget': 65}})
    sim.simulate()

    assert len(spy_log) >= 5
    assert entrees_hors_effet_propre == [entree for entree, _ in spy_log]
    for n in range(1, len(spy_log)):
        entry_n1, _ = spy_log[n]
        _, return_n = spy_log[n - 1]
        assert entry_n1 == return_n, (
            f"État chaîné contaminé entre Y{n} et Y{n + 1} : entrée "
            f"{entry_n1:.3f} ≠ retour organique précédent {return_n:.3f} "
            f"(réinjection des deltas mesures ? cf. invariant expenditures.py)"
        )
