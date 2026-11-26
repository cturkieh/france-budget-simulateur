import copy
import logging
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import pandas as pd
from asteval import Interpreter

from ._logging import _log_debug
from .constants import (
    MULT_BAISSE_IMPOTS,
    MULT_COUPE_DEPENSES,
    MULT_HAUSSE_IMPOTS,
    MULT_INVESTISSEMENT,
    MULT_TRANSFERTS,
    PIB_BASE_2025_MD_EUR, DETTE_RATIO_2025, RECETTES_BASE_MD_EUR,
    DEPENSES_BASE_MD_EUR, CHOMAGE_BASE,
    CHOMAGE_NAIRU, GINI_BASE,
    GINI_HARD_CEILING, GINI_SOFT_FLOOR,
    INFLATION_BASE, INFLATION_INERTIE, CROISSANCE_POTENTIELLE, CROISSANCE_2025,
    OUTPUT_GAP_INITIAL,
    POLICY_START_YEAR,
    TAUX_INTERET_BASE, TAUX_PLAFOND_ABSOLU,
    PART_DOTATION_INVESTIE,
    HANDLER_FAILED_KEY,
)
from .handlers.additionnels import AdditionnelsMixin
from .handlers.competitivite import CompetitiviteMixin
from .handlers.depenses import DepensesMixin
from .handlers.efficience import EfficienceMixin
from .handlers.fiscalite_menages import FiscaliteMenagesMixin
from .handlers.investissements import InvestissementsMixin
from .handlers.montaigne import MontaigneMixin
from .handlers.recettes_montants import RecettesMontantsMixin
from .handlers.recettes_taux import RecettesTauxMixin
from .handlers.transferts_menages import PrestationsMenagesMixin
from .handlers._types import Handler

from .engine.inflation import InflationMixin
from .engine.unemployment import UnemploymentMixin
from .engine.revenues import RevenuesMixin
from .engine.debt import DebtMixin
from .engine.expenditures import ExpendituresMixin
from .engine.micro_impacts import MicroImpactsMixin
from .engine.growth import GrowthMixin, PibDeReferenceIndisponible
from .engine.orchestrator import OrchestratorMixin
from .engine._regimes import en_dessous
from .engine._param_domain import leviers_presents
from .engine.cadre import reference_du_profil
from .depense.lignes import BASES_LIGNES_2025
from .depense.rythmes import copie_des_rythmes, rythmes_premiere_periode
from .depense.trajectoires import trajectoires_en_vigueur

logger = logging.getLogger(__name__)

# Requête du budget voté, référence commune du canal recherche
# (``_simuler_le_pib_de_reference``) : le droit en vigueur avec l'âge légal. La
# requête vide demande 62 ans et 9 mois chaque année (constants.py,
# RETRAITES_AGE_STATU_QUO_ANS ; atteints en 2032, l'écart à la loi se comptant
# par cinquièmes), une mesure d'âge.
REQUETE_DE_REFERENCE = {'retraites': {'age_suit_la_loi': 1}}


# === CONFIGURATION DE PERFORMANCE ===
ENABLE_VALIDATION_LOGS = True  # Garder les logs de validation

# === CLASSES DE VALIDATION ÉCONOMIQUE AMÉLIORÉES ===
@dataclass
class EconomicConstraints:
    """Contraintes économiques basées sur normes internationales"""
    rec_pib_min: float = 0.45
    rec_pib_max: float = 0.65
    dep_pib_min: float = 0.48
    dep_pib_max: float = 0.65
    dette_pib_min: float = 0.60
    dette_pib_max: float = 2.50
    croissance_min: float = -0.035
    croissance_max: float = 0.025
    deficit_pib_max: float = 0.10
    chomage_min: float = 0.04
    chomage_max: float = 0.12
    # Source unique constants.py : mêmes bornes que le clip de l'orchestrator —
    # une dérive entre les deux ré-ouvrirait la saturation (cf v0.4.0).
    gini_min: float = GINI_SOFT_FLOOR
    gini_max: float = GINI_HARD_CEILING
    inflation_min: float = -0.005
    inflation_max: float = 0.042
    output_gap_max: float = 0.03
    taux_interet_max: float = TAUX_PLAFOND_ABSOLU  # source unique constants.py
    # (v0.6.0 : l'ancien littéral 5 % « cohérent BCE TPI » était doublement faux —
    #  le TPI exige de ne pas être en PDE, et le plafond moteur est passé à 8 %.)

class EconomicValidator:
    """Validateur de cohérence économique avec tests améliorés"""

    def __init__(self):
        self.constraints = EconomicConstraints()
        self.test_results = []

    def validate_year(self, year_data: dict) -> List[str]:
        """Valide les données d'une année - AMÉLIORÉ"""
        violations = []

        rec_pib = year_data.get('Recettes/PIB %', 0) / 100
        if not self.constraints.rec_pib_min <= rec_pib <= self.constraints.rec_pib_max:
            violations.append(f"Recettes/PIB {rec_pib:.1%} hors bornes [{self.constraints.rec_pib_min:.0%}-{self.constraints.rec_pib_max:.0%}]")

        dep_pib = year_data.get('Dépenses/PIB %', 0) / 100
        if dep_pib < self.constraints.dep_pib_min:
            violations.append(f"ALERTE: Dépenses/PIB {dep_pib:.1%} < minimum services essentiels {self.constraints.dep_pib_min:.0%}")
        elif dep_pib > self.constraints.dep_pib_max:
            violations.append(f"Dépenses/PIB {dep_pib:.1%} > seuil soutenable {self.constraints.dep_pib_max:.0%}")

        dette_pib = year_data.get('Dette/PIB %', 0) / 100
        # AJOUTER alertes progressives
        if dette_pib > 1.60:
            violations.append(f"CRITIQUE: Dette/PIB {dette_pib:.1%} > seuil critique 160%")
        elif dette_pib > 1.40:
            violations.append(f"ALERTE: Dette/PIB {dette_pib:.1%} > soutenabilité 140%")

        # NOUVEAU : Test output gap
        output_gap = year_data.get('Output_Gap %', 0) / 100
        if abs(output_gap) > self.constraints.output_gap_max:
            violations.append(f"Output gap {output_gap:.1%} excessif")

        # NOUVEAU : Test taux intérêt
        taux = year_data.get('Taux_Intérêt %', 0) / 100
        if taux > self.constraints.taux_interet_max:
            violations.append(f"CRITIQUE: Taux {taux:.1%} > plafond de stress {self.constraints.taux_interet_max:.1%}")

        gini = year_data.get('Gini', 0)
        if not self.constraints.gini_min <= gini <= self.constraints.gini_max:
            violations.append(f"Gini {gini:.2f} hors bornes")

        inflation = year_data.get('Inflation %', 0) / 100
        if not self.constraints.inflation_min <= inflation <= self.constraints.inflation_max:
            violations.append(f"Inflation {inflation:.1%} hors bornes")

        return violations

    def validate_trajectory(self, results: pd.DataFrame) -> Dict:
        """Valide la trajectoire complète avec tests économiques.

        Libellés dérivés de l'horizon RÉEL (v0.6.7) : année de fin lue dans
        `results`, comptes « x/n » sur les n années simulées (avant : « 2035 »
        et « /10 » en dur, faux pour tout horizon ≠ 10 ans — « Années
        excédent budgétaire : 50/10 » sur 50 ans). `valid` n'est plus posé ici :
        l'orchestrateur le dérive des corrections d'entrée/sortie ; la dette
        finale au-delà de 160 % reste une alerte `critical`.
        """
        report = {'valid': True, 'warnings': [], 'critical': [], 'tests': []}
        annee_fin = int(results.iloc[-1]['Année']) if 'Année' in results.columns else None
        fin = f" {annee_fin}" if annee_fin is not None else " finale"
        n_annees = len(results) - 1  # années simulées après l'année de base

        # Tests existants...
        croissance_moy = results['Croissance %'].iloc[1:].mean()
        if croissance_moy < 0.3:
            report['warnings'].append(f"Croissance moyenne très faible: {croissance_moy:.1f}%")
        elif croissance_moy > 2.2:
            report['warnings'].append(f"Croissance moyenne irréaliste: {croissance_moy:.1f}%")
        report['tests'].append(f"Croissance moyenne: {croissance_moy:.1f}%")

        dette_fin = results.iloc[-1]['Dette/PIB %']
        dette_2025 = results.iloc[0]['Dette/PIB %']
        delta_dette = dette_fin - dette_2025

        if dette_fin > 160:
            report['critical'].append(f"CRITIQUE: Dette{fin} insoutenable: {dette_fin:.1f}%")
        elif delta_dette > 30:
            report['warnings'].append(f"Forte hausse dette: +{delta_dette:.0f} pts")
        report['tests'].append(f"Dette: {dette_2025:.1f}% → {dette_fin:.1f}% (Δ{delta_dette:+.1f}pts)")
        # Analyse solde budgétaire
        # Solde budgétaire total (intérêts inclus dans Dépenses/PIB)
        total_balance = (results['Recettes/PIB %'] - results['Dépenses/PIB %'])
        balance_final = total_balance.iloc[-1]
        surplus_years = int((total_balance.iloc[1:] > 0).sum())

        report['tests'].append(f"Solde budgétaire{fin}: {balance_final:.1f}% PIB")
        report['tests'].append(f"Années excédent budgétaire: {surplus_years}/{n_annees}")

        if surplus_years < 3:
            report['warnings'].append(
                f"Solde budgétaire déficitaire {n_annees-surplus_years}/{n_annees} ans - "
                f"stabilisation dette compromise"
            )

        # Règle de Domar simplifiée
        final_debt = results.iloc[-1]['Dette/PIB %'] / 100
        if final_debt > 1.2:
            report['warnings'].append(
                f"Dette {final_debt*100:.0f}% nécessite excédent primaire >1% pour stabiliser"
            )
        # Test Okun
        okun_violations = 0
        for i in range(1, len(results)):
            delta_growth = results.iloc[i]['Croissance %'] - results.iloc[i-1]['Croissance %']
            delta_unemployment = results.iloc[i]['Chômage %'] - results.iloc[i-1]['Chômage %']
            okun_expected = -0.35 * delta_growth / 100
            if abs((delta_unemployment/100) - okun_expected) > 0.02:
                okun_violations += 1

        if okun_violations > 3:
            report['warnings'].append(f"Incohérences Okun: {okun_violations} années")
        report['tests'].append(f"Test Okun: {n_annees-okun_violations}/{n_annees} années cohérentes")

        deficit_col = 'Déficit/PIB %' if 'Déficit/PIB %' in results.columns else None
        if deficit_col:
            deficit_final = results.iloc[-1][deficit_col]
            if deficit_final < -5:
                report['warnings'].append(f"Déficit{fin} élevé: {deficit_final:.1f}% PIB")
            report['tests'].append(f"Déficit final: {deficit_final:.1f}% PIB")
        else:
            report['warnings'].append("Colonne Déficit/PIB % manquante")

        return report

