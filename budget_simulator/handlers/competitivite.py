"""Section 3 — Compétitivité des entreprises.

Mesures couvertes (7 handlers) :
- ``niches_fiscales_tge`` : niches fiscales grandes entreprises (base 58 Md€).
  Suppression = +recettes, phasing 3 ans (CIR/ZFU/Dutreil). Effet compétitivité
  one-time.
- ``niches_sociales_tge`` : exonérations cotisations patronales TGE (base
  70 Md€). Coeff chômage neutralisé à 0 (anti double-comptage, capté par
  le multiplicateur fiscal du moteur — cf constants.py).
- ``subventions_tge`` : soutien public innovation/export/R&D (base 35 Md€).
  Suppression = -dépenses, perte compétitivité innovation LT.
- ``cotisations_patronales`` : taux patronal (base 27 %, range 15-35 %).
  Masse salariale ~48 % PIB. Effets emploi/chômage/compétitivité one-time.
- ``impot_societes`` : taux IS (base 25 %) + niches IS. Assiette = bénéfice
  fiscal imposable (~9,1 % PIB), élasticité DG Trésor 2017, ``np.clip`` sur
  les niches. Effet récession via ``self.base_params['pib_base']``.
- ``impots_production`` : impôts de production (base 97 Md€). Handicap
  compétitif France vs Allemagne, effet emploi capté via ``impact_chomage``.
- ``is_exceptionnel_tge`` : taxe exceptionnelle bénéfices TGE (base 8 Md€,
  max 15 Md€). Signal fiscal one-time.

Convention d'application :
- Effets ``competitivite`` / ``chomage`` / ``emploi`` PONCTUELS, émis au
  changement de paramètre par ``self._effet_ponctuel(<clé>, params, effet)``
  (chaque sous-effet a sa propre clé : ``<measure>``, ``<measure>_emploi``,
  etc.). Depuis v0.7.0, en INCRÉMENT : effet du niveau atteint moins effet du
  niveau au dernier déclenchement (la première fois : effet contre le défaut,
  comme avant) — une bascule ne recompte plus la part héritée, une rampe ne
  compte plus trois fois l'effet.
- Pouvoir d'achat (v0.6.8, arbitrage du mainteneur) : AUCUN effet direct.
  Un impôt sur les entreprises n'est pas un revenu des ménages ; il agit sur
  leur pouvoir d'achat par la croissance et l'emploi (salaires privés de
  l'indice RDB-moteur, ``engine/rdb.py``). Chaque handler émet des canaux
  ménages nuls (``menages``). Les anciens coefficients (impôts de production
  ×0,001/Md€ = 175 % de transmission, IS, cotisations patronales) ont disparu.
- Effet ``recettes`` : delta one-shot (montant_base - montant) pour les
  niches/subventions/IS exceptionnel ; proportionnel à la masse salariale
  pour les cotisations patronales.
- Voir docs/METHODOLOGIE.md § "Effets NIVEAU vs FLUX" pour le contrat de gating.

Sources principales :
- Cour des comptes 2023/2024, PLF 2024 (niches fiscales/subventions TGE).
- Commission des comptes 2024, OCDE 2025, Bozio-Wasmer 2024 (niches sociales).
- Kramarz & Philippon 2001, DARES 2024, DG Trésor 2019 (cotisations patronales).
- DGFiP 2024, INSEE comptes SNF 2023, IPP TAXIPP, DG Trésor 2017 (IS).
- INSEE 2024, France Stratégie 2024, CAE 2025 (impôts production).
- FMI 2023, Fipeco (IS exceptionnel TGE).

Couplages avec ``BudgetSimulatorV45`` (instance hôte du mixin) :
- LIT ``self.debug_logs``, la méthode ``self._effet_ponctuel`` (traqueur de
  l'hôte, seul état écrit — par l'hôte) et
  ``self.base_params['pib_base']`` (état/méthode de la base class,
  simulator.py).
- N'ÉCRIT aucun attribut d'instance : les 7 handlers sont purement
  fonctionnels (entrée params → sortie impacts). Seul effet de bord : append
  dans le sink de logs ``self.debug_logs`` via ``_log_debug`` (fourni par
  l'hôte, sans incidence sur les sorties de simulation). Aucun état propre
  au mixin. Invariant à préserver lors de tout refactor.
"""
from typing import TYPE_CHECKING, Dict, Tuple