# === MATRICE DES MULTIPLICATEURS FISCAUX AJUSTÉE ===
class FiscalMultipliers:
    """Gestionnaire des multiplicateurs - ajustements suite retour Grok"""

    # Leviers à coefficient PROPRE (traitements spéciaux de get_multiplier,
    # indépendants de la composition) : calibrés sur l'effet NET du levier, ils
    # sont appliqués à son solde recettes − dépenses ; tous les autres leviers
    # sont multipliés flux par flux (engine/growth.py, _stocker_impulsions).
    # Verrouillé par tests/test_impulsions_v067.py. Le SMIC en est sorti (lot
    # SMIC, arbitrage du mainteneur du 16/11/2026) : ses cinq postes (Trésor,
    # tableau 9 du groupe d'experts 2017) sont multipliés chacun selon sa nature
    # (tests/test_smic_flux_tresor.py) ; son coefficient propre de 0,15, qui ne
    # venait d'aucune source, est supprimé.
    MESURES_MULTIPLICATEUR_NET = frozenset({'fraude_fiscale'})

    def __init__(self):
        # Cache pour les multiplicateurs (évite recalcul)
        self._multiplier_cache = {}

        # Multiplicateurs de base calibrés sur littérature :
        # - IMF Fiscal Monitor 2014 : investment 0.9-1.5, transfers 0.3-0.6, tax 0.5-1.0
        # - Alesina & Ardagna 2010 : spending cuts 0.5-0.7
        # - Romer & Romer 2010 : tax multiplier 0.5-1.0 (milieu de fourchette)
        # v0.6.7 : valeurs = constantes nommées et sourcées de constants.py
        # (MULT_*, recalibrage « central » sur le multiplicateur EFFECTIF mesuré
        # dans le moteur complet) ; les commentaires ci-dessous gardent
        # l'historique des valeurs v0.6.0-v0.6.6 (−0,50 / −0,60 / 0,35 / 0,50).
        self.base_multipliers = {
            'consolidation': {
                'tax_based': -MULT_HAUSSE_IMPOTS,      # Hausse impôts anticipée (Blanchard & Leigh 2013: 0.3-0.5 ; OCDE France IR 0.6)
                'spending_based': -MULT_COUPE_DEPENSES, # Coupes dépenses hors investissement — effectif 0,8
                                         # (Ramey 2019 JEP « 0.6 to 1 »), sans atténuation « confiance »
                                         # depuis v0.6.7. v0.5.1 : -0.40, sous le consensus.
                'transferts': -MULT_TRANSFERTS,  # v0.6.7 (lot 3b) : coupe de TRANSFERT, symétrique de la hausse
                                         # (convention du mainteneur : même instrument, même coefficient ; avant :
                                         #  coefficient « coupe générique » ÷1,10, +8 % à 4 ans).
                'investissement': -MULT_INVESTISSEMENT,  # Coupe d'investissement public, SYMÉTRIQUE de la hausse
                                         # (convention du mainteneur ; Mésange : linéarité en signe ; FMI WEO
                                         #  oct.2010 ch.3 : coupes d'investissement au haut de
                                         #  l'échelle de coût). v0.5.1 : canal ABSENT (audit 08/2026).
            },
            'expansion': {
                'tax_cuts': MULT_BAISSE_IMPOTS,        # Baisses impôts : effectif = hausse (v0.6.7, symétrie en signe)
                'transferts': MULT_TRANSFERTS,      # Transferts sociaux (IMF: 0.3-0.6)
                'spending_based': MULT_COUPE_DEPENSES,  # Lot 5 : HAUSSE de dépense courante, symétrique de la coupe
                                         # (même instrument, même coefficient ; jusque-là versée dans
                                         #  'transferts' : 0,74 à 4 ans en hausse contre 0,79 en coupe).
                'investissement': MULT_INVESTISSEMENT,   # Investissement public (IMF: 0.9-1.5, OFCE: 1.0-1.3)
            }
        }

        # Aucun facteur de conjoncture (limite déclarée ; arbitrage du mainteneur
        # du 23/11/2026) : le multiplicateur ne dépend ni de l'écart de production
        # ni de l'écart de chômage. La littérature est partagée — Auerbach &
        # Gorodnichenko, « Measuring the Output Responses to Fiscal Policy », AEJ:
        # Economic Policy 4(2), 2012, p. 1-27 : « large differences in the size of
        # spending multipliers in recessions and expansions » ; Ramey & Zubairy,
        # « Government Spending Multipliers in Good Times and in Bad », Journal of
        # Political Economy 126(2), 2018, p. 850-901, résumé : « we estimate
        # multipliers that are below unity irrespective of the amount of slack in
        # the economy » (le document de travail NBER 20719 de 2014 écrivait « no
        # evidence that multipliers differ by the amount of slack in the economy » ;
        # relus le 26/11/2026) —, toutes deux
        # sur la dépense publique américaine, et aucune ne donne de facteur commun
        # à tous les instruments. Garde : tests/test_multiplicateurs_sans_conjoncture.py.
        self.adjustments = {
            'high_debt': 0.95,
        }

    def get_multiplier(self, effort_type: str, composition: Dict,
                       economic_state: Dict, year: int, measure_id: str = None) -> float:
        """Calcule le multiplicateur ajusté selon le contexte"""

        # Cache: créer une clé unique pour les paramètres
        cache_key = (
            effort_type,
            tuple(sorted(composition.items())),
            round(economic_state.get('output_gap', 0), 3),
            round(economic_state.get('unemployment_gap', 0), 3),
            round(economic_state.get('debt_ratio', 0), 2),
            round(economic_state.get('interest_rate', 0), 3),
            year,
            measure_id
        )

        if cache_key in self._multiplier_cache:
            return self._multiplier_cache[cache_key]

        # TRAITEMENT SPÉCIAL par measure_id (MESURES_MULTIPLICATEUR_NET).
        # Fraude fiscale (enforcement, pas nouvelle taxe)
        if measure_id == 'fraude_fiscale':
            # La fraude fiscale n'est ni une hausse fiscale ni une baisse de dépenses
            # C'est une meilleure application de la loi existante
            # Multiplicateur modéré -0.40 (entre -0.70 et -0.50)
            mult_base = -0.40
            multiplier = mult_base

            if economic_state.get('debt_ratio', 0) > 1.10:
                multiplier *= self.adjustments['high_debt']

            # Stocker dans le cache avant de retourner
            self._multiplier_cache[cache_key] = multiplier
            return multiplier

        # Sélection du multiplicateur de base — blend pondéré par composition.
        # Chaque canal (taxe, dépenses, investissement) contribue proportionnellement
        # à son poids dans la mesure. Évite les seuils binaires qui traitent le SMIC
        # (transfert, mult 0.5) comme de l'investissement (mult 1.0).
        if effort_type == 'consolidation':
            part_inv = composition.get('investissement', 0)
            part_rev = composition.get('recettes', 0)
            part_dep = composition.get('depenses', 0)
            # Transferts (v0.6.7, lot 3b) : hors de la coupe GÉNÉRIQUE — même
            # coefficient que la hausse (convention du mainteneur : même instrument, même coefficient).
            part_transferts = min(composition.get('transferts', 0), max(0, part_dep - part_inv))
            part_gen = max(0, part_dep - part_inv - part_transferts)
            total = part_inv + part_transferts + part_gen + part_rev
            if total > 0:
                # Plus d'atténuation « confiance » (÷1,10 dès l'an 2, AFG 2019) depuis
                # v0.6.7 : elle frappait 100 % des coupes génériques, donc la calibration
                # sur l'EFFECTIF (cible 0,8) l'absorbait dans k par construction, et elle
                # affichait un effet de composition que la table par famille contredit
                # (coupe 0,8 > hausse d'impôts 0,65, Gechert 2015) — METHODOLOGIE
                # § Multiplicateurs. Verrouillé par tests/test_symetrie_v060.py.
                mult_base = (
                    (part_inv / total) * self.base_multipliers['consolidation']['investissement'] +
                    (part_transferts / total) * self.base_multipliers['consolidation']['transferts'] +
                    (part_gen / total) * self.base_multipliers['consolidation']['spending_based'] +
                    (part_rev / total) * self.base_multipliers['consolidation']['tax_based']
                )
            else:
                mult_base = self.base_multipliers['consolidation']['spending_based']
        else:
            part_inv = composition.get('investissement', 0)
            part_rev = composition.get('recettes', 0)
            part_dep = composition.get('depenses', 0)
            # Même partition que la consolidation (lot 5, symétrie par instrument) :
            # la part « transferts » est celle que la composition déclare, le reste de
            # la dépense hors investissement est de la dépense courante, au coefficient
            # de sa coupe. Jusqu'ici toute dépense hors investissement était un
            # transfert en expansion : 0,74 point de PIB à 4 ans pour une hausse de
            # dépense courante, 0,79 pour sa baisse (tests/test_symetrie_depense_courante.py).
            part_transferts = min(composition.get('transferts', 0), max(0, part_dep - part_inv))
            part_gen = max(0, part_dep - part_inv - part_transferts)
            total = part_inv + part_transferts + part_gen + part_rev
            if total > 0:
                mult_base = (
                    (part_inv / total) * self.base_multipliers['expansion']['investissement'] +
                    (part_transferts / total) * self.base_multipliers['expansion']['transferts'] +
                    (part_gen / total) * self.base_multipliers['expansion']['spending_based'] +
                    (part_rev / total) * self.base_multipliers['expansion']['tax_cuts']
                )
            else:
                mult_base = self.base_multipliers['expansion']['transferts']

        multiplier = mult_base

        # Effet Ricardo-Barro
        if economic_state.get('debt_ratio', 0) > 1.10:
            multiplier *= self.adjustments['high_debt']

        # Effet ZLB — la condition de gap est une transition continue autour de
        # −2 % (engine/_regimes.py). Inerte dans le moteur : le taux lu ici est
        # `taux_interet_base` (2,00 %, constant), jamais < 2 %.
        if economic_state.get('interest_rate', 0.023) < 0.02:
            multiplier *= 1 + (1.3 - 1) * en_dessous(economic_state.get('output_gap', 0), -0.02)

        # Stocker dans le cache avant de retourner
        self._multiplier_cache[cache_key] = multiplier
        return multiplier