import numpy as np

from ..constants import (
    COEFF_CHOMAGE_NICHES_SOCIALES_TGE,
    COEFF_COMPETITIVITE_NICHES_FISCALES_TGE,
    COEFF_COMPETITIVITE_NICHES_SOCIALES_TGE,
    COEFF_COMPETITIVITE_SUBVENTIONS_TGE,
    IMPOTS_PRODUCTION_COMPET_PAR_MD,
    IS_COMPET_PAR_MD,
    IS_EXCEPTIONNEL_COMPET_PAR_MD,
    PHASING_NICHES_FISCALES_TGE,
)
from .._logging import _log_debug
from ._phasing import _year_phasing
from ._types import ImpactsDict, canaux_menages


# Idiome mixin-self typing : NE PAS factoriser dans _types.py (casse la
# liaison self mypy + risque MRO). Réplication volontaire 7×. Cf Lot D.
if TYPE_CHECKING:
    from ._types import _SimulatorState

    _MixinBase = _SimulatorState
else:
    _MixinBase = object


class CompetitiviteMixin(_MixinBase):
    """Handlers Section 3 — Compétitivité des entreprises."""

    def _apply_niches_fiscales_tge(self, measure: Dict, params: Dict, year: int,
                                    gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, ImpactsDict]:
        """Niches fiscales TGE (avantages fiscaux grandes entreprises). Actuel 58 Md€ (70% de 83 Md€ total).
        Sources: Cour Comptes 2024, PLF 2024. Voir METHODOLOGIE.md."""
        montant = params.get('montant', 58)
        montant_base = 58

        # Phasing montee en charge : suppression de niches fiscales prend 3 ans en pratique
        # (CIR contractuel 5 ans, ZFU jusqu'en 2030, Pacte Dutreil...). Cour des comptes 2024 :
        # debouclage 30-50% Y1, 70% Y2, 100% Y3+.
        # Horloge du levier (v0.7.0).
        year_idx = max(0, year - self._origine('niches_fiscales_tge'))
        phasing = _year_phasing(year_idx, PHASING_NICHES_FISCALES_TGE)
        delta_revenue = (montant_base - montant) * phasing  # Suppression = +recettes

        # Impact compétitivité : ONE-TIME basé sur FISCALITÉ (DG Trésor)
        # Logique : Niches fiscales = avantages compétitifs pour TGE (15k entreprises)
        # Suppression = hausse charge fiscale effective → délocalisation + perte attractivité
        # Coefficient : -0.015 par Md€ (recalibré pour refléter impact réel incluant optimisation fiscale)
        # Référence : Impact moindre que impôts production (fiscalité ciblée vs généralisée)
        # Exemple : Suppression 58 Md€ → -58 × 0.015 = -0.87 compétitivité
        # v0.7.0 : effet ponctuel en INCRÉMENT (simulator._effet_ponctuel).
        params_niches_fisc = {'montant': montant}
        def _effet_niches_fiscales_tge(p):
            return -(montant_base - p['montant']) * COEFF_COMPETITIVITE_NICHES_FISCALES_TGE

        impact_competitivite = self._effet_ponctuel(
            'niches_fiscales_tge', params_niches_fisc, _effet_niches_fiscales_tge)

        impacts = {
            'recettes': delta_revenue,
            'menages': canaux_menages(),  # Neutre (TGE)
            'competitivite': impact_competitivite
        }

        _log_debug(self.debug_logs, f"Y{year}: Niches fiscales TGE - montant={montant:.0f}Md€, suppression={montant_base - montant:.1f}Md€, impact_compet={impact_competitivite:+.3f}")
        return 0, delta_revenue, impacts

    def _apply_niches_sociales_tge(self, measure: Dict, params: Dict, year: int,
                                    gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, ImpactsDict]:
        """Niches sociales TGE (exonérations cotisations patronales). Actuel 70 Md€.
        Sources: Commission Comptes 2024, OCDE 2025. Voir METHODOLOGIE.md."""
        montant = params.get('montant', 70)
        montant_base = 70
        delta_revenue_social = (montant_base - montant)  # Suppression = +recettes sociales

        # Impact compétitivité : ONE-TIME basé sur COÛT UNITAIRE TRAVAIL (OCDE)
        # Logique : Niches sociales = exonérations charges patronales pour TGE
        # Suppression = hausse du coût du travail pour ces entreprises
        # Coefficient : -0.020 par Md€ (symétrique inverse cotisations patronales, recalibré)
        # Référence : Même logique que CICE mais en sens inverse
        # Exemple : Suppression 70 Md€ → -70 × 0.020 = -1.40 compétitivité
        params_niches_soc = {'montant': montant}
        def _effet_niches_sociales_tge(p):
            return -(montant_base - p['montant']) * COEFF_COMPETITIVITE_NICHES_SOCIALES_TGE

        impact_competitivite = self._effet_ponctuel(
            'niches_sociales_tge', params_niches_soc, _effet_niches_sociales_tge)

        # Impact CHÔMAGE : coefficient à 0 (mai 2026, anti double-comptage).
        # Cible Bozio-Wasmer 2024 (~138k emplois pour suppression 60 Md€) déjà atteinte
        # par le multiplicateur fiscal du moteur (cascade recettes → croissance → Okun).
        # Test runtime : suppression 60 Md€ → -140 630 emplois Y10 sans signal direct.
        # Avec ancien coefficient 0.008/Md€, l'effet était amplifié ×9 à ×95.
        # Voir : constants.py L60-67, METHODOLOGIE.md L8, test_calibration_guard.py
        # test_niches_sociales_tge_suppression_60mds_destroys_jobs.
        # Code conservé (résultats = 0) pour réactivation rapide si moteur évolue.
        def _effet_niches_sociales_tge_emploi(p):
            return (montant_base - p['montant']) * COEFF_CHOMAGE_NICHES_SOCIALES_TGE

        impact_chomage = self._effet_ponctuel(
            'niches_sociales_tge_emploi', params_niches_soc, _effet_niches_sociales_tge_emploi)


        impacts = {
            'recettes': delta_revenue_social,
            'menages': canaux_menages(),
            'competitivite': impact_competitivite,
            'chomage': impact_chomage,
        }

        _log_debug(self.debug_logs, f"Y{year}: Niches sociales TGE - montant={montant:.0f}Md€, suppression={montant_base - montant:.1f}Md€, impact_compet={impact_competitivite:+.3f}, impact_chomage={impact_chomage:+.3f}")
        return 0, delta_revenue_social, impacts

    def _apply_subventions_tge(self, measure: Dict, params: Dict, year: int,
                               gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, ImpactsDict]:
        """Subventions TGE (soutien public innovation, export, R&D). Actuel 35 Md€.
        Sources: Cour Comptes 2023, Attac 2023. Voir METHODOLOGIE.md."""
        montant = params.get('montant', 35)
        montant_base = 35
        delta_spending = -(montant_base - montant)  # Suppression = -dépenses (amélioration)

        # Impact compétitivité : ONE-TIME basé sur SOUTIEN INNOVATION (France Stratégie)
        # Logique : Subventions = soutien innovation, export, R&D, transition pour TGE
        # Suppression = retrait aides stratégiques → perte compétitivité internationale
        # Coefficient : -0.008 par Md€ (impact indirect, capacité d'innovation)
        # Référence : Impact moindre que coût direct, mais affecte position concurrentielle LT
        # Exemple : Suppression 35 Md€ → -35 × 0.008 = -0.28 compétitivité
        params_subv = {'montant': montant}
        def _effet_subventions_tge(p):
            return -(montant_base - p['montant']) * COEFF_COMPETITIVITE_SUBVENTIONS_TGE

        impact_competitivite = self._effet_ponctuel(
            'subventions_tge', params_subv, _effet_subventions_tge)

        impacts = {
            'depenses': delta_spending,
            'gini': 0,  # Quasi neutre
            'menages': canaux_menages(),
            'competitivite': impact_competitivite
        }

        _log_debug(self.debug_logs, f"Y{year}: Subventions TGE - montant={montant:.0f}Md€, suppression={montant_base - montant:.1f}Md€, impact_compet={impact_competitivite:+.3f}")
        return delta_spending, 0, impacts

    def _apply_cotisations_patronales(self, measure: Dict, params: Dict, year: int,
                                       gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, ImpactsDict]:
        """Cotisations patronales (27% actuel, range 15-35%). Masse salariale 48% PIB. -1 pt = +0.08% emploi.
        Sources: OCDE 2025, France Stratégie 2024. Voir METHODOLOGIE.md § Competitivite des Entreprises."""
        taux = params.get('taux', 0.27)
        taux_actuel = 0.27
        delta_taux = taux - taux_actuel

        # Masse salariale privée (~48% PIB)
        masse_salariale = gdp * 0.48
        delta_revenue_social = delta_taux * masse_salariale

        # Impact emploi (exporté) : -1 point cotisations = +0.08% emploi
        # Source : Kramarz & Philippon 2001 (consensus français)
        # Sur 27M emplois privés en France
        impact_emploi_pct = -delta_taux * 0.08

        # Impact compétitivité : ONE-TIME (changement structure coût travail)
        # Règle : Impact basé sur MONTANT en Md€
        # Baisse cotisations = impact DIRECT sur coût travail de TOUTES les entreprises
        # Hausse cotisations = perte de compétitivité (coût travail augmente)
        # Coefficient : 0.020 par Md€ (DG Trésor 2019, transformation CICE, ajusté pour effets indirects)
        # Référence : -50 Md€ CICE → +0.7 compétitivité observée
        # Recalibré pour refléter l'impact réel incluant emploi/investissement
        # delta_revenue_social POSITIF si hausse cotisations (recettes ↑)
        # delta_revenue_social NÉGATIF si baisse cotisations (recettes ↓)
        # Impact: Baisse → +compétitivité, Hausse → -compétitivité
        # ONE-TIME (baisse 50 Md€ → +1.0), en INCRÉMENT à la masse salariale de
        # l'année (v0.7.0).
        params_cotis_pat = {'taux': taux}
        def _effet_cotisations_patronales(p):
            return -((p['taux'] - taux_actuel) * masse_salariale) * 0.020

        impact_competitivite = self._effet_ponctuel(
            'cotisations_patronales', params_cotis_pat, _effet_cotisations_patronales)

        # Gini : PAS D'IMPACT MICRO (cotisations PATRONALES, pas modification directe salaire net)
        # Effet passe par compétitivité → emploi → distribution revenus = MACRO
        # Impact Gini vient UNIQUEMENT de l'effet macro

        # Impact chômage via coût travail (ONE-TIME)
        # Élasticité emploi/coût travail = 0.4 (Kramarz & Philippon 2001)
        # Baisse 5 pts cotisations → Baisse coût → +emploi → -0.30 pt chômage
        # Hausse 5 pts cotisations → Hausse coût → -emploi → +0.30 pt chômage
        # Formule: +0.06 pt chômage par point de hausse cotisation
        # delta_taux POSITIF si hausse (29%-27% = +0.02)
        # delta_taux NÉGATIF si baisse (25%-27% = -0.02)
        # Impact: Hausse → +chômage, Baisse → -chômage
        # Hausse +5 pts → +0.30 pt, Baisse -5 pts → -0.30 pt
        def _effet_cotisations_patronales_emploi(p):
            return (p['taux'] - taux_actuel) * 0.06

        impact_chomage = self._effet_ponctuel(
            'cotisations_patronales_emploi', params_cotis_pat, _effet_cotisations_patronales_emploi)

        # impact_emploi_pct exporte ONE-TIME pour coherence avec pa/chomage/competitivite (sinon
        # double-comptage si frontend somme sur N annees). Effet de NIVEAU conserve via baseline.
        def _effet_cotisations_patronales_emploi_export(p):
            return -(p['taux'] - taux_actuel) * 0.08

        impact_emploi_export = self._effet_ponctuel(
            'cotisations_patronales_emploi_export', params_cotis_pat, _effet_cotisations_patronales_emploi_export)

        impacts = {
            'recettes': delta_revenue_social,
            'menages': canaux_menages(),
            'competitivite': impact_competitivite,
            'chomage': impact_chomage,
            'emploi': impact_emploi_export,  # ONE-TIME (Kramarz-Philippon 2001)
        }

        _log_debug(self.debug_logs, f"Y{year}: Cotisations patronales - taux={taux*100:.0f}%, delta_revenue={delta_revenue_social:+.1f}Md€, impact_emploi={impact_emploi_pct:+.2f}%")
        return 0, delta_revenue_social, impacts

    def _apply_impot_societes(self, measure: Dict, params: Dict, year: int, gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, ImpactsDict]:
        rate = params.get('taux', 0.25)
        loopholes = params.get('niches', 0)
        recession_factor = 0.8 if gdp < self.base_params['pib_base'] * 0.98 else 1.0

        # Niches IS (efficience)
        delta_niches = np.clip(loopholes * recession_factor, -10, 40)

        # Taux IS — assiette = benefice fiscal IMPOSABLE (apres amortissements,
        # charges fi, reports deficits, niches), pas l'EBE.
        # Sources : DGFiP 2024 (IS net 60 Md€/an), INSEE comptes SNF 2023
        # (benefice avant IS ~280 Md€), IPP TAXIPP (assiette imposable nette ~250 Md€).
        # Reverse-check : 0.091 × 2750 × 0.25 ≈ 62 Md€ ✓ DGFiP.
        # Bug historique corrige : 0.25 × gdp (688 Md€) representait l'EBE, pas l'assiette IS.
        # Elasticite long terme DG Tresor 2017 : passage 33→25% = -10 a -12 Md€/an stationnaire.
        # v0.6.7 (audit Codex, bloc B constat 4) : la variation de recette est
        # R(nouveau taux) − R(25 %), R(t) = t × assiette(t). L'ancienne écriture
        # (taux − 25 %) × assiette_nouvelle omettait la recette perdue à 25 % sur
        # l'assiette qui part, et exagérait l'effet dans les DEUX sens (35 % : 24,6
        # au lieu de 17,7 Md€ à PIB 3 000 ; 33→25 % au PIB 2017 : 15,4, hors de la
        # fourchette DG Trésor citée ci-dessus — la formule corrigée donne 11,2).
        def variation_recette_taux(taux_is):
            if taux_is == 0.25:
                return 0
            elasticity = -1.0 if taux_is > 0.25 else -0.6
            assiette_actuelle = 0.091 * gdp * recession_factor
            tax_base = assiette_actuelle * (1 + elasticity * (taux_is - 0.25))
            return taux_is * tax_base - 0.25 * assiette_actuelle

        delta_taux = variation_recette_taux(rate)

        delta_revenue = delta_niches + delta_taux

        # === IMPACTS MACROÉCONOMIQUES ===
        # Gini : PAS D'IMPACT MICRO (répercussion prix uniforme sur tous déciles)
        # Hausse IS → répercussion prix -0.01% pour TOUS → écart relatif inchangé
        # Impact Gini vient UNIQUEMENT de l'effet macro (recettes → multiplicateur)

        # Compétitivité : Impact ONE-TIME basé sur ATTRACTIVITÉ FISCALE (OCDE)
        # Logique : Taux IS affecte délocalisation/attractivité pour toutes entreprises
        # Hausse taux → délocalisation bénéfices (optimisation fiscale, siège social)
        # Baisse taux → attractivité accrue (investissements étrangers)
        # Coefficient : 0.015 par Md€ (OCDE 2024, effet modéré car assiette mobile, unifié avec autres mesures fiscales)
        # Référence : Moyenne UE 21%, France 25% → écart de compétitivité fiscale
        # Exemple : IS 25%→15% (coût 76 Md€) = +76 × 0.015 = +1.14 compétitivité
        # ONE-TIME basé sur montant (−variation de recette : une baisse de taux
        # est un montant positif), en INCRÉMENT à l'assiette de l'année (v0.7.0).
        params_is_taux = {'rate': rate}  # Seul le TAUX impacte la compétitivité
        def _effet_impot_societes_taux(p):
            return -variation_recette_taux(p['rate']) * IS_COMPET_PAR_MD

        competitivite = self._effet_ponctuel(
            'impot_societes_taux', params_is_taux, _effet_impot_societes_taux)
        _log_debug(self.debug_logs, f"Y{year}: IS taux={rate*100:.0f}%, competitivite (ponctuel)={competitivite:+.3f}")

        impacts = {
            'recettes': delta_revenue,
            'niches_reduction': delta_niches,
            'taux': delta_taux,
            'menages': canaux_menages(),
            'competitivite': competitivite,
            # Montant de chaque levier sur le solde (engine/par_levier.py) : les deux termes
            # ci-dessus, sous les noms des paramètres.
            'par_levier': {'taux': float(delta_taux) + 0.0, 'niches': float(delta_niches) + 0.0},
        }

        if recession_factor < 1.0:
            _log_debug(self.debug_logs, f"Y{year}: IS en récession, factor={recession_factor:.2f}")
        return 0, delta_revenue, impacts

    def _apply_impots_production(self, measure: Dict, params: Dict, year: int,
                                  gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, ImpactsDict]:
        """Impôts production. Actuel 97 Md€ (~3.5% PIB). -10 Md€ = +0.12% PIB. Effet emploi capté via impact_chomage.
        Sources: INSEE 2024, France Stratégie 2024, CAE 2025. Voir METHODOLOGIE.md § Competitivite des Entreprises."""
        montant = params.get('montant', 97)
        montant_base = 97
        delta_revenue = (montant_base - montant)  # Baisse = -recettes fiscales

        # Lue par le seul journal de débogage ci-dessous (relevé du 26/11/2026) : sans effet
        # sur le calcul ; la règle « −10 Md€ = +0,12 % de PIB » n'est pas appliquée.
        impact_pib_pct = delta_revenue * 0.012

        # Impact emploi capté via impact_chomage (canal unique pour éviter double comptabilisation)

        # Impact compétitivité : ONE-TIME (changement structure fiscale)
        # Règle : Impact basé sur MONTANT en Md€
        # Impôts production = handicap compétitif France (97 Md€ vs 40 Md€ Allemagne)
        # Coefficient : 0.020 par Md€ (DG Trésor 2021-2023, ajusté pour effets indirects)
        # Référence empirique : -20 Md€ (2021-2023) → +0.3 compétitivité observée
        # Recalibré pour refléter l'impact réel incluant délocalisation/investissement
        params_impots_prod = {'montant': montant}
        def _effet_impots_production(p):
            return (montant_base - p['montant']) * IMPOTS_PRODUCTION_COMPET_PAR_MD

        impact_competitivite = self._effet_ponctuel(  # ONE-TIME, en INCRÉMENT (v0.7.0)
            'impots_production', params_impots_prod, _effet_impots_production)

        # Gini : PAS D'IMPACT MICRO (impôts entreprises, pas modification directe revenus ménages)
        # Répercussion prix uniforme sur tous déciles → pas redistributif
        # Impact Gini vient UNIQUEMENT de l'effet macro

        # Chômage : Impôts production → Compétitivité → Emploi (ONE-TIME)
        # IMPORTANT : Hausse impôts production AUGMENTE chômage (impact négatif sur emploi)
        # Sources: CAE 2015, France Stratégie 2019
        # Mécanisme: Impôts production ↑ → Compétitivité ↓ → Délocalisation/investissement ↓ → Emploi ↓
        # Magnitude: +10 Md€ impôts → +0.05 à +0.10 pt chômage
        # Ce que fait le code (ligne ci-dessous) : 0,00007 par Md€ en fraction de taux, soit
        # 0,007 point de chômage par Md€ : hausse de 15 Md€ (97 → 112, delta_revenue = −15) →
        # +0,105 point ; baisse de 10 Md€ (97 → 87, delta_revenue = +10) → −0,07 point. Les
        # exemples à 0,0001 et le « 0,0007 pt par Md€ » qu'écrivait ce commentaire ne sont
        # pas ceux du code (relevé du 26/11/2026).
        def _effet_impots_production_emploi(p):
            return -(montant_base - p['montant']) * 0.00007

        impact_chomage = self._effet_ponctuel(
            'impots_production_emploi', params_impots_prod, _effet_impots_production_emploi)

        impacts = {
            'recettes': -delta_revenue,  # Négatif car baisse = perte recettes

            'menages': canaux_menages(),
            'competitivite': impact_competitivite,
            'chomage': impact_chomage
        }

        _log_debug(self.debug_logs, f"Y{year}: Impôts production - montant={montant:.0f}Md€, delta_revenue={-delta_revenue:+.1f}Md€, impact_PIB={impact_pib_pct:+.2f}%")
        return 0, -delta_revenue, impacts

    def _apply_is_exceptionnel_tge(self, measure: Dict, params: Dict, year: int,
                                    gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, ImpactsDict]:
        """IS exceptionnel TGE (taxe exceptionnelle bénéfices). Actuel 8 Md€, max 15 Md€.
        Sources: FMI 2023, Fipeco. Voir METHODOLOGIE.md."""
        montant = params.get('montant', 8)
        montant_base = 8
        delta_revenue = (montant - montant_base)  # Hausse = +recettes

        # Impact compétitivité : ONE-TIME basé sur ATTRACTIVITÉ FISCALE
        # Logique : IS exceptionnel = taxe sur bénéfices exceptionnels TGE
        # Suppression = gain compétitivité fiscale pour TGE
        # Hausse = perte attractivité (signal fiscal négatif)
        # Coefficient : -0.003 par Md€ (impact modéré, taxe ponctuelle)
        # Exemple : Suppression 8 Md€ → +8 × 0.003 = +0.024 compétitivité
        # Hausse positive, baisse négative ; ONE-TIME (hausse = négatif), en
        # INCRÉMENT (v0.7.0).
        params_is_excep = {'montant': montant}
        def _effet_is_exceptionnel_tge(p):
            return -(p['montant'] - montant_base) * IS_EXCEPTIONNEL_COMPET_PAR_MD

        impact_competitivite = self._effet_ponctuel(
            'is_exceptionnel_tge', params_is_excep, _effet_is_exceptionnel_tge)
        _log_debug(self.debug_logs, f"Y{year}: IS excep TGE montant={montant:.0f}Md€, competitivite (ponctuel)={impact_competitivite:+.3f}")

        impacts = {
            'recettes': delta_revenue,
            'menages': canaux_menages(),
            'competitivite': impact_competitivite
        }

        _log_debug(self.debug_logs, f"Y{year}: IS exceptionnel TGE - montant={montant:.0f}Md€, delta={delta_revenue:+.1f}Md€, impact_compet={impact_competitivite:+.3f}")
        return 0, delta_revenue, impacts