# === MOTEUR ÉCONOMIQUE PRINCIPAL V4.5 AJUSTÉ ===
class BudgetSimulatorV45(AdditionnelsMixin, MontaigneMixin, InvestissementsMixin, FiscaliteMenagesMixin, CompetitiviteMixin, DepensesMixin, EfficienceMixin,
                         PrestationsMenagesMixin, RecettesMontantsMixin, RecettesTauxMixin,
                         InflationMixin, UnemploymentMixin, RevenuesMixin, DebtMixin,
                         ExpendituresMixin, MicroImpactsMixin, GrowthMixin,
                         OrchestratorMixin):
    """Version 4.5 avec ajustements suite retour Grok.

    Handlers de mesures budgétaires regroupés par thématique dans
    ``budget_simulator/handlers/`` et moteur macroéconomique regroupé par
    bloc dans ``budget_simulator/engine/``, tous deux composés ici via
    mixins (voir la liste d'héritage ci-dessus). Voir
    ``docs/REFACTOR_SPLIT_PLAN.md`` pour la liste autoritative des sections
    / blocs et l'historique des migrations.

    Convention d'ordre des mixins : par date d'extraction (le plus ancien
    d'abord), pas alphabétique ni numéro de section ; les mixins
    ``handlers/`` (Phase 1) précèdent les mixins ``engine/`` (Phase
    « moteur macro »). Aucune méthode n'est dupliquée entre mixins, donc
    l'ordre MRO est neutre sur le runtime — ce choix est purement éditorial
    pour faciliter le diff blame entre phases.
    """

    # Profils temporels par type de mesure.
    # INVEST : calé sur FMI, WEO oct. 2014, ch. 3, tableau 3.4 (lot 6). TAXES et TRANSFERS : convention de
    # la v3.1, citée jusqu'au lot 6 avec IMF (2014/2020), Blanchard & Leigh (2013) et Bom & Ligthart (2014),
    # sans calage à une valeur de ces sources.
    # CONTRAINTE : somme <= 2.0 (somme 2.65 = autofinancé = absurde)
    DECAY_PROFILE_TAXES     = (0.90, 0.50, 0.30, 0.15, 0.10, 0.05)  # somme 2.00
    DECAY_PROFILE_TRANSFERS = (0.90, 0.50, 0.20, 0.10, 0.05, 0.02)  # somme 1.77 — front-loaded
    # Lot 6 (paramètres, arbitrage du mainteneur) : termes 0 à 4 calés pour que le TOTAL (demande et
    # canal d'offre) d'un levier de capital public reproduise, année par année, le tableau 3.4,
    # col. (1), du FMI (WEO oct. 2014, ch. 3, p. 95) : 0,457 / 0,755 / 1,035 / 1,389 / 1,539
    # (constants.py, CHEMIN_CIBLE_INVESTISSEMENT ; garde : tests/test_multiplicateurs_centraux_v067.py).
    # Le terme 5 garde sa valeur : la source n'estime rien au-delà de quatre ans après le choc.
    # Avant : (0.45, 0.65, 0.45, 0.25, 0.12, 0.06), somme 1,98, « pic Y2 » (convention de la v3.1).
    DECAY_PROFILE_INVEST    = (0.3718, 0.3152, 0.3487, 0.3495, 0.2201, 0.06)  # somme 1,6653
    # Alias d'API PUBLIQUE conservé volontairement : surface stable pour un
    # consommateur externe du moteur open source (≠ code mort interne — plus
    # aucun lecteur runtime depuis le retrait du fallback growth.py, mais
    # verrouillé par test_decay_profiles.py::test_backward_compat_alias).
    # Ne pas retirer sans bump majeur de version (rupture d'API).
    DECAY_PROFILE           = DECAY_PROFILE_TAXES

    # Mesures générant un flux de dépenses productives CHAQUE ANNÉE : elles portent le profil de
    # persistance de l'investissement (DECAY_PROFILE_INVEST). Option du lot 6 (équation) : la santé et
    # la réforme de l'État en sortent. Elles y figuraient depuis la première version publique, sans
    # source, alors qu'elles prennent le coefficient de la dépense courante depuis la v0.6.0
    # (« consommation/optimisation publique », ci-dessous) : elles en prennent désormais aussi le
    # rythme (DECAY_PROFILE_TAXES, celui de toute dépense courante). Même périmètre que
    # INVESTMENT_CORE_MEASURES. Garde : tests/test_symetrie_depense_courante.py.
    INVESTMENT_FLOW_MEASURES = frozenset([
        'education', 'transition_ecologique', 'recherche_publique',
    ])

    # v0.6.0 (revue adverse 24/08) : le canal INVESTISSEMENT du multiplicateur
    # (±1,2, FMI/OFCE) ne couvre que l'investissement public PRODUCTIF au sens
    # de la littérature (éducation, R&D, transition). La santé courante et la
    # réforme de l'État sont de la consommation/optimisation publique : elles
    # restent sur les canaux transferts/générique. INVESTMENT_FLOW_MEASURES
    # (ci-dessus) ne sert plus qu'au profil de DECAY des impulsions
    # (persistance) ; même périmètre depuis l'option du lot 6. Lot 5b : la
    # revalorisation des enseignants en place (part émise au canal ménages
    # remunerations_publiques) sort de l'investissement productif — une hausse de
    # rémunération à effectifs constants, au traitement des transferts
    # (engine/growth.py, flux « remunerations »).
    INVESTMENT_CORE_MEASURES = frozenset([
        'education', 'transition_ecologique', 'recherche_publique',
    ])

    # Release E (contre-vérification adverse I2) : leviers dont UNE PART de la
    # dépense est de l'investissement public productif, {levier : paramètre en
    # Md€ de cette part}. L'orchestrateur publie cette part dans l'impact du
    # levier (clé ``depenses_investissement``) ; elle forme un flux distinct,
    # ``(levier, 'investissement')``, qui prend la classe de multiplicateur
    # et de persistance de l'investissement productif (celle de
    # INVESTMENT_CORE_MEASURES), le reste de la dépense gardant la sienne. Ainsi
    # un même euro d'investissement public a le même ordre d'effet, porté par
    # l'État ou par les collectivités (avant : +0,20 contre −0,40 point de dette
    # 2032 pour 10 Md€, mode cadre). La dotation des collectivités reste une
    # dépense générique, sauf sa part investie (PARTS_INVESTIES, lot 5c).
    INVESTISSEMENT_PRODUCTIF_PARTIEL = {'collectivites': 'investissement'}

    # Lot 5c (arbitrage du mainteneur du 16/11/2026) : part d'un AUTRE paramètre
    # du levier qui est de l'investissement productif, {levier : {paramètre :
    # part}}. Une variation de dotation aux collectivités pèse pour
    # PART_DOTATION_INVESTIE sur l'investissement local et prend le traitement du
    # curseur d'investissement : son impulsion (flux, coefficient et profil de
    # l'investissement) est comptée depuis le DÉFAUT, comme toute dépense ; son
    # effet d'offre (canal collectivites_invest), en mode cadre seulement, depuis
    # la dotation du DROIT EN VIGUEUR de l'année (contrat W6-10 : le statu quo ne
    # consomme aucune offre). Le mode historique n'applique pas le droit en
    # vigueur : la part investie n'y a pas d'effet d'offre. Source unique du
    # montant : part_investie_des_autres_parametres ; de la référence d'offre :
    # references_d_offre_des_parts_investies.
    PARTS_INVESTIES = {'collectivites': {'dotation': PART_DOTATION_INVESTIE}}

    def part_investie_des_autres_parametres(self, measure_id: str, lire, references=None) -> float:
        """Part investie (Md€) portée par les paramètres de ``PARTS_INVESTIES`` d'un
        levier : Σ part × (valeur − défaut). SOURCE UNIQUE du montant que
        l'orchestrateur ajoute à ``depenses_investissement`` (impulsion) et que
        ``update_potential_growth`` ajoute au delta du canal d'offre du levier
        (lot 5c). ``lire(param, repli)`` rend la valeur telle que ce lecteur la
        voit (porte comprise) ; une valeur absente ou non numérique compte comme la
        référence : aucune variation, donc ni impulsion ni offre (un levier en échec
        n'en a aucune).
        ``references`` : valeur de référence de chaque paramètre (défaut du registre
        si absente) — l'impulsion compte depuis le défaut, l'effet d'offre depuis le
        droit en vigueur (``references_d_offre_des_parts_investies``)."""
        total = 0.0
        defauts = self._get_default_values().get(measure_id, {})
        for param, part in self.PARTS_INVESTIES.get(measure_id, {}).items():
            defaut = defauts.get(param, 0)
            reference = (references or {}).get(param, defaut)
            valeur = lire(param, reference)
            if (isinstance(valeur, (int, float)) and not isinstance(valeur, bool)
                    and isinstance(reference, (int, float))):
                total += part * (valeur - reference)
        return total

    # Lot 5c (réfutation M1) : leviers qui COUPENT la ligne « Dotations » des dépenses
    # (la même ligne de 120 Md€ que déplace le curseur ``collectivites.dotation`` ;
    # depuis le découpage du 23/11/2026, la ligne « collectivites » a une base nulle
    # et les 120 Md€ ne vivent plus que dans l'assiette EN ATTENTE du rabot,
    # ``ASSIETTES_RABOT_V091_2025_EN_ATTENTE``) : la part investie de leur coupe
    # est publiée dans leur impact (``depenses_investissement``, impulsion) et,
    # en mode cadre, nourrit le canal d'offre du capital public local, depuis une
    # référence nulle (le statu quo ne porte pas cette coupe).
    COUPES_DE_DOTATION = frozenset({'rabot_uniforme'})

    def part_investie_d_une_variation_de_dotation(self, variation: float) -> float:
        """Part investie (Md€) d'une variation de la dotation aux collectivités : la
        part du registre ``PARTS_INVESTIES`` (``PART_DOTATION_INVESTIE``), la même
        pour le curseur et pour la coupe du rabot (source unique de la part)."""
        return self.PARTS_INVESTIES['collectivites']['dotation'] * variation

    def part_investie_des_coupes_de_dotation(self) -> float:
        """Part investie (Md€) des coupes de dotation de l'année par les leviers de
        ``COUPES_DE_DOTATION`` : leur ``depenses_investissement`` publié (le même
        montant que l'impulsion, plafonds compris), un levier en échec exclu."""
        total = 0.0
        for levier in sorted(self.COUPES_DE_DOTATION):
            impact = (getattr(self, '_last_impacts', None) or {}).get(levier)
            if isinstance(impact, dict) and not impact.get(HANDLER_FAILED_KEY):
                part = impact.get('depenses_investissement', 0) or 0
                if isinstance(part, (int, float)) and not isinstance(part, bool):
                    total += float(part)
        return total

    def masse_organique_nominale(self, ligne: str, base_2025: float) -> float:
        """Masse en euros de l'année d'une ASSIETTE de ``base_2025`` (Md€ de 2025)
        qui suit la ligne de dépense ``ligne`` sur son seul chemin ORGANIQUE :
        base × facteur organique de la ligne (son rythme) × indice de prix des
        dépenses de l'année, SANS la composante votée de la ligne
        (``depense/trajectoires.py`` : un montant fixé par une loi n'entre dans
        l'assiette d'aucun levier). Lue par les leviers qui lisent une ligne,
        après ``calculate_expenditures`` de l'année. Même ordre d'opérations que
        ``masse_categorie_nominale`` (niveau chaîné ÷ Σ des volumes des lignes) :
        avec la base de la ligne et une composante votée nulle, identique au bit
        à la masse de la ligne."""
        return (base_2025 * self._spending_factors[ligne] * self.depenses_primaires_precedentes
                / self._volume_des_lignes())

    def references_d_offre_des_parts_investies(self, measure_id: str,
                                               annee: int) -> Optional[Dict[str, float]]:
        """Référence de l'effet d'offre des paramètres de ``PARTS_INVESTIES`` d'un
        levier l'année ``annee`` (lot 5c) : leur valeur dans le droit en vigueur
        DE CETTE ANNÉE, lu dans le cadre de la simulation
        (``CadreTemporel.droit_en_vigueur_de`` : droit réajusté, valeurs datées
        comprises ; un paramètre absent du droit garde le défaut, que le statu quo
        hérite alors). Le statu quo, qui applique ce droit, ne consomme donc aucune
        offre (contrat W6-10). ``None`` en mode historique : ce mode n'applique pas
        le droit en vigueur (il ne lit pas même son fichier) ; la part investie n'y
        a pas d'effet d'offre — son impulsion, comptée depuis le défaut, si."""
        cadre_temporel = getattr(self, '_cadre', None)
        droit = cadre_temporel.droit_en_vigueur_de(annee) if cadre_temporel is not None else None
        if droit is None:
            return None
        bloc = droit.get(measure_id)
        bloc = bloc if isinstance(bloc, dict) else {}
        return {param: float(bloc[param]) for param in self.PARTS_INVESTIES.get(measure_id, {})
                if isinstance(bloc.get(param), (int, float)) and not isinstance(bloc.get(param), bool)}

    # Mesures de transfert direct (decay rapide)
    # Release E (socle) : ``prestations_menages`` (prestations de solidarité et
    # pensions en montant) prend le multiplicateur des transferts dans les deux
    # sens et leur profil de décroissance.
    TRANSFER_MEASURES = frozenset([
        'chomage_alloc', 'retraites', 'asu', 'smic',
        'prestations_indexation', 'abattement_retraites',
        'prestations_menages',
    ])

    # Lot 5e (arbitrage du mainteneur attendu) : leviers hors TRANSFER_MEASURES dont
    # le canal ménages ``prestations`` n'est PAS reclassé au traitement des
    # transferts (engine/growth.py, flux_par_levier). La santé : ce canal y porte les
    # franchises et participations, un reste à charge sur des remboursements de
    # soins, c'est-à-dire une prestation EN NATURE (SEC 2010 D.632), pas en espèces ;
    # cas laissé en l'état, en attente d'un arbitrage. Tout autre émetteur du canal
    # hors des leviers de transfert est reclassé (tests/test_prestations_hors_transferts.py
    # dérive les émetteurs du registre des paramètres).
    PRESTATIONS_NON_RECLASSEES = frozenset({'sante'})

    # Lot SMIC (arbitrage du mainteneur du 16/11/2026 : chaque poste selon sa
    # nature) : leviers de transfert dont la RECETTE prend le profil des impôts
    # (engine/growth.py, _stocker_impulsions). Le SMIC : ses prélèvements des
    # salariés, son impôt sur le revenu et ses allègements de charges des
    # employeurs sont des impôts ; sa dépense (paie publique, prestations) garde
    # le profil des transferts. Toute autre recette d'un levier de transfert garde
    # le profil de son levier.
    RECETTES_AU_PROFIL_DES_IMPOTS = frozenset({'smic'})

    # Release E (socle) : flux dont la contrepartie DIRECTE est un agent non
    # résident (budget de l'Union européenne, bénéficiaires de l'aide
    # extérieure) : multiplicateur intérieur nul, aucune impulsion keynésienne
    # stockée (engine/growth.py, _stocker_impulsions). Le montant reste dans le
    # solde, la dette et l'effort qui nourrit la prime de taux (effet de
    # financement). Un impôt payé par une entreprise établie en France garde le
    # multiplicateur fiscal, quels que soient ses actionnaires.
    MESURES_HORS_DEMANDE_INTERIEURE = frozenset({'transferts_etranger'})

    @staticmethod
    def _get_decay_profile(measure_id):
        """Retourne le profil de décroissance adapté au type de mesure."""
        if measure_id in BudgetSimulatorV45.INVESTMENT_FLOW_MEASURES:
            return BudgetSimulatorV45.DECAY_PROFILE_INVEST
        if measure_id in BudgetSimulatorV45.TRANSFER_MEASURES:
            return BudgetSimulatorV45.DECAY_PROFILE_TRANSFERS
        return BudgetSimulatorV45.DECAY_PROFILE_TAXES

    def __init__(self, periods: int = 10, mesures: Dict = None, *,
                 annee_debut: int | None = None, rampe: Dict | None = None,
                 profils: Dict | None = None):

        # Paramètres de base INSEE/Eurostat 2025 (from constants.py)
        self.base_params = {
            'pib_base': PIB_BASE_2025_MD_EUR,
            'dette_ratio': DETTE_RATIO_2025,
            'recettes_base': RECETTES_BASE_MD_EUR,
            'depenses_base': DEPENSES_BASE_MD_EUR,
            'chomage_base': CHOMAGE_BASE,
            'chomage_nairu': CHOMAGE_NAIRU,
            'gini_base': GINI_BASE,
            'inflation_base': INFLATION_BASE,
            'croissance_potentielle': CROISSANCE_POTENTIELLE,
            'croissance_2025': CROISSANCE_2025,
            'taux_interet_base': TAUX_INTERET_BASE,
            # amorcage_depenses_y1 / erosion_recettes : RETIRÉS (refonte 2026-06).
            # L'amorçage Y1 disparaît avec la bridging year (récurrence unique
            # dès Y1) ; l'érosion forfaitaire disparaît avec l'élasticité
            # unitaire (cf. tombstones dans constants.py).
        }

        self.economic_coeffs = {
            'okun': -0.35,
            # Aucun coefficient dette → croissance : limite déclarée, sources dans
            # constants.py (« Dette et croissance »).
            'inflation_inertia': INFLATION_INERTIE,  # source unique constants.py (v0.6.3 : 0,50 littéral nu → 0,33 encadré)
            # FIX: ancien 0.40 (positif) signifiait "chômage élevé → plus de croissance"
            # ce qui est économiquement faux. Quand le SMIC augmente le chômage,
            # l'ancien code récompensait ce chômage par un boost de croissance.
            # Le canal chômage→croissance est DÉJÀ capturé par l'output_gap
            # (via Okun : croissance → chômage → output_gap → croissance future).
            # Mettre à 0 élimine le double-comptage sans affecter le baseline
            # (chômage France ~7.6% ≈ NAIRU 7.5%, gap quasi-nul).
            'chomage_gap_weight': 0.0,
        }

        self.demography = {
            'population': 68.6,
            'taux_natalite': 0.010,
            'taux_mortalite': 0.009,
            'solde_migratoire': 0.002,
            'taux_vieillissement': 0.003
        }

        # Lignes de la dépense primaire de 2025 (Md€ de 2025) : source unique
        # budget_simulator/depense/lignes.py, lue ici sans recopie ; « autres »
        # y est calculée (primaire INSEE 2025 − Σ des autres lignes), jamais
        # tapée (Σ lignes == primaire officiel, test_baseline_properties::test_d).
        self.spending_categories_base = dict(BASES_LIGNES_2025)

        # Facteurs de croissance réelle cumulés par catégorie. Depuis la refonte
        # « assemblage temporel » (2026-06), ils ne portent PLUS le niveau des
        # dépenses (porté par le chaînage depenses_primaires_precedentes) : ils
        # servent de clé de répartition (poids dans g_vol) et de base dynamique
        # pour le rabot Montaigne (consommateur cross-mixin).
        self._spending_factors = {cat: 1.0 for cat in self.spending_categories_base}

        # Niveau nominal ORGANIQUE (avant mesures, hors intérêts) de l'année
        # précédente — état chaîné de la récurrence unique des dépenses
        # (engine/expenditures.py). Init = Σ catégories = primaire INSEE 1649,3.
        self.depenses_primaires_precedentes = sum(self.spending_categories_base.values())

        # Impulsion budgétaire : celle du budget de l'ANNÉE, évalué hors de son
        # effet propre, agit dès cette année (lot 6, calendrier de l'impulsion ;
        # jusque-là, la macro de l'année lisait le budget de t−1 dans
        # _last_impacts). L'effort agrégé de t−1, l'effort intérieur et la
        # part d'investissement de l'expansion ne sont plus des états (lot 1 :
        # leurs lecteurs, terme d'inflation, cicatrice et éviction, sont retirés).

        # Sauvegarde de la baseline initiale pour reset entre simulations.
        # Les réformes structurelles ajustent spending_categories_base pour que
        # les années suivantes partent d'une base cohérente avec les mesures.
        self._spending_categories_base_initial = dict(self.spending_categories_base)

        # Rythmes RÉELS (hors prix) par ligne, avec ruptures datées : source
        # unique budget_simulator/depense/rythmes.py ; calculate_expenditures
        # lit le rythme de l'année CIVILE simulée (rythmes_depense).
        # spending_growth_rates en est DÉRIVÉ (rythme de la première rupture) pour
        # ses lecteurs existants (indice de la masse salariale publique de base,
        # engine/orchestrator.py) ; il n'est pas lu par la dépense de base.
        self.rythmes_depense = copie_des_rythmes()
        self.spending_growth_rates = rythmes_premiere_periode(self.rythmes_depense)

        # Suppléments votés (budget_simulator/data/trajectoires_votees.json,
        # depense/trajectoires.py) : composante votée de chaque ligne (volume,
        # Md€ de 2025), DANS la chaîne des lignes (engine/expenditures.py), et
        # mémoire de chaque trajectoire après sa dernière année votée. Les deux
        # états repartent à zéro avec la simulation (_reset_state).
        self._trajectoires_votees = trajectoires_en_vigueur()
        self._composantes_votees = {cat: 0.0 for cat in self.spending_categories_base}
        self._etat_trajectoires = {}

        self.public_service = {
            'effectifs': 5500000,
            'departs_annuels': 275000,
            'cout_moyen': 54545
        }

        self.periods = periods
        self.annee_base = 2025
        # Cadre temporel (v0.7.0, engine/cadre.py) : année de début du
        # programme demandée par l'appelant (None = mode historique, programme
        # dès 2026 comme en v0.6.11). Validée et rendue effective par
        # simulate(), qui pose self._cadre.
        self.annee_debut = annee_debut
        # Rampe générique (v0.7.0, lot D) : {annees, leviers}, mode cadre seul.
        self.rampe = rampe
        # Profils temporels (release E, chantier W1, engine/cadre.py) :
        # {"levier.parametre": {forme, annee?}}, mode cadre seul ; validés par
        # simulate() (CadreTemporel.preparer).
        self.profils = profils
        self.mesures = mesures or {}
        self.debug_logs = []
        self._last_impacts = {}  # Initialisation par défaut pour éviter AttributeError

        self.measure_handlers: Dict[str, Handler] = {
            # EFFICIENCE RECETTES & DÉPENSES
            'fraude_fiscale': self._apply_fraude_fiscale,
            'fraude_sociale': self._apply_fraude_sociale,
            'optimisation_dette': self._apply_optimisation_dette,
            # COMPÉTITIVITÉ DES ENTREPRISES
            'niches_fiscales_tge': self._apply_niches_fiscales_tge,
            'niches_sociales_tge': self._apply_niches_sociales_tge,
            'subventions_tge': self._apply_subventions_tge,
            'cotisations_patronales': self._apply_cotisations_patronales,
            'impots_production': self._apply_impots_production,
            'is_exceptionnel_tge': self._apply_is_exceptionnel_tge,
            # FONCTION PUBLIQUE
            'fonction_publique_reforme': self._apply_fonction_publique_reforme,
            'fonction_publique': self._apply_fonction_publique,
            # FISCALITÉ CLASSIQUE
            'impot_societes': self._apply_impot_societes,
            'tva_rate': self._apply_tva_rate,
            'impot_revenu': self._apply_impot_revenu,
            'csg': self._apply_csg,
            'cotisations_salariales': self._apply_cotisations_salariales,
            'elargissement_ir': self._apply_elargissement_ir,
            'fiscalite_patrimoine': self._apply_fiscalite_patrimoine,
            # SOCIAL & RETRAITES
            'retraites': self._apply_retraites,
            'chomage_alloc': self._apply_chomage_alloc,
            'sante': self._apply_sante,
            'asu': self._apply_asu,
            # NOUVELLES MESURES 2026 (PLF/PLFSS)
            'abattement_retraites': self._apply_abattement_retraites,
            'prestations_indexation': self._apply_prestations_indexation,
            # INVESTISSEMENTS STRATÉGIQUES (Compétitivité long terme - IMD/OCDE)
            'transition_ecologique': self._apply_transition_ecologique,
            'education': self._apply_education,
            'recherche_publique': self._apply_recherche_publique,
            # NOUVELLES MESURES PRÉSIDENTIELLE 2027
            'smic': self._apply_smic,
            'isf_climatique': self._apply_isf_climatique,
            'tva_energie': self._apply_tva_energie,
            'taxe_superprofits': self._apply_taxe_superprofits,
            'exonerations_salaires': self._apply_exonerations_salaires,
            # SCÉNARIOS INSTITUT MONTAIGNE
            'rabot_uniforme': self._apply_rabot_uniforme,
            # RELEASE E (socle : squelettes neutres ; corps par les chantiers
            # W2 à W4). Les deux autres leviers de la release,
            # depenses_publiques et transferts_etranger, sont des formules
            # ASTEVAL de policy_measures.json.
            'prestations_menages': self._apply_prestations_menages,
            'droits_succession': self._apply_droits_succession,
            'fiscalite_indirecte': self._apply_fiscalite_indirecte,
            'impot_revenu_cible': self._apply_impot_revenu_cible,
            'recette_exceptionnelle': self._apply_recette_exceptionnelle,
            'impot_plancher_patrimoine': self._apply_impot_plancher_patrimoine,
            'fiscalite_capital': self._apply_fiscalite_capital,
            'multinationales': self._apply_multinationales,
            'operations_financieres': self._apply_operations_financieres,
        }
        self.validator = EconomicValidator()
        self.multipliers = FiscalMultipliers()
        self.aeval = Interpreter()

        self.dette_courante = self.base_params['pib_base'] * self.base_params['dette_ratio']
        self.recettes_precedentes = self.base_params['recettes_base']
        self.gini_courant = self.base_params['gini_base']
        self.gini_cible_cumul = 0.0  # Décalage cumulé de la cible vs gini_base, en points DÉJÀ rescalés (× GINI_IMPACT_SCALE) ; cible = gini_base + ce décalage (cf orchestrator)
        self.inflation_precedente = self.base_params['inflation_base']
        # TVA à taux réduits (release E, contre-vérification I1) : recette déjà
        # passée dans les prix (Md€) et effet d'inflation correspondant, lus et
        # écrits par calculate_inflation (engine/inflation.py).
        self._passage_tva_reduite = (0.0, 0.0)
        # Part de la TVA dans l'inflation de la dernière année calculée, et dans le
        # prix du PIB (facteur, 1 sans TVA) : engine/inflation.py et
        # engine/orchestrator.py (vague du moteur, 23/11/2026).
        self.inflation_part_tva = 0.0
        self.part_tva_prix_pib = 1.0
        # croissance_precedente : RETIRÉ (refonte 2026-06) — état devenu write-only
        # (les flux consomment désormais la croissance contemporaine, la macro
        # l'impulsion du budget de l'année depuis le lot 6, levier par levier).

        self.pib_reel_base2025 = self.base_params['pib_base']
        self.pib_nominal = self.base_params['pib_base']
        self.deflateur_cumule = 1.000
        # Inflation contemporaine par année CIVILE, écrite par simulate() avant
        # les handlers (v0.6.7) : mémoire des revalorisations passées pour les
        # handlers qui cumulent un écart de prix (désindexation des prestations).
        self._inflation_par_annee: Dict[int, float] = {}
        # PIB nominal de chaque année CIVILE, tel que reçu par apply_measures
        # (release E, socle) : assiette d'un impôt à taux suivie depuis son
        # année source (_indice_pib_source).
        self._pib_nominal_par_annee: Dict[int, float] = {}
        # Indice de prix des dépenses de chaque année CIVILE, tel que le moteur
        # l'a calculé cette année-là (lot SMIC) : référence du SMIC portée à
        # l'année d'origine du levier (handlers/additionnels._smic_de_reference).
        self._indice_prix_par_annee: Dict[int, float] = {}
        # PIB nominal de RÉFÉRENCE (programme vide du même mode), lu par le stock
        # de base du canal recherche (_pib_de_reference) ; calculé à la première
        # lecture de chaque simulation. _est_reference : vrai pour la simulation
        # de référence elle-même, qui se lit alors elle-même (jamais remis à zéro).
        self._pib_reference: Dict[int, float] | None = None
        self._est_reference = False

        self.output_gap_courant = OUTPUT_GAP_INITIAL  # source unique (constants.py)
        self.debt_structure = {
            'taux_moyen': 0.019,
            'taux_marginal': 0.036,      # sans lecteur (relevé du 26/11/2026)
            'maturite_moyenne': 8.0
        }

        # Tracker paramètres mesures (pour impacts Gini one-time)
        self._measure_params_tracker = {}
        # Cadre temporel (v0.7.0, lot C) : origine d'horloge des leviers modifiés
        # par le programme (lue par _origine), monde d'évaluation actif et
        # mondes de la composition (posés par simulate()).
        self._origines_courantes = {}
        self._monde_actif = None
        self._mondes = None
        # Impulsions budgétaires (v0.6.7, engine/growth.py `_stocker_impulsions`) :
        # une par levier, par flux et par année où son effort VARIE, puis son
        # effet décroît selon le profil empirique du levier sur 6 ans.
        # {(année, levier, flux, sens): (variation % PIB, k ≥ 0, profil)}
        self._fiscal_impulses = {}
        # Effort de chaque (levier, flux) lu au budget précédent, en % du PIB :
        # référence de la variation de l'année.
        self._niveaux_impulsion = {}
        self.measure_registry = self._load_measure_config()
        self.debug_logs.append(f"Measure registry: {list(self.measure_registry.keys())}")
        self.mesures = mesures or {}
        self.debug_logs.append(f"Mesures actives: {list(leviers_presents(self.mesures).keys())}")

        self._potential_growth_bonus = 0.0   # Bonus potentiel structurel (offre)
        self._supply_years = {}              # {measure_key: années actives}
        self._supply_bonus_by_key = {}       # {measure_key: bonus accumulé} pour dépréciation progressive
        self._supply_stock = {}              # {measure_key: stock ajouté, Md€} (canaux en forme stock, lot 2)
        self._supply_flux = {}               # {measure_key: [écart de dépense de chaque année]}
        # Offre de TRAVAIL (v0.6.1) : état dédié, distinct du bonus d'offre
        # structurel ci-dessus. Alimenté par personne à ce stade — le canal
        # emploi seniors est le lot suivant. Il existe déjà parce que le
        # lecteur unique croissance_potentielle_totale() doit l'agréger : un
        # canal d'offre de travail NE DOIT PAS transiter par
        # base_params['croissance_potentielle'], que update_potential_growth
        # clippe dans ses bornes d'hystérèse (relatives au tendanciel de départ
        # depuis v0.6.7, constants.py) et mute en place (hystérèse) — il y
        # serait écrêté ET rendu permanent alors qu'il est transitoire.
        # v0.6.1 lot 3 : son producteur est GrowthMixin.update_labour_supply
        # (canal emploi seniors), qui écrit AUSSI _labour_supply_level.
        self._labour_supply_bonus = 0.0
        # NIVEAU de PIB déjà acquis par le canal d'offre de travail (fraction
        # de PIB). Le bonus ci-dessus n'en est que l'INCRÉMENT annuel : sans
        # cet état, un effet de NIVEAU serait relu comme un effet de TAUX et
        # composerait année après année (l'erreur retirée de la v0.6.0).
        self._labour_supply_level = 0.0
        # Bosse de chômage seniors appliquée l'année précédente. Retirée de
        # l'état reporté par calculate_unemployment avant la récurrence : un
        # écart de NIVEAU laissé dans l'état s'accumulerait vers ~16,7 fois
        # sa valeur (convergence NAIRU).
        self._chomage_seniors_prev = 0.0

        # Valeur user de croissance_potentielle avant mutation par simulate()
        self._pre_simulate_croissance_potentielle = self.base_params['croissance_potentielle']

        self._validate_initial_consistency()
        _log_debug(self.debug_logs, f"FIN __init__: recettes_precedentes = {self.recettes_precedentes:.1f}")

    def _reset_state(self):
        """Réinitialise tous les attributs mutés pendant simulate() à leurs valeurs initiales.

        Sans ce reset, un second appel à simulate() démarre depuis l'état final
        du premier appel (dette accumulée, PIB dévié, output gap décalé, etc.)
        et produit des résultats complètement différents.
        """
        # Restaurer croissance_potentielle à la valeur user (mutée par _update_potential_growth)
        self.base_params['croissance_potentielle'] = self._pre_simulate_croissance_potentielle

        # --- Comptabilité macro ---
        self.dette_courante = self.base_params['pib_base'] * self.base_params['dette_ratio']
        self.pib_nominal = self.base_params['pib_base']
        self.pib_reel_base2025 = self.base_params['pib_base']
        self.output_gap_courant = OUTPUT_GAP_INITIAL  # source unique (constants.py)
        self.deflateur_cumule = 1.000

        # --- Mémoire inter-années ---
        self._inflation_par_annee = {}
        self._pib_nominal_par_annee = {}
        self._pib_reference = None
        self._indice_prix_par_annee = {}
        self.inflation_precedente = self.base_params['inflation_base']
        # TVA à taux réduits (release E, contre-vérification I1) : recette déjà
        # passée dans les prix (Md€) et effet d'inflation correspondant, lus et
        # écrits par calculate_inflation (engine/inflation.py).
        self._passage_tva_reduite = (0.0, 0.0)
        # Part de la TVA dans l'inflation et dans le prix du PIB (cf. __init__).
        self.inflation_part_tva = 0.0
        self.part_tva_prix_pib = 1.0
        self.recettes_precedentes = self.base_params['recettes_base']
        self.gini_courant = self.base_params['gini_base']
        self.gini_cible_cumul = 0.0  # Décalage cumulé de la cible vs gini_base, en points DÉJÀ rescalés (× GINI_IMPACT_SCALE) ; cible = gini_base + ce décalage (cf orchestrator)

        # --- Structure de dette ---
        self.debt_structure['taux_moyen'] = self.base_params['taux_interet_base']

        # --- Démographie ---
        self.demography['population'] = 68.6

        # --- Historique et trackers ---
        self._last_impacts = {}
        self._measure_params_tracker = {}
        # Cadre temporel (v0.7.0) : horloges et mondes, posés par simulate().
        self._origines_courantes = {}
        self._monde_actif = None
        self._mondes = None
        # Dédup des WARNING PARAM_DOMAIN_CLAMP : portée = une simulation
        # (ré-armé ici pour qu'un second simulate() ré-alerte).
        self._domain_clamp_warned = set()
        # Rapport d'entrée/sortie (v0.6.7), même portée : corrections
        # (entrée clampée/retirée, levier en échec, sortie bornée → `valid`
        # faux) et avis (bloc vide, plafond 5 % PIB : lus tels quels).
        self._corrections = {}
        self._avis = {}
        # Écrêtages de domaine structurés (v0.7.2), même portée :
        # report['leviers_ecretes'].
        self._ecretages = {}
        # Rabots du curseur effectifs par le vivier de départs (v0.7.2, revue
        # passe 1), par année : report['leviers_ecretes'] (motif « vivier »).
        self._rabots_vivier = {}
        self._fiscal_impulses = {}  # Reset profils temporels multiplicateurs
        self._niveaux_impulsion = {}
        self._potential_growth_bonus = 0.0
        self._supply_years = {}
        self._supply_bonus_by_key = {}
        self._supply_stock = {}
        self._supply_flux = {}
        # Canal emploi seniors (v0.6.1) : transitoire, jamais reporté d'une
        # simulation à l'autre — les trois états forment un accumulateur.
        self._labour_supply_bonus = 0.0
        self._labour_supply_level = 0.0
        self._chomage_seniors_prev = 0.0

        # --- Spending baseline et compound itératif ---
        self.spending_categories_base = dict(self._spending_categories_base_initial)
        self._spending_factors = {cat: 1.0 for cat in self.spending_categories_base}
        self.depenses_primaires_precedentes = sum(self.spending_categories_base.values())
        # Suppléments votés : composantes nulles en 2025 (elles ne comptent que
        # ce qui est voté au-delà de 2025), mémoire des trajectoires vidée.
        self._composantes_votees = {cat: 0.0 for cat in self.spending_categories_base}
        self._etat_trajectoires = {}

        # --- Attributs créés dynamiquement pendant la simulation ---
        if hasattr(self, '_chomage_params_prev'):
            del self._chomage_params_prev

        # --- Debug logs (repartir propre) ---
        self.debug_logs = []

        # (v0.6.7) Plus de `np.random.seed(42)` ici : le moteur ne tire plus
        # aucun hasard (bruits de croissance et d'inflation retirés,
        # engine/growth.py). Le déterminisme ne repose plus sur l'état global
        # du générateur numpy, partagé par tout le processus :
        # tests/test_deterministe_v067.py.

    def _load_measure_config(self):
        """Charge la configuration des mesures depuis JSON.

        Délègue le chargement (et le cache module-level) à config.load_policy_config(),
        qui lève RuntimeError de manière explicite en cas de fichier manquant ou corrompu.
        """
        from .config import load_policy_config
        self.policy_config = load_policy_config()
        self.measure_registry = {m['id']: m for m in self.policy_config.get('mesures', [])}
        _log_debug(self.debug_logs, f"✓ {len(self.measure_registry)} mesures chargées")

        # IMPORTANT: Ajouter automatiquement TOUTES les mesures avec handlers
        # (même si elles existent dans JSON, pour garantir que handlers sont disponibles)
        for measure_id in self.measure_handlers.keys():
            if measure_id not in self.measure_registry:
                self.measure_registry[measure_id] = {
                    'id': measure_id,
                    'type': 'complexe',
                    'cible': 'mixte'
                }
                _log_debug(self.debug_logs, f"✓ Mesure {measure_id} ajoutée au registry (fallback handler)")

        return self.measure_registry

    def _validate_initial_consistency(self):
        """Valide la cohérence des paramètres initiaux"""
        defaults_code = self._get_default_values()
        inconsistencies = []

        for measure_id in self.measure_registry:
            if measure_id not in defaults_code:
                inconsistencies.append(f"Mesure {measure_id} dans JSON mais pas dans defaults")

        if inconsistencies:
            _log_debug(self.debug_logs, "⚠ INCOHÉRENCES CONFIGURATION:")
            for inc in inconsistencies:
                _log_debug(self.debug_logs, f"  - {inc}")
        else:
            self.debug_logs.append("✓ Configuration cohérente")

    def _get_default_values(self) -> Dict:
        # Source unique des défauts : config.load_default_values() (DRY,
        # pas de dict ré-inliné — verrouillé par test_param_contract_cleanup).
        from .config import load_default_values
        return load_default_values()

    def _origine(self, levier: str) -> int:
        """Origine de l'HORLOGE d'un levier (v0.7.0, lot C) : l'année à partir de
        laquelle ses phasages, montées en charge et effets d'entrée en vigueur
        se comptent. ``POLICY_START_YEAR`` (2026) pour le droit en vigueur et en
        mode historique ; ``annee_debut`` pour un levier que le programme
        modifie, dans les mondes « programme » et « droit au début » de la
        composition (engine/cadre.py) et pour les lecteurs latéraux à partir du
        début. Les handlers lisent l'horloge de CHAQUE levier qu'ils lisent
        (lectures croisées : l'ASU pour la fraude sociale, la réforme FP pour
        les effectifs) — jamais la constante globale."""
        return self._origines_courantes.get(levier, POLICY_START_YEAR)

    def _reference_du_calendrier(self, levier: str, param: str, annee: int):
        """Référence d'un paramètre l'année ``annee`` (relecture adverse finale
        de la release E, I-1) : la valeur qu'un calendrier « une seule année »
        applique hors de son année — en mode cadre, celle du droit en vigueur DE
        CETTE ANNÉE (``CadreTemporel.droit_en_vigueur_de``), à défaut son neutre
        ou le défaut du moteur (``cadre.reference_du_profil``, la fonction même
        du calendrier : égalité exacte avec la valeur qu'il pose) ; en mode
        historique et hors simulation, le défaut. Lue par les leviers
        d'indexation pour reconnaître le RETOUR à la référence, quelle que soit
        sa valeur, et non par égalité à un littéral."""
        cadre_temporel = getattr(self, '_cadre', None)
        droit = cadre_temporel.droit_en_vigueur_de(annee) if cadre_temporel is not None else None
        return reference_du_profil(levier, param, droit or {})

    def _indice_pib_source(self, annee_source: int, gdp: float) -> float:
        """Indice d'assiette d'un impôt à TAUX (release E, règle R-IDX du
        contrat) : ``gdp / PIB(annee_source)``. L'assiette, sourcée à une année
        donnée, suit le PIB nominal depuis cette année — un résultat qui ne
        dépend pas de l'année d'entrée du programme. ``PIB(2025)`` = PIB de
        base du moteur (constants.PIB_BASE_2025_MD_EUR) ; toute autre année =
        PIB nominal enregistré par apply_measures, ``RuntimeError`` si elle ne
        l'est pas encore (lecture prématurée : défaut du moteur, jamais un 1,0
        silencieux). Les montants en Md€ ne passent JAMAIS par cet indice."""
        if annee_source == 2025:
            return gdp / PIB_BASE_2025_MD_EUR
        pib_source = self._pib_nominal_par_annee.get(annee_source)
        if pib_source is None:
            raise RuntimeError(
                f"PIB nominal de l'année source {annee_source} non encore enregistré "
                f"(années connues : {sorted(self._pib_nominal_par_annee)}) — "
                "indice d'assiette lu avant que l'année ait été simulée")
        return gdp / pib_source

    def _simuler_le_pib_de_reference(self) -> Dict[int, float]:
        """PIB nominal interne, année par année, du BUDGET VOTÉ simulé dans le
        même mode, avec le même début de cadre et le même horizon que la
        simulation en cours : la requête qui n'a que la clé « la loi » de l'âge
        (``REQUETE_DE_REFERENCE``). En mode cadre, c'est le droit en vigueur
        réajusté avec l'âge légal, identique au bit à « Budget 2026 voté » du
        site ; en mode historique, qui ne lit pas le droit en vigueur, le statu
        quo du moteur avec l'âge légal. Pas la requête vide : elle demande
        62 ans et 9 mois chaque année (atteints en 2032), une mesure. Une référence commune :
        le canal recherche en tire son stock de base (_stock_de_base_du_canal),
        pour que la même dépense de recherche rapporte la même chose quel que
        soit le reste du programme (arbitrage du mainteneur du 23/11/2026).

        Calculée par une simulation complète, à la demande : seulement quand le
        programme déplace le stock de recherche, une fois par simulation
        (environ 23 ms pour dix ans, la durée d'une simulation). Aucune lecture
        de l'avenir de la simulation en cours : la référence est un chemin
        exogène, dont le canal ne lit que l'année qui se clôt et la précédente.
        La simulation de référence se lit elle-même (_est_reference) : un droit
        en vigueur qui déplacerait un jour le stock de recherche ne ferait pas
        boucler le calcul. Hors simulation (aucun mode établi) ou en échec :
        PibDeReferenceIndisponible, jamais un stock figé en silence."""
        cadre_temporel = getattr(self, '_cadre', None)
        if cadre_temporel is None:
            raise PibDeReferenceIndisponible(
                "PIB en valeur de référence indisponible : aucun mode établi (appel hors de simulate())")
        if self._est_reference:
            return self._pib_nominal_par_annee
        debut = cadre_temporel.annee_debut if cadre_temporel.actif else None
        reference = BudgetSimulatorV45(periods=self.periods, mesures=copy.deepcopy(REQUETE_DE_REFERENCE),
                                       annee_debut=debut)
        reference._est_reference = True
        try:
            reference.simulate()
        except Exception as e:
            raise PibDeReferenceIndisponible(
                f"PIB en valeur de référence indisponible : la simulation du programme vide "
                f"(début {debut or 'historique'}, {self.periods} ans) a échoué ({e!r})") from e
        return dict(reference._pib_nominal_par_annee)

    def _mode_cadre(self) -> bool:
        """Vrai pendant une simulation en mode cadre (v0.7.0, engine/cadre.py) :
        les règles propres au cadre 2027-2032 (rampe de mandat des postes
        d'enseignants) ne s'appliquent pas au mode historique."""
        cadre_temporel = getattr(self, '_cadre', None)
        return cadre_temporel is not None and cadre_temporel.actif

    def _ponctuel(self, cle: str, params_dict: Dict) -> Tuple[str, Dict | None]:
        """Déclencheur d'un effet PONCTUEL (v0.7.0, lot B) : ``('premier', None)``
        la première fois que ``cle`` est vue, ``('change', précédents)`` si les
        paramètres diffèrent de ceux du dernier déclenchement, ``('inchange',
        None)`` sinon. Le traqueur est mis à jour au déclenchement.

        Chaque sous-effet a sa clé (``<levier>``, ``<levier>_emploi``…) : une clé
        ne sert qu'à UN appel par année et par levier."""
        if cle not in self._measure_params_tracker:
            self._measure_params_tracker[cle] = params_dict.copy()
            return 'premier', None
        precedents = self._measure_params_tracker[cle]
        if params_dict == precedents:
            return 'inchange', None
        self._measure_params_tracker[cle] = params_dict.copy()
        return 'change', precedents

    def _effet_ponctuel(self, cle: str, params_dict: Dict, effet):
        """Effet PONCTUEL au changement de paramètres, en mode INCRÉMENT (v0.7.0,
        lot B ; dossier du dépôt parent ``docs/plans/passe-cadre-2027-2032.md``
        § 2.3).

        ``effet(params)`` = effet du NIVEAU ``params`` contre le défaut du levier,
        à l'état macro de l'année (un nombre, ou un tuple de nombres pour
        plusieurs canaux gatés par la même clé). Rend :
        - la première fois : ``effet(params)`` — exactement la valeur de
          l'ancien gating ``_is_first_year_change`` (mode historique
          bit-identique : les paramètres n'y changent jamais en cours de
          simulation) ;
        - à un changement : ``effet(params) − effet(précédents)``, l'INCRÉMENT
          (jusqu'en v0.6.11 : ``effet(params)`` en entier — la part déjà comptée
          était recomptée à chaque changement, et une rampe sur cinq ans comptait
          trois fois l'effet) ;
        - sinon : 0.

        Le cumul ne dépend donc que du niveau atteint, pas du chemin (propriété
        (d) des tests du cadre), exactement si ``effet`` ne lit que les
        paramètres, à l'état macro près sinon."""
        statut, precedents = self._ponctuel(cle, params_dict)
        if statut == 'premier':
            return effet(params_dict)
        if statut == 'inchange':
            valeur = effet(params_dict)
            return tuple(0.0 for _ in valeur) if isinstance(valeur, tuple) else 0.0
        apres, avant = effet(params_dict), effet(precedents)
        if isinstance(apres, tuple):
            return tuple(a - b for a, b in zip(apres, avant))
        return apres - avant

    def _is_first_year_change(self, measure_id: str, params_dict: Dict) -> bool:
        """Ancien déclencheur ponctuel (mode NIVEAU), conservé pour les
        consommateurs externes du moteur. Les handlers du moteur passent par
        ``_effet_ponctuel`` depuis v0.7.0. Vrai la première fois et à chaque
        changement de ``params_dict``."""
        return self._ponctuel(measure_id, params_dict)[0] != 'inchange'

    # =======================================================================
    # SECTION 1 (Efficience et organisation) → budget_simulator/handlers/efficience.py
    # =======================================================================

    # =======================================================================
    # SECTION 2 (Maîtrise des dépenses) → budget_simulator/handlers/depenses.py
    # =======================================================================

    # =======================================================================
    # SECTION 3 (Compétitivité des entreprises) → budget_simulator/handlers/competitivite.py
    # =======================================================================

    # =======================================================================
    # SECTION 4 (Pression fiscale ménages) → budget_simulator/handlers/fiscalite_menages.py
    # =======================================================================

    # =======================================================================
    # SECTION 5 (Investissements) → budget_simulator/handlers/investissements.py
    # =======================================================================

    # =======================================================================
    # SECTION 6 (Présidentielle 2027) → budget_simulator/handlers/additionnels.py
    # =======================================================================

    # =======================================================================
    # SECTION 6bis (Institut Montaigne) → budget_simulator/handlers/montaigne.py
    # =======================================================================

    # =======================================================================
    # SECTION 7 : AUTRES MESURES (Legacy - non dans ExploreCreateSection)
    # =======================================================================

    # =======================================================================
    # SECTION 8 : UTILITAIRES
    # =======================================================================


    def _apply_complex_measure(self, measure: Dict, params: Dict, year: int,
                              gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, Dict]:
        measure_id = measure['id']
        # INVARIANT : l'unique appelant (engine/orchestrator.py::apply_measures)
        # ne route ici que sous garde `if measure_id in self.measure_handlers`.
        # L'indexation directe est donc sûre — un KeyError signalerait une
        # violation de ce contrat (échec bruyant voulu, pas de fallback muet).
        handler = self.measure_handlers[measure_id]
        delta_spending, delta_revenue, impacts = handler(measure, params, year, gdp, inflation, unemployment)
        return delta_spending, delta_revenue, impacts
