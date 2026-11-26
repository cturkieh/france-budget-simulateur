"""Bloc moteur — Orchestrateur (boucle de simulation + dispatch des mesures).

Méthodes couvertes :
- ``simulate`` : boucle de simulation principale (année par année).
  Réinitialise l'état, amorce 2025, puis pour chaque année : démographie,
  recettes/dépenses de base, application des mesures, croissance,
  inflation, dette, chômage, Gini, pouvoir d'achat, compétitivité,
  validation, agrégation des résultats. Orchestre les 11 méthodes macro
  des autres mixins (10 ``calculate_*`` + ``update_potential_growth`` ;
  ``update_demography`` est propre à l'orchestrateur).
- ``apply_measures`` : dispatch central des mesures (handler Python
  prioritaire, sinon formule ASTEVAL), plafonds 5 % PIB / mesure et
  10 % PIB total (FMI 2010), flag ``HANDLER_FAILED_KEY`` + mode
  ``BUDGETLAB_STRICT``.
- ``detect_active_measures`` : liste les mesures écartées de leur valeur
  par défaut (log de débogage en 2026).
- ``update_demography`` : met à jour la population (taux net +
  vieillissement post-2030).

Ce mixin est l'ASSEMBLEUR : il ne porte presque aucune logique
économique propre (déléguée aux mixins ``handlers/`` et ``engine/`` via
``self``), mais lit/écrit massivement l'état d'instance de
``BudgetSimulatorV45``. Le contrat producteur/consommateur DÉTAILLÉ de
chaque état partagé (``recettes_precedentes``, ``inflation_precedente``,
``_potential_growth_bonus``, ``_fiscal_impulses``, ``debt_structure``,
``_spending_factors``, ...) est documenté côté mixin PRODUCTEUR
(``engine/revenues.py``, ``engine/inflation.py``, ``engine/growth.py``,
``engine/debt.py``, ``engine/expenditures.py``) — non redupliqué ici
pour éviter la dérive documentaire.

Le SEUL invariant que ce mixin porte en propre (non documentable côté
producteur, car imposé par ``simulate`` seul) est le CONTRAT D'ORDRE
des appels dans la boucle annuelle (refonte « assemblage temporel »
2026-06) :
``_niveaux_hors_effet_propre`` (lot 6 : le bloc « demande » ci-après tourne
une première fois sans l'impulsion du budget de l'année, sur une copie de
l'état, et rend les efforts de ce budget) → ``_demande_de_l_annee`` :
``calculate_growth`` (impulsion du budget de l'année, âge 0 ; + choc de
demande OBSERVÉ de l'année, v0.6.9, ajouté avant tout lecteur de la
croissance) / ``calculate_inflation`` (écart de production et TVA de t−1)
→ mise à jour PIB (déflateur contemporain) → ``calculate_unemployment``
(Okun sur la croissance de l'année) → ``calculate_revenues`` /
``calculate_expenditures`` (flux organiques AUX PRIX DE L'ANNÉE) →
``apply_measures`` (deltas mesures ; ``budget_effort`` de l'année pour la
prime de taux) →
``potentiel_de_l_annee`` (photographie du potentiel CONSOMMÉ, lue par
la récurrence de l'output gap et les colonnes publiées — v0.6.10, V2-02)
→ ``update_potential_growth`` (clôt l'année). Réordonner ces appels casse
les contrats producteur/consommateur même si chaque méthode reste
byte-identique — l'enforcement observable est porté par
``tests/test_baseline_properties.py`` (l'élasticité 1,00 ± 0,02 et le
déflatage contemporain dévient immédiatement si les flux repassent sur
la macro de t−1).

Note historique (Phase 2, 2026-05-16) : un ajustement d'élasticité
recettes post-``calculate_inflation`` a été supprimé — voir le
tombstone inline (boucle annuelle) et ``docs/REFACTOR_SPLIT_PLAN.md``.

Helpers / état hôte via MRO (NON migrés, restent sur
``BudgetSimulatorV45``) : ``_reset_state``, ``_get_default_values``,
``_apply_complex_measure`` (Section 7 legacy : dispatch handler Python,
sous garde `measure_id in measure_handlers` côté ``apply_measures``),
``validator`` (``EconomicValidator``), ``aeval``
(``asteval.Interpreter``), ``measure_registry`` / ``measure_handlers``,
constantes de classe (``INVESTMENT_FLOW_MEASURES`` ...), et tout l'état
d'instance initialisé dans ``__init__`` / ``_reset_state``.

``_BUDGET_KEYS`` (détail interne, aucun consommateur externe) est
local à ce module. (``INDEXATION_BASELINE_RATIO``, « protection
d'indexation » du pouvoir d'achat, a été SUPPRIMÉE en v0.6.7 : elle ne
compensait qu'une double soustraction de l'inflation, cf. bloc PA de
``simulate``.)

Catch large pré-existant : ``apply_measures`` enveloppe chaque mesure
d'un ``except Exception`` qui logge ``logger.error(exc_info=True)`` +
pose ``HANDLER_FAILED_KEY`` dans ``impacts`` + escalade si
``BUDGETLAB_STRICT`` (fail-fast CI). Ce catch-ci n'est PAS silencieux
(``logger.error`` + flag d'état observable + golden master Phase 0.7) —
à distinguer du catch silencieux supply-side de ``update_potential_growth``
(``engine/growth.py``, tracé Phase 2). Préservé byte-for-byte.

Sink de logs : ``self.debug_logs`` via ``_log_debug``.
Tous attributs d'instance de ``BudgetSimulatorV45``.
"""
import copy
import functools
import logging
import os
from contextlib import contextmanager
from typing import Dict, List, NamedTuple, Optional, Tuple

import numpy as np
import pandas as pd

from .._logging import _log_debug
from ..constants import (
    CHARGES_INTERET_MD_EUR,
    CROISSANCE_FILET_MAX,
    CROISSANCE_FILET_MIN,
    GINI_HARD_CEILING,
    GINI_IMPACT_SCALE,
    GINI_SOFT_FLOOR,
    COMPETITIVITE_VARIATION_ANNUELLE_MAX,
    FP_TAUX_NON_REMPLACEMENT_MAX,
    HANDLER_FAILED_KEY,
    PA_VARIATION_ANNUELLE_MAX,
    PLAFOND_IMPACT_TOTAL_PIB,
    PLAFOND_TOTAL_MODE,
    PLAFOND_TOTAL_MODES,
    conjoncture_observee,
)
from .cadre import (
    ECART_ATTERRISSAGE_MAX,
    CadreTemporel,
    combiner,
    creer_mondes,
    verifier_grandeur,
)
from .growth import niveaux_du_budget
from .inflation import BORNE_INFLATION
from .growth import au_pib_publie
from . import paie_publique
from . import par_levier
from . import prelevements_prestations
from .rdb import borner_canaux, rdb_annee
from ._param_domain import (
    EntreeInvalide,
    assainir_mesures,
    entree_levier_ecrete,
    leviers_presents,
    tracer_si_levier_null,
    validate_intensite_domain,
    validate_param_domains,
    valider_modes_exclusifs,
    valider_noms_parametres,
    valider_rythme_de_l_age,
)

logger = logging.getLogger(__name__)


def _mode_strict() -> bool:
    """BUDGETLAB_STRICT (CI/calibration) : escalade au lieu d'absorber."""
    return os.environ.get('BUDGETLAB_STRICT', '').strip().lower() in ('1', 'true', 'yes')


def _entree_retablie(simulate):
    """Porte d'ENTRÉE (v0.6.7) : le temps de la simulation, ``self.mesures``
    est la version corrigée de l'entrée (``assainir_mesures``), pour que les
    lecteurs latéraux lisent les valeurs corrigées et non les brutes. L'entrée
    de l'appelant est rétablie ensuite (y compris sur exception), pour qu'un
    second ``simulate()`` re-signale les mêmes corrections."""
    @functools.wraps(simulate)
    def enveloppe(self):
        brutes = self.mesures
        try:
            return simulate(self)
        finally:
            self.mesures = brutes
    return enveloppe


class DemandeAnnee(NamedTuple):
    """Sorties du bloc « demande » d'une année (``_demande_de_l_annee``)."""
    growth: float
    inflation: float
    gdp_real: float
    gdp_nominal: float
    unemployment: float
    revenues_base: float
    spending_base: float
    spending_after: float
    revenues_after: float
    impacts: Dict


# Attributs d'instance que l'évaluation du budget hors de son effet propre
# (``_niveaux_hors_effet_propre``) partage avec la simulation au lieu de les
# copier. Les six premiers ne sont jamais modifiés par le bloc « demande »
# (deux ne se copient pas : handlers liés à l'instance, interpréteur ASTEVAL) ;
# ``_fiscal_impulses`` ne l'est pas quand l'impulsion propre est nulle, ce qui
# est le cas de cette évaluation. ``_domain_clamp_warned`` est partagé à dessein :
# il ne sert qu'à ne journaliser qu'une fois un avertissement (aucune
# correction ni aucun avis n'en dépend), et une évaluation suivie de la
# définitive ne doit pas le journaliser deux fois. Vérifié, attribut par
# attribut, par tests/test_calendrier_impulsion.py.
_ETAT_PARTAGE_HORS_EFFET_PROPRE = frozenset({
    'measure_handlers', 'aeval', 'measure_registry', 'policy_config', 'multipliers',
    'validator', '_cadre', '_fiscal_impulses', '_domain_clamp_warned',
})


def _borner_variation(valeur: float, borne: float) -> tuple[float, bool]:
    """Variation annuelle bornée à ±``borne`` — rend aussi si la borne a mordu."""
    if -borne <= valeur <= borne:
        return valeur, False
    return float(np.clip(valeur, -borne, borne)), True

# 'recettes_tva' : part TVA de la recette de ``fiscalite_indirecte`` (lue par le
# passage dans les prix), réduite avec la recette dont elle fait partie.
# 'depenses_investissement' : part d'investissement productif de la dépense d'un
# levier à formule (INVESTISSEMENT_PRODUCTIF_PARTIEL, contre-vérification I2),
# réduite avec la dépense par les plafonds.
# 'emplois_publics' : coût des postes en volume d'un levier (règle unique de la
# paie publique, engine/paie_publique.py), réduit avec la dépense dont il fait partie.
# CLE_MONTANT (prélèvements sociaux sur les prestations d'un levier à composition,
# engine/prelevements_prestations.py) : un montant, réduit avec la dépense qui porte
# la prestation.
_BUDGET_KEYS = frozenset({'depenses', 'recettes', 'recettes_tva', 'depenses_investissement',
                          'emplois_publics', prelevements_prestations.CLE_MONTANT})
_ABSENT = object()

# Clé publiée dans chaque groupe de ``measure_impacts`` (contre-vérification D du
# 26/11/2026, constat M1) : le retour direct de l'année aux recettes, en Md€
# signés. La trajectoire l'ajoute aux recettes HORS des groupes (``simulate``,
# après la demande de l'année) : ``recettes``, ``depenses`` et ``par_levier`` d'un
# groupe sont les montants avant ce retour, et l'effet du groupe sur le solde,
# avant toute réaction de l'économie, vaut recettes − depenses + retour_direct.
# Rapport seulement : le calcul ne lit pas cette clé.
CLE_RETOUR_DIRECT = 'retour_direct'


def retour_direct_du_levier(levier: str, impact) -> float:
    """Retour direct de l'année d'un levier (Md€, signé) : prélèvements sociaux sur
    ses prestations en espèces, plus le retour de sa paie publique. Mêmes fonctions
    que la trajectoire (``prelevements_prestations.retour_direct`` et
    ``paie_publique.retour_direct`` sommés sur les leviers) ; 0,0 pour un levier
    sans l'un ni l'autre."""
    return (prelevements_prestations.retour_du_levier(levier, impact)
            + paie_publique.retour_direct({levier: impact})[0])


def _avis_plafond_total(annees) -> str:
    """Avis du plafond de l'impact total en mode 'avertissement' (release E,
    W1, contrat § 5.4) : une ligne, les années au-delà du seuil."""
    return (f"mesures au-delà de {PLAFOND_IMPACT_TOTAL_PIB * 100:g} % du PIB en "
            f"{', '.join(str(a) for a in annees)} : hors du domaine de validité du modèle "
            f"(effets supposés proportionnels à la taille des mesures), résultats à lire "
            f"avec prudence")

def _avis_filet_croissance(ecretages) -> str:
    """Avis du filet de croissance (contre-vérification m6) : une ligne, chaque
    année hors du domaine de validité, avec la croissance calculée et la
    croissance retenue — égales depuis le retrait de l'écrêtage (arbitrage du
    mainteneur du 16/11/2026). Préfixe et format par année inchangés : le site
    les lit."""
    def pct(x):
        return f"{x * 100:.2f}".replace('.', ',').replace('-', '−')
    annees = ' ; '.join(f"{annee} ({pct(brute)} % calculés, {pct(retenue)} % retenus)"
                        for annee, brute, retenue in ecretages)
    return (f"filet de croissance [{pct(CROISSANCE_FILET_MIN)} % ; {pct(CROISSANCE_FILET_MAX)} %] "
            f"atteint : {annees} — hors du domaine de validité des multiplicateurs linéaires, "
            f"croissance non écrêtée ; résultats à lire avec prudence")


def _avis_borne_inflation(ecretages) -> str:
    """Avis de la borne d'inflation (lot de corrections sourcées du 26/11/2026, constat M3 de la contre-vérification
    B) : une ligne, chaque année où la borne ``BORNE_INFLATION`` mord, avec l'inflation calculée et l'inflation
    retenue ; même forme que l'avis du filet de croissance. ``ecretages`` : {année: (calculée, retenue)}, fractions."""
    def pct(x):
        return f"{x * 100:.2f}".replace('.', ',').replace('-', '−')
    annees = ' ; '.join(f"{annee} ({pct(calculee)} % calculés, {pct(retenue)} % retenus)"
                        for annee, (calculee, retenue) in sorted(ecretages.items()))
    return (f"borne d'inflation [{pct(BORNE_INFLATION[0])} % ; {pct(BORNE_INFLATION[1])} %] atteinte : {annees} — "
            f"réglage technique du moteur, sans source ; inflation écrêtée, résultats à lire avec prudence")


# Ordre d'évaluation des trois mondes de la composition (lot C, v0.7.0) :
# part héritée d'abord (état du moteur), puis le programme et le droit sur
# l'horloge du début.
_MONDES_ORDRE = ('droit_2026', 'programme', 'droit_debut')


class OrchestratorMixin:
    """Bloc moteur — Orchestrateur (boucle de simulation + dispatch des mesures)."""

    @staticmethod
    def prochain_output_gap(gap: float, croissance: float, croissance_potentielle: float) -> float:
        """Output gap en NIVEAU (v0.6.7, audit Codex 10/2026, bloc A constat 3).

        Définition BCE / OCDE / FMI / Commission européenne : écart du PIB réel
        à son potentiel, rapporté au potentiel. Les deux niveaux croissant à g
        et g*, (1 + gap_t) = (1 + gap_{t−1}) × (1 + g_t) / (1 + g*_t) — une
        identité, sans paramètre.

        Jusqu'en v0.6.6 : ``0,8·gap + 0,2·(g − g*)``, moyenne mobile de l'écart
        de CROISSANCE qui effaçait chaque année 20 % d'un écart de niveau réel
        (statu quo 2034 : −0,40 % servi contre −2,68 % mesuré en niveau). Le
        gap ne se referme plus par décret : seulement si la croissance dépasse
        le potentiel. Aucun terme de fermeture n'est ajouté ici — une fermeture
        dans la seule statistique de gap la rendrait différente de l'écart de
        niveau effectivement simulé (le PIB, lui, ne revient pas au potentiel) ;
        un retour au potentiel est une propriété de l'équation de CROISSANCE.
        """
        return (1 + gap) * (1 + croissance) / (1 + croissance_potentielle) - 1

    def detect_active_measures(self) -> List[str]:
        """Détecte les mesures activement modifiées"""
        defaults = self._get_default_values()
        active_measures = []

        # Levier à `null` = absent (même règle qu'apply_measures).
        for measure_id, params in leviers_presents(self.mesures).items():
            if measure_id not in defaults:
                continue
            # Auxiliaire de JOURNALISATION uniquement (appelé une fois, en
            # 2026, pour lister les leviers déviés). Un payload illisible ne
            # doit donc jamais y décider du sort de la simulation : sans cette
            # garde, un `mesures['x']` non-dict levait ici une AttributeError
            # AVANT `apply_measures`, c'est-à-dire hors du `try` per-mesure qui
            # trace (logger.error + HANDLER_FAILED_KEY). On l'ignore ici pour
            # que l'anomalie ressorte par la porte unique, qui la qualifie.
            if not isinstance(params, dict):
                continue
            for param_name, value in params.items():
                if param_name not in defaults[measure_id]:
                    continue
                default_val = defaults[measure_id][param_name]

                if isinstance(value, bool):
                    if value != default_val:
                        active_measures.append(f"{measure_id}.{param_name}={value}")
                elif isinstance(value, (int, float)):
                    threshold = 0.5 if isinstance(default_val, int) else 0.01
                    # Même règle que pour un bloc illisible ci-dessus : un entier
                    # hors de la plage des flottants (JSON de 400 chiffres) levait
                    # OverflowError au formatage, hors du `try` per-mesure → 500
                    # en tolérant (v0.6.7). La valeur est ignorée par ce journal ;
                    # la porte d'apply_measures la qualifie (échec tracé).
                    try:
                        if abs(value - default_val) > threshold:
                            active_measures.append(f"{measure_id}.{param_name}={value:.2f}")
                    except (OverflowError, TypeError, ValueError):
                        continue

        return active_measures

    @contextmanager
    def _dans_le_monde(self, monde):
        """Évalue un handler dans un monde de la composition (engine/cadre.py,
        lot C) : ``self.mesures`` (lectures croisées), origines d'horloge et,
        hors monde principal, état PROPRE des déclencheurs ponctuels (traqueur,
        assurance chômage). Tout est rétabli en sortie, exception comprise."""
        sauve = (self.mesures, self._origines_courantes, self._monde_actif)
        self.mesures, self._origines_courantes, self._monde_actif = (
            monde.mesures, monde.origines, monde.nom)
        if not monde.principal:
            traqueur = self._measure_params_tracker
            chomage = getattr(self, '_chomage_params_prev', _ABSENT)
            self._measure_params_tracker = monde.traqueur
            if monde.chomage_prev is None:
                if chomage is not _ABSENT:
                    del self._chomage_params_prev
            else:
                self._chomage_params_prev = monde.chomage_prev
        try:
            yield
        finally:
            if not monde.principal:
                monde.chomage_prev = getattr(self, '_chomage_params_prev', None)
                self._measure_params_tracker = traqueur
                if chomage is _ABSENT:
                    if hasattr(self, '_chomage_params_prev'):
                        del self._chomage_params_prev
                else:
                    self._chomage_params_prev = chomage
            self.mesures, self._origines_courantes, self._monde_actif = sauve

    def _evaluer_formule(self, measure, parameters, year, gdp, inflation, unemployment):
        """(Δdép, Δrec, impacts) d'un levier à formule ASTEVAL
        (``policy_measures.json``). Extraite d'``apply_measures`` en v0.7.0 pour
        servir aussi l'évaluation isolée des réajustements de l'atterrissage ;
        calcul inchangé."""
        context = {
            'p': parameters,
            'annee': year,
            'pib': gdp,
            'consommation': 0.53 * gdp,
            'masse_salariale': 0.52 * gdp,
            'profits': 0.25 * gdp,
            'inflation': inflation,
            'chomage': unemployment
        }
        self.aeval.symtable = context
        result = self.aeval(measure['formule'])
        if self.aeval.error:
            # v0.6.7 : l'échec d'une formule suit le chemin d'un
            # handler qui lève (except d'apply_measures : ERROR,
            # HANDLER_FAILED_KEY, escalade stricte). Avant : ERROR
            # puis `result = 0`, levier compté nul SANS drapeau
            # dans la réponse et sans escalade même en strict.
            error_msgs = [str(e.get_error()) for e in self.aeval.error]
            self.aeval.error = []
            raise RuntimeError(
                f"formule ASTEVAL en échec : {'; '.join(error_msgs)}")
        elif result is None:
            result = 0
        delta_spending, delta_revenue = 0, 0
        # Post-traitement pour ajustements spécifiques (ex. effet Laffer CSG)
        if measure.get('cible') == 'depenses':
            delta_spending = result
            measure_impacts = {'depenses': delta_spending}
        elif measure.get('cible') == 'recettes':
            delta_revenue = result
            measure_impacts = {'recettes': delta_revenue}
        elif measure.get('cible') == 'mixte':
            delta_spending = result * 0.6
            delta_revenue = result * 0.4
            measure_impacts = {'depenses': delta_spending, 'recettes': delta_revenue}
        else:
            raise RuntimeError(f"formule {measure.get('id')} : cible {measure.get('cible')!r} inconnue")
        detail = self._par_levier_formule(measure, parameters, context, delta_revenue - delta_spending)
        if detail is not None:
            measure_impacts[par_levier.CLE] = detail
        return delta_spending, delta_revenue, measure_impacts

    def _par_levier_formule(self, measure, parameters, context, net):
        """Montant de chaque paramètre d'une formule du registre à plusieurs paramètres (engine/par_levier.py) :
        la formule évaluée avec ce seul paramètre, moins la formule sans paramètre, signé sur le solde selon la
        cible. Les formules concernées (collectivités, immigration, dépenses publiques en montant) sont des sommes
        d'un terme par paramètre : les montants somment au total. Sinon (formule non additive, évaluation en échec),
        aucun détail, journalisé une fois : jamais un partage inventé. Rapport seulement, aucun calcul changé."""
        noms = list(measure.get('parametres') or {})
        if len(noms) < 2 or not isinstance(parameters, dict):
            return None

        def evaluer(p):
            self.aeval.symtable = {**context, 'p': p}
            valeur = self.aeval(measure['formule'])
            if self.aeval.error:
                self.aeval.error = []
                raise RuntimeError('évaluation en échec')
            return 0 if valeur is None else valeur

        signe = {'depenses': -1.0, 'recettes': 1.0, 'mixte': 0.4 - 0.6}[measure.get('cible')]
        try:
            sans = evaluer({})
            detail = {nom: float(signe * (evaluer({nom: parameters[nom]} if nom in parameters else {}) - sans)) + 0.0
                      for nom in noms}
        except Exception as e:  # noqa: BLE001 — rapport seulement : le calcul du levier a déjà réussi
            detail, motif = None, str(e)
        else:
            motif = f"somme {sum(detail.values())!r} contre {net!r}"
            if abs(sum(detail.values()) - net) > par_levier.TOLERANCE_MD:
                detail = None
        averti = self.__dict__.setdefault('_domain_clamp_warned', set())
        if detail is None and (measure['id'], 'PAR_LEVIER_FORMULE') not in averti:
            averti.add((measure['id'], 'PAR_LEVIER_FORMULE'))
            logger.error("Formule %s : montant par levier non publié (%s)", measure['id'], motif)
        return detail

    def _solde_isole(self, measure_id, params, year, gdp, inflation, unemployment, mesures):
        """Effet d'UN levier sur le solde (Δrec − Δdép, Md€), évalué hors de la
        simulation : monde jetable (traqueurs vierges, horloge 2026, lectures
        croisées sur ``mesures``), sans plafonds. Sert la décomposition des
        réajustements de l'atterrissage (lot E). Les retours directs que la
        trajectoire ajoute aux recettes y sont comptés aussi (correctif du
        23/11/2026) : prélèvements sociaux sur les prestations et retour de la paie
        publique. La correction des recettes organiques des postes en volume (ρ ×
        coût, état de l'année), elle, n'y est pas : elle n'est pas un retour du levier."""
        measure = self.measure_registry[measure_id]
        if measure_id in self.measure_handlers:
            from .cadre import Monde
            monde = Monde('isole', mesures, {}, traqueur={})
            with self._dans_le_monde(monde):
                dep, rec, impact = self._apply_complex_measure(measure, params, year, gdp,
                                                               inflation, unemployment)
        else:
            dep, rec, impact = self._evaluer_formule(measure, params, year, gdp, inflation, unemployment)
        return rec - dep + retour_direct_du_levier(measure_id, impact)

    def _effet_reajustements(self, year, gdp, inflation, unemployment):
        """Effet des réajustements du droit en vigueur sur le solde de ``year``
        (Md€) : Σ levier réajusté [solde(réajusté) − solde(voté)], à l'état macro
        de l'année. 0,0 sans réajustement.

        Échec d'un handler : MÊME POLITIQUE que le chemin principal
        (``apply_measures``) — strict, l'exception remonte (annotée) ; tolérant,
        ERROR une fois, correction tracée (``report.valid = false``) et effet
        inconnu (``None``, publié tel quel). La trajectoire n'en dépend pas :
        seule la répartition de l'écart de solde est inconnue."""
        etat = self._cadre.etat
        droit = etat.droit_par_annee.get(year, etat.mesures_droit)
        # Budget voté DE L'ANNÉE (release E, W1) : valeurs datées comprises.
        vote = etat.vote_de_l_annee(year)
        total = 0.0
        for levier in sorted(l for l in droit if droit[l] != vote.get(l)):
            try:
                total += (self._solde_isole(levier, droit[levier], year, gdp, inflation, unemployment, droit)
                          - self._solde_isole(levier, vote[levier], year, gdp, inflation, unemployment, droit))
            except Exception as e:
                if _mode_strict():
                    e.add_note(f"réajustement {levier} de l'atterrissage {year} (évaluation isolée)")
                    raise
                if (levier, 'ECHEC_REAJUSTEMENT') not in self._domain_clamp_warned:
                    self._domain_clamp_warned.add((levier, 'ECHEC_REAJUSTEMENT'))
                    logger.error("Atterrissage %d : effet du réajustement %s non mesuré : %s",
                                 year, levier, e, exc_info=True)
                self._corrections.setdefault(
                    (levier, 'ECHEC_REAJUSTEMENT'),
                    f"atterrissage {year} : effet du réajustement {levier} non mesuré (erreur "
                    f"interne du moteur), répartition de l'écart de solde inconnue")
                return None
        return total

    def _atterrir(self, annee, grandeur, modele):
        """Atterrissage (lot E) : valeur injectée de ``grandeur`` pour l'année, ou
        ``modele``. Journalise les deux. Un écart au-delà du domaine du mécanisme
        (``cadre.ECART_ATTERRISSAGE_MAX``) est un défaut des données serveur :
        RuntimeError, jamais un écrêtage."""
        verifier_grandeur(grandeur)
        if annee not in self._journal_atterrissage:
            return modele
        cible = self._cadre.cible(annee, grandeur)
        self._journal_atterrissage[annee][grandeur] = {'modele': float(modele), 'observe': cible}
        if cible is None:
            return modele
        if abs(cible - modele) > ECART_ATTERRISSAGE_MAX:
            raise RuntimeError(
                f"Atterrissage {annee} : {grandeur} observé {cible!r} contre {float(modele)!r} "
                f"dans le modèle, écart hors du domaine du mécanisme "
                f"(±{ECART_ATTERRISSAGE_MAX}) — données serveur à instruire")
        return cible

    def _atterrir_niveau(self, annee, grandeur, niveau, pib, cle_ajustement, libelle):
        """Atterrissage (lot E) d'un NIVEAU en Md€ (solde, dette) sur sa cible
        en part du PIB : journalise le modèle, la cible et l'ajustement
        (``cle_ajustement``, ``None`` sans cible : sans objet, jamais 0,0) et
        rend l'ajustement ``cible × PIB − niveau``, ou ``None`` sans cible. Un
        ajustement au-delà du domaine du mécanisme est un défaut des données
        serveur : RuntimeError. L'appelant pose le niveau à ``cible × PIB``."""
        cible = self._cadre.cible(annee, grandeur)
        entree = {'modele': niveau / pib, 'observe': cible, cle_ajustement: None}
        self._journal_atterrissage[annee][grandeur] = entree
        if cible is None:
            return None
        ajustement = cible * pib - niveau
        if abs(ajustement) > ECART_ATTERRISSAGE_MAX * pib:
            raise RuntimeError(
                f"Atterrissage {annee} : {libelle} {ajustement:+.1f} Md€ hors du "
                f"domaine du mécanisme (±{ECART_ATTERRISSAGE_MAX:.0%} du PIB)")
        entree[cle_ajustement] = ajustement
        return ajustement

    def _evaluer_handler(self, measure, parameters, year, gdp, inflation, unemployment):
        """Handler d'un levier pour l'année (v0.7.0, lot C).

        Hors composition (mode historique, avant le début, programme égal au
        droit) : un appel, comme avant. Sinon, la règle des horloges du dossier
        (``docs/plans/passe-cadre-2027-2032.md`` § 2.2 du dépôt parent) :

            H = H(droit, horloge 2026) + [H(programme, horloge début) − H(droit, horloge début)]

        évaluée dans trois mondes et combinée clé par clé (``cadre.combiner``).
        Un levier absent du droit en vigueur y vaut zéro. Appliquée à TOUS les
        leviers à handler, modifiés ou non : un levier non modifié qui lit un
        levier modifié (fraude sociale → ASU) reçoit ainsi l'incrément de sa
        lecture croisée ; sans lecture croisée, les deux derniers termes sont
        identiques au bit et son impact EST celui du droit en vigueur."""
        cadre_temporel = getattr(self, '_cadre', None)
        if self._mondes is None or cadre_temporel is None or not cadre_temporel.compose(year):
            return self._apply_complex_measure(measure, parameters, year, gdp, inflation, unemployment)
        sorties = []
        for nom in _MONDES_ORDRE:
            monde = self._mondes[nom]
            params = parameters if nom == 'programme' else monde.mesures.get(measure['id'])
            if params is None:
                sorties.append((0, 0, {}))
                continue
            with self._dans_le_monde(monde):
                sorties.append(self._apply_complex_measure(
                    measure, params, year, gdp, inflation, unemployment))
        return combiner(*sorties)

    def update_demography(self, annee: int):
        """Met à jour la démographie"""
        taux_net = (
            self.demography['taux_natalite'] -
            self.demography['taux_mortalite'] +
            self.demography['solde_migratoire']
        )

        if annee >= 2030:
            taux_net -= self.demography['taux_vieillissement'] * 0.5

        self.demography['population'] *= (1 + taux_net)
        _log_debug(self.debug_logs, f"Y{annee-2025}: Population {self.demography['population']:.1f}M")

    def apply_measures(self, year: int, spending: float, revenues: float,
                       gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, Dict]:
        """
        Applique les mesures budgétaires pour ajuster dépenses et recettes.
        - Type "formule" : utilise ASTEVAL avec post-traitement (ex. CSG avec effet Laffer).
        - Type "fonction" : traitement spécifique via _apply_complex_measure.
        - Plafonne les impacts à 5% PIB par mesure, 10% PIB total (FMI, 2010).
        Returns: (dépenses ajustées, recettes ajustées, dictionnaire des impacts).
        """
        # Release E (socle) : PIB nominal de l'année, lu par l'indice d'assiette
        # des impôts à taux (simulator._indice_pib_source).
        self._pib_nominal_par_annee[year] = gdp
        delta_spending_total = 0
        delta_revenue_total = 0
        impacts = {}
        # Leviers publiés au RAPPORT (measure_impacts de l'API) — cf. le filtre de
        # significativité plus bas ; le moteur, lui, lit `impacts` en entier.
        self._impacts_publies = set()
        # Log des mesures actives en 2026 pour débogage
        if year == 2026:
            active_measures = self.detect_active_measures()
            if active_measures:
                _log_debug(self.debug_logs, "=== MESURES ACTIVES ===")
                for measure in active_measures:
                    _log_debug(self.debug_logs, f" • {measure}")
            else:
                _log_debug(self.debug_logs, "=== STATUS QUO - Aucune mesure active ===")
        # Traite chaque mesure définie dans self.mesures
        # BUDGETLAB_STRICT (CI/calibration) : collecter toutes les mesures en
        # échec d'une même année et lever un ExceptionGroup APRÈS la boucle,
        # plutôt qu'un fail-fast sur la première (qui masquerait les suivantes).
        strict_mode = _mode_strict()
        strict_failures: list[Exception] = []
        # `warned` : dédup des WARNING de la porte sur la durée d'une
        # simulation (reset dans _reset_state) — le clamp/retrait reste
        # appliqué chaque année, seule la journalisation est dédupliquée.
        # Initialisés ici si apply_measures est appelée hors simulate()
        # (tests unitaires).
        if not hasattr(self, '_domain_clamp_warned'):
            self._domain_clamp_warned = set()
        if not hasattr(self, '_corrections'):
            self._corrections, self._avis = {}, {}
        if not hasattr(self, '_ecretages'):
            self._ecretages = {}
        for measure_id, parameters in self.mesures.items():
            if measure_id not in self.measure_registry:
                # Release E (W1, contrat § 5.1) : la porte d'entrée
                # (_param_domain.retirer_leviers_inconnus) refuse ou retire
                # tout levier inconnu ; en arriver ici est un défaut du MOTEUR
                # (porte contournée), jamais une faute de l'appelant. Avant :
                # `continue` silencieux.
                raise RuntimeError(
                    f"levier inconnu {measure_id!r} après la porte d'entrée : défaut du "
                    f"moteur (porte des leviers inconnus contournée)")
            measure = self.measure_registry[measure_id]
            delta_spending, delta_revenue = 0, 0
            # Bloc `null` = levier ABSENT : sauté, absent de `impacts` (≠ `{}` ;
            # un bloc mal formé, lui, échoue bruyamment ci-dessous).
            if tracer_si_levier_null(measure_id, parameters,
                                     warned=self._domain_clamp_warned):
                continue
            try:
                # Porte des NOMS (v0.6.10, contre-audit V2-04), avant celle des
                # valeurs : un nom que le levier ne lit pas → STRICT :
                # ParametreInconnu (EntreeInvalide, 422 côté API) ; tolérant :
                # WARNING + correction (report.valid=false), le levier reste
                # appliqué avec ses paramètres connus.
                valider_noms_parametres(
                    measure_id, parameters, strict=strict_mode,
                    warned=self._domain_clamp_warned,
                    corrections=self._corrections,
                )
                # Porte unique Lot C Item 1 : borne intensite par domaine
                # AVANT le dispatch. Tolérant = warning+clamp ; STRICT =
                # ValueError capté par l'except infra → ExceptionGroup
                # (synergie Item 3). No-op (objet identique) hors registre
                # ou intensite valide → golden master byte-identique.
                parameters = validate_intensite_domain(
                    measure_id, parameters, strict=strict_mode,
                    warned=self._domain_clamp_warned,
                    corrections=self._corrections,
                    ecretages=self._ecretages,
                )
                # Même porte pour les paramètres NOMMÉS des handlers
                # symétrisés (PARAM_DOMAINS, revue 2026-08-04) : ferme la
                # propagation silencieuse de NaN et la bande hors-UI ; retire
                # aussi les clés à `None` (null = pas de valeur → défaut du
                # handler, Sentry FRANCE-BUDGET-Z).
                parameters = validate_param_domains(
                    measure_id, parameters, strict=strict_mode,
                    warned=self._domain_clamp_warned,
                    corrections=self._corrections,
                    ecretages=self._ecretages,
                )
                # Modes EXCLUSIFS (v0.6.10, réfutation de V2-04), sur le bloc
                # que le handler reçoit (après retrait des null/non-finis) :
                # une clé admise mais masquée par une autre (`taux` avec
                # `intensite`) → STRICT : ParametreIgnore (422) ; tolérant :
                # WARNING + correction (report.valid=false).
                valider_modes_exclusifs(
                    measure_id, parameters, strict=strict_mode,
                    warned=self._domain_clamp_warned,
                    corrections=self._corrections,
                )
                # Rythme de l'âge (26/11/2026) : part tout de suite et durée de la
                # montée qualifient un âge posé, pour un début jusqu'à l'année
                # limite dérivée du droit en vigueur (2028) ; la part tout de suite
                # est une baisse, entre l'âge posé et la loi de l'année de début
                # (horloge du levier) ; les deux durées de montée sont des entiers.
                # STRICT : ValeurInvalide (422) ; tolérant : la même règle est
                # appliquée par le handler et les canaux macro
                # (`_seniors.regles_du_rythme_age`, `_seniors.annees_de_montee` :
                # clé ignorée sans âge posé ou après l'année limite, part ramenée
                # dans l'intervalle, durée ramenée à l'entier), et signalée ici.
                valider_rythme_de_l_age(
                    measure_id, parameters, origine=self._origine(measure_id),
                    strict=strict_mode, warned=self._domain_clamp_warned,
                    corrections=self._corrections,
                )
                if measure_id in self.measure_handlers:
                    # Python handler takes precedence over ASTEVAL formula.
                    # v0.7.0 (lot C) : composition des horloges à partir du
                    # début du programme (_evaluer_handler) ; un appel sinon.
                    delta_spending, delta_revenue, measure_impacts = self._evaluer_handler(
                        measure, parameters, year, gdp, inflation, unemployment
                    )
                    # Contrat v0.6.8 : un handler qui déplace des euros dit
                    # lesquels touchent les ménages (clé `menages`, à zéro si
                    # aucun). Sans elle, l'indice de pouvoir d'achat compterait
                    # le levier nul SANS le dire : échec bruyant (ERROR +
                    # HANDLER_FAILED_KEY, escalade stricte) par l'except infra.
                    if (delta_spending or delta_revenue) and 'menages' not in measure_impacts:
                        raise RuntimeError(
                            f"handler {measure_id} sans canaux ménages (clé 'menages')")
                    # Même contrat pour les prélèvements sociaux sur les prestations
                    # (engine/prelevements_prestations.py) : une prestation en espèces
                    # sans nature déclarée, ou un levier à composition sans le montant
                    # de son retour, serait comptée sans prélèvement SANS le dire.
                    prelevements_prestations.verifier_declaration(measure_id, measure_impacts)
                elif measure.get('type') == 'formule':
                    # Fall back to ASTEVAL formula (évaluation : _evaluer_formule)
                    delta_spending, delta_revenue, measure_impacts = self._evaluer_formule(
                        measure, parameters, year, gdp, inflation, unemployment)
                    # Part d'investissement productif de la dépense (release E,
                    # contre-vérification I2) : publiée seulement si non nulle,
                    # lue par les impulsions (engine/growth.py).
                    # Lot 5c : plus la part investie des autres paramètres du
                    # levier (dotation aux collectivités), même source que l'effet
                    # d'offre (part_investie_des_autres_parametres).
                    param_inv = self.INVESTISSEMENT_PRODUCTIF_PARTIEL.get(measure_id)
                    if param_inv is not None and isinstance(parameters, dict):
                        part_inv = parameters.get(param_inv, 0)
                        part = (float(part_inv) if isinstance(part_inv, (int, float))
                                and not isinstance(part_inv, bool) else 0.0)
                        part += self.part_investie_des_autres_parametres(
                            measure_id, lambda p, d: parameters.get(p, d))
                        if part:
                            measure_impacts['depenses_investissement'] = part
                    # Contrat v0.6.8 (revue passe 1, L2) : une formule ne pose
                    # aucun canal ménages. Côté dépenses, zéro effet direct est
                    # l'arbitrage 2 ; côté recettes, l'indice compterait la taxe
                    # nulle SANS le dire → avis explicite (une fois par levier).
                    if delta_revenue and (measure_id, 'FORMULE_MENAGES') not in self._domain_clamp_warned:
                        self._domain_clamp_warned.add((measure_id, 'FORMULE_MENAGES'))
                        logger.warning(
                            "Formule %s côté recettes sans canal ménages : effet direct "
                            "sur le pouvoir d'achat compté nul", measure_id)
                    # Avis HORS de la déduplication du journal (lot 6) : le jeu
                    # _domain_clamp_warned est partagé avec l'évaluation hors effet
                    # propre de l'année, dont l'état est ensuite jeté ; un avis posé
                    # sous sa garde serait perdu. setdefault : texte de la première
                    # année, comme avant.
                    if delta_revenue:
                        self._avis.setdefault(
                            (measure_id, 'FORMULE_MENAGES'),
                            f"{measure_id} : mesure « formule » côté recettes, sans "
                            f"canal ménages — effet direct sur le pouvoir d'achat "
                            f"compté nul (seul l'effet par la croissance), dès {year}")
                else:
                    # No handler and no formula - skip
                    _log_debug(self.debug_logs, f"Mesure {measure_id}: ni handler Python ni formule ASTEVAL - ignoree")
                    continue
                # Plafonne impacts individuels à 5% PIB (FMI, 2010)
                max_impact = 0.05 * gdp
                # Detection clip : signal une mesure aux ordres de grandeur suspects (calibration ou bug)
                plafonnee = abs(delta_spending) > max_impact or abs(delta_revenue) > max_impact
                # Une ligne par levier et par simulation (v0.6.7) : le
                # plafond mord en général chaque année, à l'identique.
                if plafonnee and (measure_id, 'CLIP_5') not in self._domain_clamp_warned:
                    self._domain_clamp_warned.add((measure_id, 'CLIP_5'))
                    logger.warning(
                        "CLIP 5%% PIB Y%d %s : delta_spending=%.1f delta_revenue=%.1f (max=%.1f)",
                        year, measure_id, delta_spending, delta_revenue, max_impact,
                    )
                clip_dep = np.clip(delta_spending, -max_impact, max_impact)
                clip_rec = np.clip(delta_revenue, -max_impact, max_impact)
                if 'menages' in measure_impacts:
                    # Même plafond pour les euros des ménages que pour le budget
                    # dont ils sont issus, côté par côté, puis le plafond lui-même
                    # sur chaque canal (un canal sans contrepartie budgétaire ne
                    # lui échappe pas). No-op sur les scénarios publiés.
                    canaux = borner_canaux(
                        measure_impacts['menages'],
                        clip_dep / delta_spending if delta_spending else 1.0,
                        clip_rec / delta_revenue if delta_revenue else 1.0)
                    bornes = {c: float(np.clip(v, -max_impact, max_impact))
                              for c, v in canaux.items()}
                    plafonnee = plafonnee or bornes != canaux
                    measure_impacts['menages'] = bornes
                if plafonnee:
                    self._avis.setdefault(
                        (measure_id, 'CLIP_5'),
                        f"{measure_id} : impact plafonné à 5 % du PIB par "
                        f"mesure (plafond du modèle, FMI 2010), dès {year}")
                # Montant par levier (engine/par_levier.py) : raboté du même rapport que le total,
                # ou retiré si le groupe a deux côtés dont un seul est raboté. Rapport seulement.
                if par_levier.CLE in measure_impacts:
                    detail = par_levier.au_plafond_par_mesure(
                        measure_impacts[par_levier.CLE], delta_spending, delta_revenue, clip_dep, clip_rec)
                    if detail is None:
                        del measure_impacts[par_levier.CLE]
                        if (measure_id, 'PAR_LEVIER_PLAFOND') not in self._domain_clamp_warned:
                            self._domain_clamp_warned.add((measure_id, 'PAR_LEVIER_PLAFOND'))
                            logger.warning(
                                "%s : plafond de 5 %% du PIB sur un seul côté d'un groupe à dépenses et "
                                "recettes, montant par levier (par_levier) non publié dès %d", measure_id, year)
                    else:
                        measure_impacts[par_levier.CLE] = detail
                delta_spending, delta_revenue = clip_dep, clip_rec
                # Propager le clip aux measure_impacts (sinon multiplicateur calculé sur valeur
                # non-clip mais budget appliqué sur valeur clip → incohérence interne)
                if 'depenses_investissement' in measure_impacts and clip_dep != measure_impacts['depenses']:
                    measure_impacts['depenses_investissement'] *= (
                        clip_dep / measure_impacts['depenses'] if measure_impacts['depenses'] else 0.0)
                # Même chose pour le coût des postes en volume (règle unique de la paie publique).
                if 'emplois_publics' in measure_impacts and clip_dep != measure_impacts['depenses']:
                    measure_impacts['emplois_publics'] *= (
                        clip_dep / measure_impacts['depenses'] if measure_impacts['depenses'] else 0.0)
                # Et pour le montant des prélèvements sur les prestations d'un levier à
                # composition (la prestation, part de la dépense, l'est par borner_canaux).
                cle_prelevements = prelevements_prestations.CLE_MONTANT
                if cle_prelevements in measure_impacts and clip_dep != measure_impacts['depenses']:
                    measure_impacts[cle_prelevements] *= (
                        clip_dep / measure_impacts['depenses'] if measure_impacts['depenses'] else 0.0)
                measure_impacts['depenses'] = delta_spending
                measure_impacts['recettes'] = delta_revenue
                delta_spending_total += delta_spending
                delta_revenue_total += delta_revenue

                # Vérifier si la mesure a un impact budgétaire OU macroéconomique significatif.
                # Les prélèvements sur les prestations d'un levier à composition sont un montant
                # du solde de l'année (engine/prelevements_prestations.py) : un levier « croisé »
                # (solidarité +10, pensions −10) n'a ni dépense ni prestation, mais un retour.
                has_budget_impact = (abs(delta_spending) > 0.1 or abs(delta_revenue) > 0.1 or abs(
                    measure_impacts.get(prelevements_prestations.CLE_MONTANT, 0)) > 0.1)
                has_macro_impact = (
                    abs(measure_impacts.get('gini', 0)) > 0.0001 or
                    abs(measure_impacts.get('competitivite', 0)) > 0.0001 or
                    any(abs(v) > 0.1 for v in measure_impacts.get('menages', {}).values())
                )

                # v0.6.7 (lot 3b) : TOUT levier évalué entre dans `impacts`, que lit
                # le moteur (impulsions et multiplicateurs, effets directs sur le
                # chômage, impact TVA, Gini, compétitivité, clip 10 %) ; un levier
                # aux effets nuls n'y change rien. Le filtre de significativité ne
                # décide plus que du RAPPORT (measure_impacts de l'API, inchangé).
                # Appliqué au moteur, il comptait le BUDGET d'un levier à |Δ| ≤ 0,1
                # Md€ sans son effet macro, qui « apparaissait » d'un coup au seuil :
                # prévention de im_rabot_2029 à 7,6 Md€, gap 2027 −2,0002 → −1,9992,
                # bascule de régime, −1,67 pt de dette 2035 (08810ad).
                impacts[measure_id] = measure_impacts
                if has_budget_impact or has_macro_impact:
                    self._impacts_publies.add(measure_id)
                    if has_budget_impact:
                        _log_debug(self.debug_logs,
                            f"Mesure {measure_id}: "
                            f"Δdép={delta_spending:.1f} Md€, "
                            f"Δrec={delta_revenue:.1f} Md€"
                        )
            except Exception as e:
                # Une ligne par levier et par simulation (v0.6.7 : avant, une
                # par année simulée — 50 événements Sentry pour periods=50).
                # Faute de l'APPELANT (valeur non numérique, hors domaine en
                # strict) → WARNING ; tout le reste est un bug moteur → ERROR.
                if isinstance(e, EntreeInvalide):
                    if (measure_id, 'PARAM_INVALIDE') not in self._domain_clamp_warned:
                        self._domain_clamp_warned.add((measure_id, 'PARAM_INVALIDE'))
                        logger.warning(
                            "PARAM_INVALIDE %s : %s — levier en échec, effet "
                            "compté nul (entrée appelante à corriger)", measure_id, e,
                        )
                    cause = str(e)
                elif (measure_id, 'ECHEC') not in self._domain_clamp_warned:
                    self._domain_clamp_warned.add((measure_id, 'ECHEC'))
                    logger.error("Mesure %s échouée: %s", measure_id, e, exc_info=True)
                    cause = "erreur interne du moteur"
                else:
                    cause = "erreur interne du moteur"
                self._corrections.setdefault(
                    (measure_id, 'ECHEC'),
                    f"{measure_id} : levier en échec ({cause}), effet compté nul")
                _log_debug(self.debug_logs, f"⚠ Erreur mesure {measure_id}: {e}")
                # _handler_failed évite qu'une régression silencieuse passe quand la mesure
                # était à default (delta=0 attendu == 0 obtenu sur crash). Voir
                # docs/REFACTOR_SPLIT_PLAN.md Phase 0.7.
                self._impacts_publies.add(measure_id)  # un échec est toujours publié
                impacts[measure_id] = {
                    'erreur': str(e),
                    'depenses': 0,
                    'recettes': 0,
                    HANDLER_FAILED_KEY: True,
                }
                # BUDGETLAB_STRICT (CI/calibration) escalade ; prod absorbe pour
                # ne pas casser le service citoyen. On annote l'exception de la
                # mesure fautive et on la collecte : l'ExceptionGroup est levé
                # après la boucle (cf. strict_failures supra).
                if strict_mode:
                    e.add_note(f"measure_id={measure_id}, year={year}")
                    strict_failures.append(e)
        # Fail-fast STRICT : lever en une fois toutes les exceptions handler
        # collectées, AVANT d'appliquer des totaux issus d'un calcul partiel.
        # apply_measures est appelée une fois PAR ANNÉE → strict_failures est
        # borné à l'année courante (pas d'accumulation inter-annuelle).
        # INVARIANT : aucun code exécutable ne doit s'intercaler entre la fin
        # de la boucle ci-dessus et ce raise — sinon une exception levée là
        # masquerait silencieusement les strict_failures collectées.
        if strict_failures:
            raise ExceptionGroup(
                f"{len(strict_failures)} handler(s) en échec en mode BUDGETLAB_STRICT",
                strict_failures,
            )
        # Plafond de l'impact total à 10% PIB (FMI, 2010). Release E (W1,
        # contrat § 5.4) : la mesure est conservée dans les deux modes de
        # PLAFOND_TOTAL_MODE (relu à chaque appel) et publiée dans
        # cadre.plafond_total ; 'avertissement' (défaut, décision D6 du
        # 12/11/2026) n'en fait aucune et pose un avis ; 'reduction' garde la
        # réduction proportionnelle v0.7.2.
        if PLAFOND_TOTAL_MODE not in PLAFOND_TOTAL_MODES:
            raise RuntimeError(f"PLAFOND_TOTAL_MODE = {PLAFOND_TOTAL_MODE!r} hors de "
                               f"{PLAFOND_TOTAL_MODES} (constants.py, bloc W1)")
        total_impact = abs(delta_spending_total) + abs(delta_revenue_total)
        if hasattr(self, '_impact_total_par_annee'):
            self._impact_total_par_annee[year] = total_impact / gdp * 100
        if total_impact > PLAFOND_IMPACT_TOTAL_PIB * gdp and PLAFOND_TOTAL_MODE == 'avertissement':
            if ('*', 'PLAFOND_10') not in self._domain_clamp_warned:
                self._domain_clamp_warned.add(('*', 'PLAFOND_10'))
                logger.warning(
                    "PLAFOND 10%% PIB TOTAL Y%d : impact total %.1f Md€ > %.1f Md€ — "
                    "avertissement, aucune réduction", year, total_impact,
                    PLAFOND_IMPACT_TOTAL_PIB * gdp)
            # Avis posé à la première année (ordre des avis) ; simulate() le
            # récrit avec la liste complète des années (_avis_plafond_total).
            self._avis.setdefault(('*', 'PLAFOND_10'), _avis_plafond_total([year]))
            if hasattr(self, '_annees_plafond_total') and year not in self._annees_plafond_total:
                self._annees_plafond_total.append(year)
        elif total_impact > PLAFOND_IMPACT_TOTAL_PIB * gdp:
            scaling_factor = (PLAFOND_IMPACT_TOTAL_PIB * gdp) / total_impact
            # Plafond systémique (FMI 2010) : signal visible hors mode debug —
            # cohérent avec le CLIP 5 % PIB par mesure (un total >10 % PIB
            # traduit une calibration agrégée aberrante, pas un cas nominal).
            # Une ligne par simulation (v0.6.7) : le plafond mord en général
            # chaque année — avant, 10 WARNING par requête sur 10 ans.
            if ('*', 'CLIP_10') not in self._domain_clamp_warned:
                self._domain_clamp_warned.add(('*', 'CLIP_10'))
                logger.warning(
                    "CLIP 10%% PIB TOTAL Y%d : impact total %.1f Md€ > 10%% PIB "
                    "(plafond=%.1f Md€) → scaling ×%.4f",
                    year, total_impact, PLAFOND_IMPACT_TOTAL_PIB * gdp, scaling_factor,
                )
            self._avis.setdefault(
                ('*', 'CLIP_10'),
                f"impact total des mesures plafonné à {PLAFOND_IMPACT_TOTAL_PIB * 100:g} % du "
                f"PIB (plafond du modèle, FMI 2010), dès {year}")
            # Années où le plafond mord (v0.7.0) : l'avis existant, exposé sous
            # forme structurée dans le bloc `cadre` (fiche d'un programme
            # concerné). Rapport seulement : le plafond lui-même est inchangé.
            if hasattr(self, '_annees_plafond_total') and year not in self._annees_plafond_total:
                self._annees_plafond_total.append(year)
            delta_spending_total *= scaling_factor
            delta_revenue_total *= scaling_factor
            for measure_id in impacts:
                for key, val in impacts[measure_id].items():
                    if key in _BUDGET_KEYS and isinstance(val, (int, float, np.integer, np.floating)):
                        impacts[measure_id][key] = val * scaling_factor
                if 'menages' in impacts[measure_id]:
                    impacts[measure_id]['menages'] = borner_canaux(
                        impacts[measure_id]['menages'], scaling_factor, scaling_factor)
                if par_levier.CLE in impacts[measure_id]:
                    impacts[measure_id][par_levier.CLE] = par_levier.raboter(
                        impacts[measure_id][par_levier.CLE], scaling_factor)
            _log_debug(self.debug_logs, f"Y{year}: Mesures plafonnées à 10% PIB")
        # Mise à jour des dépenses et recettes
        spending += delta_spending_total
        revenues += delta_revenue_total

        if year == 2026 or abs(delta_revenue_total) > 10:
            _log_debug(self.debug_logs, f"Y{year}: 📊 RECETTES FINALES:")
            _log_debug(self.debug_logs, f"  Base (avant mesures): {revenues - delta_revenue_total:.1f} Md€")
            _log_debug(self.debug_logs, f"  Delta mesures: {delta_revenue_total:.1f} Md€")
            _log_debug(self.debug_logs, f"  TOTAL: {revenues:.1f} Md€")
            _log_debug(self.debug_logs, f"  Ratio/PIB: {revenues/gdp*100:.1f}%")

        return spending, revenues, impacts

    def _rabot_vivier_au_rapport(self, fin: int) -> Optional[Dict]:
        """Rabot du curseur ``fonction_publique.effectifs`` par le vivier de
        départs (v0.7.2, revue passe 1 : écrêtage visible). Le handler
        (``handlers/efficience.py``) consigne chaque année où la cible de
        l'année dépasse la capacité du vivier (67 % des départs cumulés, moins
        la réforme de l'État) ; une seule entrée par simulation en sort, celle
        de la DERNIÈRE année rabotée : ``applique`` = postes réellement retirés
        cette année-là, ``borne`` = ``[-capacité, None]`` (pas de borne haute :
        une création ne puise pas dans le vivier), ``annee`` = cette année.
        Pose aussi un AVIS (``report.warnings``) : limite structurelle du
        modèle, pas une entrée invalide, ``report.valid`` est inchangé. None si
        rien n'est raboté. ``fin`` : dernière année simulée."""
        rabots = getattr(self, '_rabots_vivier', None)
        if not rabots:
            return None
        premiere, derniere = min(rabots), max(rabots)
        dernier = rabots[derniere]

        def postes(x: float) -> str:
            return f"{x:+,.0f}".replace(',', ' ')

        suite = (f"cible non atteinte à l'horizon {fin}" if derniere >= fin
                 else f"cible atteinte à partir de {derniere + 1}")
        periode = str(derniere) if premiere == derniere else f"{premiere} à {derniere}"
        self._avis.setdefault(
            ('fonction_publique', 'VIVIER'),
            f"fonction_publique.effectifs : cible {postes(dernier['cible'])} postes rabotée par "
            f"le vivier de départs ({FP_TAUX_NON_REMPLACEMENT_MAX * 100:g} % des départs cumulés, "
            f"réforme de l'État comprise) de {periode} ; {postes(dernier['realise'])} réalisés "
            f"en {derniere}, {suite}")
        return {**entree_levier_ecrete('fonction_publique.effectifs', dernier['cible'],
                                       dernier['realise'], [-dernier['capacite'], None],
                                       'vivier'),
                'annee': derniere}

    def _demande_de_l_annee(self, year: int, year_idx: int, etat_croissance: Dict,
                            niveaux: Dict, conjoncture, etat_inflation: Dict,
                            inflation_prev_year: float, gdp_real: float,
                            unemployment: float, output_gap: float) -> DemandeAnnee:
        """Bloc « demande » de l'année (boucle annuelle de ``simulate``) :
        croissance avec l'impulsion du budget dont ``niveaux`` donne les efforts
        (âge 0 de son profil), prix de l'année, PIB au déflateur contemporain,
        chômage, flux organiques aux prix de l'année, puis mesures de l'année.
        Appelé deux fois par année : hors de l'effet propre du budget
        (``_niveaux_hors_effet_propre``, sur une copie de l'état), puis pour de
        bon. Ordre des appels inchangé depuis la refonte « assemblage temporel »
        (2026-06)."""
        growth = self.calculate_growth(year_idx, dict(etat_croissance, niveaux_impulsion=niveaux))
        # Choc de demande OBSERVÉ (v0.6.9, constants.py) : ajouté ICI, après
        # la croissance modélisée et AVANT tous ses lecteurs — PIB, Okun,
        # recettes, écart de production et hystérèse du potentiel (fin
        # d'année). Ni impulsion budgétaire (aucun multiplicateur), ni choc
        # d'offre (le potentiel ne le voit que par l'hystérèse, sur la croissance
        # cyclique) ; la Phillips le lit en t+1 par l'écart de production, comme
        # tout choc de demande — calculate_inflation, ci-dessous, ne lit pas la
        # croissance de l'année. Hors du contrôle du domaine [−3,5 % ; +2,5 %]
        # de calculate_growth : c'est une donnée constatée, pas une sortie du
        # modèle. Absent de la table = aucune opération (bit-identique).
        choc_demande = conjoncture.CHOCS_DEMANDE_OBSERVES.get(year)
        if choc_demande is not None:
            growth = growth + choc_demande
            _log_debug(self.debug_logs,
                f"Y{year_idx}: Choc de demande observé {choc_demande*100:+.2f} pt")
        # Atterrissage (lot E) : croissance OBSERVÉE de l'année injectée, au
        # même point d'application que le choc de demande v0.6.9 (choc =
        # cible − croissance du modèle, publié ; jamais forcée en 2027+).
        growth = self._atterrir(year, 'croissance', growth)
        _log_debug(self.debug_logs, f"Y{year_idx}: Croissance = {growth:.3f}")

        inflation = self.calculate_inflation(year_idx, etat_inflation)
        # Atterrissage (lot E) : DÉFLATEUR du PIB sourcé, imposé s'il est
        # donné (2026 : 1,5 % injecté ; null = déflateur du modèle). Jamais
        # l'IPC : il passe par le coin de prix de la consommation (bloc
        # pouvoir d'achat).
        inflation_atterrie = self._atterrir(year, 'deflateur', inflation)
        if inflation_atterrie != inflation:
            if self.inflation_part_tva:
                # Un déflateur observé ne se décompose pas : aucune année atterrie ne
                # porte de passage de TVA (l'atterrissage précède le programme, et le
                # passage suit l'entrée en vigueur d'un an). Cas non modélisé.
                raise RuntimeError(
                    f"Atterrissage {year} : déflateur observé imposé une année où la TVA "
                    f"passe dans les prix ({self.inflation_part_tva:+.6f}) — cas non modélisé")
            inflation = inflation_atterrie
            self.inflation_precedente = inflation
        _log_debug(self.debug_logs, f"Y{year_idx}: Inflation = {inflation:.3f}")

        # [SUPPRIMÉ Phase 2 — 2026-05-16, option B] Un ajustement
        # d'élasticité recettes sur la VARIATION d'inflation se
        # trouvait après le calcul d'inflation (`revenues_after *= 1 +
        # (inflation - inflation_precedente) * 0.5`). NE PAS
        # réactiver : (1) mort par construction — calculate_inflation
        # réécrit self.inflation_precedente avant ce point (0/10 ans) ;
        # (2) double-comptage — calculate_revenues (engine/revenues.py)
        # modélise déjà inflation→recettes via l'élasticité au PIB
        # nominal. Réactivation = biais optimiste systématique de la
        # dette. Chiffrage + décision : docs/REFACTOR_SPLIT_PLAN.md
        # (item Phase 2 résolu).

        # PIB de l'année (déflateur contemporain)
        gdp_real = gdp_real * (1 + growth)
        self.deflateur_cumule *= (1 + inflation)
        # Part de la TVA dans le prix du PIB (arbitrage du mainteneur du 23/11/2026) :
        # rapport du prix du PIB au même prix sans la part de la TVA dans l'inflation
        # de chaque année (calculate_inflation). Le PIB en valeur et la dette la
        # portent ; le pouvoir d'achat la retire du prix du PIB et du revenu privé
        # qu'il lit (engine/rdb.py), la TVA y entrant par son coin fiscal : elle
        # n'est comptée qu'une fois dans les prix à la consommation. 1,0 exactement
        # sans TVA (x / x) : sorties inchangées au bit.
        self.part_tva_prix_pib *= (1 + inflation) / (1 + inflation - self.inflation_part_tva)
        gdp_nominal = gdp_real * self.deflateur_cumule
        _log_debug(self.debug_logs, f"Y{year_idx}: PIB nominal = {gdp_nominal:.1f}")

        # Chômage contemporain (Okun sur la croissance de l'année). Impacts
        # DIRECTS des mesures : budget de t−1 (_last_impacts) — retard sans
        # source, déclaré en limite (METHODOLOGIE, « Calendrier de l'impulsion »).
        unemployment = self.calculate_unemployment(growth, unemployment, year_idx, self._last_impacts)
        # Atterrissage (lot E) : taux de chômage observé, après Okun et
        # avant les flux (la dépense chômage de l'année le suit).
        unemployment = self._atterrir(year, 'chomage', unemployment)

        # Flux budgétaires aux prix de l'année
        revenues_base = self.calculate_revenues(gdp_nominal, growth, inflation, year_idx)
        spending_base = self.calculate_expenditures(
            gdp_nominal,
            inflation,            # déflateur contemporain (part non indexée)
            inflation_prev_year,  # part indexée sur l'inflation passée
            unemployment,
            year_idx,
            output_gap
        )
        _log_debug(self.debug_logs, f"Y{year_idx}: Base: rec={revenues_base:.1f}, dep={spending_base:.1f}")

        # Mesures de l'année (handlers à l'inflation contemporaine). Mémoire de
        # l'inflation par année civile, lue par les handlers qui cumulent un
        # écart de prix sur plusieurs revalorisations (v0.6.7 : désindexation
        # des prestations — sans elle, l'écart passé était réécrit à l'inflation
        # du jour).
        self._inflation_par_annee[year] = inflation
        # Indice de prix des dépenses de l'année (après calculate_expenditures),
        # lu par la référence datée du SMIC (lot SMIC).
        self._indice_prix_par_annee[year] = self.indice_prix_depenses()
        spending_after, revenues_after, impacts = self.apply_measures(
            year, spending_base, revenues_base, gdp_nominal,
            inflation, unemployment
        )
        return DemandeAnnee(growth, inflation, gdp_real, gdp_nominal, unemployment, revenues_base,
                            spending_base, spending_after, revenues_after, impacts)

    def _niveaux_hors_effet_propre(self, year: int, year_idx: int, etat_croissance: Dict,
                                   conjoncture, etat_inflation: Dict,
                                   inflation_prev_year: float, gdp_real: float,
                                   unemployment: float, output_gap: float) -> Dict:
        """Efforts du budget de l'année, en part du PIB, évalués HORS de son
        effet propre (lot 6, calendrier de l'impulsion) : le bloc « demande » de
        l'année tourne avec l'impulsion de ce budget nulle (niveaux mémorisés du
        budget précédent), sur l'état macro que lui laissent les budgets passés,
        et rend les efforts de ses mesures au PIB nominal de cet état. C'est la
        valorisation qu'avait l'impulsion avant ce lot (le budget de t−1 évalué
        à l'état de t−1, avant son propre effet), appliquée l'année même : seul
        le calendrier change. Une impulsion ainsi mesurée est « ex ante » au
        sens des variantes publiées (Mésange 2017 : chocs fiscaux de « 1 % du
        PIB ex ante ») : la variation du rendement d'une mesure due à son
        propre effet sur l'activité joue sur le solde (mesures publiées, évaluées
        ensuite à l'état final), pas sur l'impulsion. Le bloc tourne sur une
        COPIE profonde de l'état d'instance (``_ETAT_PARTAGE_HORS_EFFET_PROPRE``
        excepté) : les originaux sont remis tels quels ensuite, y compris sur
        exception, et les attributs créés pendant l'évaluation retirés."""
        originaux = {k: v for k, v in vars(self).items() if k not in _ETAT_PARTAGE_HORS_EFFET_PROPRE}
        vars(self).update(copy.deepcopy(originaux))
        try:
            demande = self._demande_de_l_annee(
                year, year_idx, etat_croissance, self._niveaux_impulsion, conjoncture,
                etat_inflation, inflation_prev_year, gdp_real, unemployment, output_gap)
        finally:
            for cle in [k for k in vars(self) if k not in originaux
                        and k not in _ETAT_PARTAGE_HORS_EFFET_PROPRE]:
                delattr(self, cle)
            vars(self).update(originaux)
        return niveaux_du_budget(demande.impacts, demande.gdp_nominal,
                                 self.multipliers.MESURES_MULTIPLICATEUR_NET,
                                 leviers_de_transfert=self.TRANSFER_MEASURES,
                                 prestations_non_reclassees=self.PRESTATIONS_NON_RECLASSEES)

    @_entree_retablie
    def simulate(self) -> Tuple[pd.DataFrame, pd.DataFrame, Dict]:
        """
        Simulation principale V4.5 avec OUTPUT_GAP DYNAMIQUE CORRIGÉ
        """
        # Réinitialiser TOUT l'état mutable avant chaque simulation
        # Sans cela, un second appel démarre depuis l'état final du premier
        self._reset_state()
        # Corrections lisibles par l'écran (release E, W1) : leviers inconnus et
        # exclusions mutuelles, report.corrections ; même portée que
        # self._corrections (une simulation).
        self._corrections_regles = {}
        # Porte d'ENTRÉE (v0.6.7), cf. _entree_retablie. Objet identique si
        # tout est valide (golden master byte-identique).
        self.mesures = assainir_mesures(
            self.mesures, strict=_mode_strict(),
            warned=self._domain_clamp_warned,
            corrections=self._corrections, avis=self._avis,
            ecretages=self._ecretages, regles=self._corrections_regles,
            connus=self.measure_registry,
        )
        # Cadre temporel (v0.7.0, engine/cadre.py) : mode, année de début, droit
        # en vigueur. Mode historique (annee_debut absent ou 2026) : le
        # programme s'applique dès 2026, au bit près comme en v0.6.11. Profils
        # temporels (release E, W1) : calendrier des montants, mode cadre.
        self._cadre = CadreTemporel.preparer(
            self.mesures, self.annee_debut, rampe=self.rampe,
            profils=getattr(self, 'profils', None), strict=_mode_strict(),
            warned=self._domain_clamp_warned, corrections=self._corrections,
            avis=self._avis)
        # Mondes de la composition des horloges (lot C) : mode cadre seulement.
        self._mondes = creer_mondes(self._cadre) if self._cadre.actif else None
        # Années où le plafond de 10 % du PIB est dépassé, et impact total
        # mesuré chaque année en % du PIB (rapport, v0.7.0 ; release E, W1).
        self._annees_plafond_total = []
        self._impact_total_par_annee = {}
        # Filet de croissance (contre-vérification m6) : (année, valeur calculée,
        # valeur retenue) de chaque écrêtage, pour l'avis du rapport.
        self._filet_croissance = []
        # Borne d'inflation (lot de corrections sourcées du 26/11/2026) : {année : (valeur calculée, valeur retenue)}
        # de chaque année où elle mord, pour l'avis du rapport (``engine/inflation.py``, ``BORNE_INFLATION``).
        self._borne_inflation = {}
        # Atterrissage (lot E) : années injectées DANS l'horizon simulé, journal
        # de la décomposition (une année simulée doit y être complète :
        # CadreTemporel.rapport_atterrissage).
        self._journal_atterrissage = {}
        if self._cadre.etat is not None:
            self._journal_atterrissage = {an: {} for an in self._cadre.etat.atterrissage.annees
                                          if an <= self.annee_base + self.periods}

        # Guard: PIB_BASE doit être > 0 pour éviter divisions par zéro
        if self.base_params['pib_base'] <= 0:
            raise ValueError(f"PIB_BASE invalide: {self.base_params['pib_base']}. Doit être > 0.")
        # Conjoncture OBSERVÉE (v0.6.9) : mêmes tables pour tous les scénarios,
        # relues, revalidées et figées pour cette simulation (constants.py,
        # conjoncture_observee : RuntimeError si une table est devenue invalide).
        conjoncture = conjoncture_observee()
        # K_t = Π_{y ≤ t} (1 + coin_y) : prix de la consommation / prix du PIB,
        # en NIVEAU (engine/rdb.py). 1 en 2025 (année de base hors table).
        facteur_prix_conjoncture = 1.0
        # Atterrissage (lot E) : une année injectée ne peut pas recevoir AUSSI un
        # choc ou un coin des tables v0.6.9 — deux sources pour une même grandeur
        # (défaut des données serveur).
        for an in self._journal_atterrissage:
            for grandeur, table in (('croissance', 'CHOCS_DEMANDE_OBSERVES'),
                                    ('ipc', 'COIN_PRIX_CONSOMMATION')):
                if self._cadre.cible(an, grandeur) is not None and an in getattr(conjoncture, table):
                    raise RuntimeError(
                        f"Atterrissage {an} : {grandeur} injecté ET table {table} renseignée "
                        f"pour la même année (défaut des données serveur)")
        # Prix de la consommation de l'année précédente (colonne IPC, v0.7.0).
        prix_consommation_precedent = None

        results_list = []
        results_detailed = []
        validation_log = []
        measure_impacts_by_year = []  # NOUVEAU: stockage des impacts par mesure par année
        # Lot 5d : rapport PIB publié / PIB interne de l'année précédente (inflation publiée).
        self._rapport_pib_publie = 1.0

        # État initial
        gdp_nominal = self.pib_nominal
        gdp_real = self.pib_reel_base2025
        debt = self.dette_courante
        unemployment = self.base_params['chomage_base']
        inflation = self.base_params['inflation_base']
        growth = self.base_params['croissance_potentielle']
        output_gap = self.output_gap_courant  # init = OUTPUT_GAP_INITIAL (constants.py, source unique)
        purchasing_power = 100.0  # Initialisation avant la boucle (base 100 en 2025)
        pib_nominal_2025 = gdp_nominal
        # Décomposition de l'indice de pouvoir d'achat par année (engine/rdb.py),
        # non arrondie : traçabilité et tests.
        self._rdb_trace = {}
        competitivite_index = 100.0  # Indice de compétitivité des entreprises (base 100 en 2025)

        # Boucle de simulation
        for year_idx in range(0, self.periods + 1):
            year = self.annee_base + year_idx
            _log_debug(self.debug_logs, f"\n{'='*50}")
            _log_debug(self.debug_logs, f"ANNÉE {year}")
            _log_debug(self.debug_logs, '='*50)

            if year_idx == 0:
                _log_debug(self.debug_logs, f"AVANT Y2026: recettes_precedentes = {self.recettes_precedentes:.1f}")
                # Année 2025 (réalisé INSEE provisoire 2025)
                revenues = self.base_params['recettes_base']  # 1562
                spending = self.base_params['depenses_base'] - CHARGES_INTERET_MD_EUR  # 1714 - 64,7 = 1649,3
                interest_rate = self.base_params['taux_interet_base']
                interests = CHARGES_INTERET_MD_EUR
                deficit = revenues - (spending + interests)  # 1562 - 1714 = -152 (≈ -5,1% PIB)
                impacts = {}
                cout_remunerations = 0.0
                budget_effort = 0
                multiplier = 1.0
                growth = self.base_params['croissance_2025']  # INSEE: 0.9%
                inflation = self.base_params['inflation_base']  # source unique : INFLATION_BASE (seed inertie)
                self.recettes_precedentes = revenues  # 1545 Md€
                self.inflation_precedente = inflation    # 1.0%

                # NOUVEAU: Stocker impacts vides pour 2025
                measure_impacts_by_year.append({'Année': year})
                # Potentiel de l'année de base, publié tel quel : aucune mise à
                # jour d'offre n'a lieu en 2025 (v0.6.10, V2-02).
                potentiel_annee = self.potentiel_de_l_annee()
            else:
                # MESURES DE L'ANNÉE (v0.7.0, engine/cadre.py) — POINT UNIQUE, en
                # TÊTE d'année : apply_measures ET les lecteurs latéraux de
                # self.mesures (offre et chômage seniors, effet d'offre, ASU,
                # point d'indice, réforme FP) lisent le droit en vigueur avant
                # annee_debut, le programme ensuite. Mode historique : le même
                # objet chaque année.
                self.mesures = self._cadre.mesures_de_l_annee(year)
                # Horloges (lot C) : origine des leviers modifiés, lue par les
                # handlers et les lecteurs latéraux via _origine(levier).
                self._origines_courantes = self._cadre.origines_de_l_annee(year)
                if self._mondes is not None:
                    for nom in ('programme', 'droit_debut'):
                        self._mondes[nom].origines = self._origines_courantes
                    self._mondes['programme'].mesures = self.mesures
                    # Droit en vigueur DE L'ANNÉE (release E, W1, valeurs datées) :
                    # le même objet chaque année sans valeur datée après le début.
                    droit_annee = self._cadre.droit_en_vigueur_de(year)
                    for nom in ('droit_2026', 'droit_debut'):
                        self._mondes[nom].mesures = droit_annee

                # Variables d'état
                unemployment_gap = unemployment - self.base_params['chomage_nairu']
                debt_ratio = debt / gdp_nominal

                self.update_demography(year)

                # Canal d'offre de travail seniors (v0.6.1, I7) : posé en TÊTE
                # d'année, avant calculate_growth. Contrairement à l'impulsion
                # budgétaire (évaluée hors de son effet propre pour casser la
                # circularité mesures → macro → flux → mesures, lot 6), un choc
                # d'offre de travail ne dépend que du paramètre de politique et
                # du calendrier légal de l'AOD : rien à casser, et le retarder
                # décalerait d'un an tout le profil publié. Conséquence recherchée : croissance, Okun et
                # output gap de l'année lisent TOUS le même potentiel, bonus
                # inclus — le choc d'offre n'ouvre donc aucun écart (I6).
                self.update_labour_supply(year)

                _log_debug(self.debug_logs, f"Y{year_idx}: Output gap = {output_gap:.3f}")

                # ============================================================
                # BOUCLE ANNUELLE — ordre de calcul (refonte « assemblage
                # temporel » 2026-06 ; calendrier de l'impulsion, lot 6) :
                #   1. budget de l'année évalué HORS de son effet propre
                #      (_niveaux_hors_effet_propre : bloc « demande » sans
                #      l'impulsion de ce budget, sur une copie de l'état) ;
                #   2. bloc « demande » AVEC cette impulsion, âge 0 de son
                #      profil (_demande_de_l_annee) : croissance, prix (Phillips
                #      sur l'écart de fin t−1, passage de la TVA), PIB au
                #      déflateur contemporain, chômage, flux aux prix de
                #      l'année, mesures publiées ;
                #   3. taux, solde, dette, écart de production, potentiel.
                # Jusqu'au lot 6, l'impulsion du budget de t n'agissait qu'en
                # t+1 (« lag standard » pour casser la circularité mesures →
                # macro → flux → mesures, sans source) : effet nul l'année du
                # premier budget, contre 0,3 à 1,3 point de PIB dans les
                # variantes publiées (METHODOLOGIE, « Calendrier de
                # l'impulsion »). L'évaluation hors effet propre casse la même
                # circularité sans retard ni recherche de point fixe : c'est la
                # valorisation d'avant (le budget à l'état macro de son année,
                # avant son propre effet), appliquée l'année même. L'ordre
                # d'avant la refonte calculait les flux avec growth/inflation
                # de t−1 pendant que le PIB portait celles de t : le numérateur
                # des ratios vivait un an derrière le dénominateur (bug
                # d'assemblage, cf. docs/plans/refonte-annee1-assemblage.md du
                # repo parent, diagnostic 2026-06-10).
                # ============================================================

                # π_{t−1} sauvegardée AVANT calculate_inflation (qui réécrit
                # self.inflation_precedente en interne) : alimente la part
                # indexée sur l'inflation passée dans calculate_expenditures.
                inflation_prev_year = self.inflation_precedente

                economic_state_growth = {
                    'output_gap': output_gap,
                    'unemployment_gap': unemployment_gap,
                    # Ni effort net ni composition de l'expansion (lot 1) : leur
                    # dernier lecteur, l'éviction, est retiré (engine/growth.py,
                    # « RETIRÉE ») ; l'effort intérieur l'avait été avec la
                    # cicatrice d'austérité. Les impulsions sont tirées des
                    # niveaux du budget de l'année, levier par levier.
                    'debt_ratio': debt_ratio,
                    'interest_rate': self.base_params['taux_interet_base'],
                    'unemployment': unemployment,
                    'deficit_ratio': deficit / gdp_nominal  # déficit t−1 / PIB fin t−1
                }
                economic_state_inflation = {
                    'output_gap': output_gap,
                    'unemployment_gap': unemployment_gap,
                    # Aucun effort budgétaire (lot 1) : le terme d'effort de la
                    # Phillips est retiré (engine/inflation.py, « RETIRÉ ») ; le
                    # budget n'agit sur les prix que par l'écart de production et
                    # par le passage de la TVA.
                    # Impacts de t−1 (_last_impacts) : le passage de la TVA dans
                    # les prix a lieu l'année qui SUIT l'entrée en vigueur du
                    # taux — conséquence de l'ordre de calcul, sans source,
                    # déclarée en limite (METHODOLOGIE, « Calendrier de
                    # l'impulsion »). Le gate temporel (one-shot) vit dans
                    # calculate_inflation — source unique.
                    'tva_impact': self._last_impacts.get('tva_rate', {}).get('recettes', 0) / gdp_nominal,
                    # Horloge de la TVA (v0.7.0, lot C) : index d'année 2 = 2027
                    # en mode historique. Formule inchangée, seule l'année suit
                    # l'horloge du levier.
                    'annee_pass_through_tva': self._origine('tva_rate') - self.annee_base + 1,
                    # TVA à taux réduits (revue adverse de la release E, puis
                    # contre-vérification I1) : sa recette de t−1 en Md€ (part
                    # TVA seule, les accises n'y passent pas) ; calculate_inflation
                    # fait passer dans les prix chaque écart de son NIVEAU (règle
                    # de rdb.py, lue « en niveau »), quel que soit le calendrier
                    # du levier.
                    'tva_reduite_recette_md': (self._last_impacts.get('fiscalite_indirecte', {})
                                               .get('recettes_tva', 0)),
                    'pib_nominal': gdp_nominal,
                }

                # --- 1. Budget de l'année hors de son effet propre ---
                arguments = (year, year_idx, economic_state_growth, conjoncture,
                             economic_state_inflation, inflation_prev_year, gdp_real,
                             unemployment, output_gap)
                niveaux_budget = self._niveaux_hors_effet_propre(*arguments)

                # --- 2. Demande de l'année avec l'impulsion de son budget ---
                demande = self._demande_de_l_annee(
                    year, year_idx, economic_state_growth, niveaux_budget, *arguments[3:])
                (growth, inflation, gdp_real, gdp_nominal, unemployment, revenues_base,
                 spending_base, spending_after, revenues_after, impacts) = demande

                self._last_impacts = impacts
                # Lot 5d : coût employeur de l'année des rémunérations publiques du lot 5b
                # (même source que l'impulsion), pour le seul PIB PUBLIÉ (effet prix).
                cout_remunerations = self._cout_remunerations_annee(impacts)
                # Prélèvements sociaux sur les prestations en espèces (arbitrage du mainteneur du
                # 18/11/2026, engine/prelevements_prestations.py) : la CSG, la CRDS et la Casa que
                # porte une prestation versée en plus (en moins) reviennent aux administrations l'année
                # même ; elles s'ajoutent aux recettes des mesures, donc à l'effort que lit la prime de
                # taux, comme le retour de la paie publique ci-dessous. Sans prestation en espèces :
                # aucune opération.
                retour_prestations = prelevements_prestations.retour_direct(impacts)
                if retour_prestations:
                    revenues_after += retour_prestations
                # Règle unique de la paie publique (engine/paie_publique.py) : le retour direct de
                # l'année (cotisations des employeurs publics, retenues des agents) s'ajoute aux
                # recettes des mesures, donc à l'effort que lit la prime de taux ; les recettes
                # organiques ne prélèvent rien sur la production des postes en volume, qui est dans
                # le PIB nominal du moteur : ρ × leur coût en est retiré (ρ = recettes organiques /
                # PIB nominal de l'année), hors de l'effort. L'état de la récurrence des recettes
                # (recettes_precedentes) n'est pas touché : il suit le PIB, postes compris, et garde
                # ainsi le ratio ρ d'une année à l'autre. Sans paie publique : aucune opération.
                retour_paie, postes_volume = paie_publique.retour_direct(impacts)
                if postes_volume:
                    correction = revenues_base / gdp_nominal * postes_volume
                    revenues_base -= correction
                    revenues_after -= correction
                if retour_paie:
                    revenues_after += retour_paie
                if year in self._journal_atterrissage:
                    # Premier temps de l'atterrissage : effet des réajustements du
                    # droit en vigueur sur le solde, mesuré à l'état de l'année.
                    self._journal_atterrissage[year]['reajustements_md_eur'] = (
                        self._effet_reajustements(year, gdp_nominal, inflation, unemployment))

                # NOUVEAU: Stocker les impacts de cette année pour le frontend
                year_impacts = {'Année': year}
                for measure_id, measure_data in impacts.items():
                    if isinstance(measure_data, dict) and measure_id in self._impacts_publies:
                        year_impacts[measure_id] = measure_data.copy()
                        # Retour direct du groupe (CLE_RETOUR_DIRECT), sur la copie publiée seulement.
                        year_impacts[measure_id][CLE_RETOUR_DIRECT] = float(
                            retour_direct_du_levier(measure_id, measure_data))
                measure_impacts_by_year.append(year_impacts)

                # Effort budgétaire
                delta_spending = spending_after - spending_base

                # NOTE: Ajustement baseline dépenses DÉSACTIVÉ.
                # Les handlers retournent le delta TOTAL cumulé, pas marginal.
                # L'appliquer à la baseline créait un double-comptage (delta via handler
                # + baseline réduite). Nécessite un tracking per-handler des deltas
                # marginaux pour être implémenté correctement.

                delta_revenue = revenues_after - revenues_base

                # NOTE: Revenue compounding DÉSACTIVÉ (même bug que Fix 2).
                # Les handlers retournent le delta TOTAL chaque année, pas marginal.
                # Ajouter le delta total à recettes_precedentes créait un double-comptage :
                # TVA +7 Md€ compoundait à +77 Md€ en 10 ans au lieu de ~8 Md€.
                # recettes_precedentes reste la base organique (avant mesures).

                fiscal_impulse = delta_revenue - delta_spending
                budget_effort = fiscal_impulse / gdp_nominal
                # Effort INTÉRIEUR (revue adverse de la release E : l'effort net des
                # flux vers un agent non résident) : RETIRÉ au lot 1. Ses deux
                # lecteurs, effets de demande, l'ont été avant lui (terme d'effort
                # de la Phillips, cicatrice d'austérité). Le principe qu'il portait
                # reste tenu là où la demande est modélisée : un flux de
                # MESURES_HORS_DEMANDE_INTERIEURE ne stocke aucune impulsion
                # keynésienne (engine/growth.py, _stocker_impulsions).

                _log_debug(self.debug_logs, f"Y{year_idx}: Effort budgétaire = {budget_effort:.3f}")

                # Impulsion budgétaire de l'année : déjà stockée et appliquée
                # (étape 2 de la boucle, lot 6), levier par levier. L'effort
                # agrégé de l'année ne nourrit plus que la prime de taux
                # ci-dessous et la colonne publiée (lot 1 : ses lecteurs macro
                # sont retirés).

                revenues = revenues_after
                spending = spending_after

                # Taux d'intérêt et déficit
                marginal_rate = self.calculate_interest_rate(debt_ratio, year_idx, budget_effort)
                interests, interest_rate = self.calculate_interest_payment(debt, marginal_rate)
                deficit = revenues - spending - interests
                # Atterrissage (lot E), second temps : l'écart RÉSIDUEL au solde
                # observé (après les réajustements) entre dans le NIVEAU ORGANIQUE
                # des recettes — rebasage persistant, la pratique des
                # prévisionnistes. Ni impulsion ni mesure : il ne passe pas par
                # les multiplicateurs.
                if year in self._journal_atterrissage:
                    ecart = self._atterrir_niveau(year, 'deficit', deficit, gdp_nominal,
                                                  'residuel_md_eur', "écart de solde")
                    if ecart is not None:
                        revenues = revenues + ecart
                        self.recettes_precedentes += ecart
                        deficit = self._cadre.cible(year, 'deficit') * gdp_nominal

                # (Chômage : calculé plus haut, étape 3 du bloc REFONTE — avant
                # les flux, pour que la dépense chômage de l'année suive le taux
                # contemporain.)

                # Dette
                nominal_growth = growth + inflation

                # Calcul principal - équation comptable
                debt = debt - deficit  # Déficit négatif = augmentation de dette
                # Borne 0 (v0.6.7) : une dette brute négative serait un stock
                # d'ACTIFS nets, que le modèle ne représente pas (ni intérêts
                # reçus, ni rendement : la courbe de taux n'a pas de plancher).
                # Inatteignable sur l'horizon servi par l'API (10 ans) ; un
                # appel direct sur 50 ans y arrivait (−37,7 % du PIB en 2075).
                if debt < 0:
                    self._corrections.setdefault(
                        ('Dette', 'SORTIE'),
                        f"Dette brute bornée à 0 dès {year} : excédents "
                        f"accumulés, actifs nets non modélisés")
                    debt = 0.0
                # Atterrissage (lot E) : dette observée, par un ajustement
                # stock-flux de l'année (une fois ; le stock le porte ensuite).
                if year in self._journal_atterrissage:
                    if self._atterrir_niveau(year, 'dette', debt, gdp_nominal,
                                             'ajustement_md_eur', "ajustement stock-flux") is not None:
                        debt = self._cadre.cible(year, 'dette') * gdp_nominal

                # Analyse Domar complémentaire (pour logs uniquement)
                if year_idx > 0:
                    debt_ratio = debt / gdp_nominal  # RECALCULER avec la nouvelle dette
                    r_minus_g = interest_rate - nominal_growth

                    # Vérification de cohérence
                    expected_debt_change = -deficit
                    actual_debt_change = debt - self.dette_courante

                    if abs(actual_debt_change - expected_debt_change) > 1:
                        _log_debug(self.debug_logs,
                            f"Y{year_idx}: ⚠️ Incohérence dette: "
                            f"Δ={actual_debt_change:.1f} vs déficit={-deficit:.1f}"
                        )

                    # Alerte soutenabilité
                    if r_minus_g > 0.01 and revenues - spending < 0:
                        _log_debug(self.debug_logs,
                            f"Y{year_idx}: 🚨 Dynamique explosive (r-g={r_minus_g*100:.2f}%)"
                        )

                # Potentiel CONSOMMÉ par l'année (v0.6.10, contre-audit externe
                # V2-02), photographié AVANT `update_potential_growth` : c'est
                # lui que lisent la récurrence ci-dessous ET les colonnes de
                # potentiel publiées. Jusqu'en v0.6.9 la ligne de sortie relisait
                # l'état après la clôture de l'année, donc le potentiel de t+1.
                potentiel_annee = self.potentiel_de_l_annee()

                # MISE À JOUR OUTPUT GAP - CRITIQUE !
                # Référence = croissance potentielle TOTALE, bonus d'offre
                # inclus (v0.6.1, correction I6, même raison que la loi
                # d'Okun) : l'output gap mesure un écart d'activité au
                # potentiel, un choc d'offre déplace les deux termes ensemble
                # et ne doit donc pas l'ouvrir. Lu contre la seule composante
                # tendancielle, il se décalait de ±0,20 pt en permanence et
                # contaminait la courbe de Phillips (inflation) puis le choix
                # du multiplicateur budgétaire.
                # ORDRE PRODUCTEUR → CONSOMMATEURS, sans aucun lag :
                # `update_labour_supply` est le PRODUCTEUR du bonus d'offre de
                # travail, et il tourne en TÊTE de CETTE itération d'année,
                # avant `calculate_growth`. Les trois consommateurs de
                # `croissance_potentielle_totale()` — la croissance, la loi
                # d'Okun (`calculate_unemployment`) et cette récurrence — lisent
                # donc TOUS l'état d'offre de l'année COURANTE. C'est l'objet
                # même de la correction I6 : lu contre un potentiel différent
                # du leur, l'output gap se décalait en permanence de ±0,20 pt.
                # Le seul appel qui vient APRÈS est `update_potential_growth`
                # (ligne suivante), qui clôt l'année : il mute le tendanciel et
                # le bonus d'offre structurelle pour l'année d'après. La
                # récurrence lit donc la photographie `potentiel_annee` (valeur
                # de `croissance_potentielle_totale()` prise juste au-dessus).
                output_gap = self.prochain_output_gap(
                    output_gap, growth, potentiel_annee.total)
                _log_debug(self.debug_logs, f"Y{year_idx}: Nouveau output gap = {output_gap:.3f}")

                # Mise à jour croissance potentielle
                self.update_potential_growth(growth, year_idx)

                # Multiplicateur pour logs (colonne `Multiplicateur`) : effet
                # d'impact des impulsions de l'année par unité d'impulsion
                # BRUTE, signé (> 0 = soutien), Σ(−k·Δ) / Σ|Δ|. Une année sans
                # impulsion garde la valeur de la dernière année qui en a eu.
                du_jour = [(d, k) for (an, *_), (d, k, _p) in self._fiscal_impulses.items()
                           if an == year_idx]
                if du_jour:
                    multiplier = (sum(-k * d for d, k in du_jour)
                                  / sum(abs(d) for d, _ in du_jour))

                # Stockage pour année suivante
                self.inflation_precedente = inflation
                self.dette_courante = debt
                self.pib_nominal = gdp_nominal
                self.pib_reel_base2025 = gdp_real
                self.output_gap_courant = output_gap  # IMPORTANT

            # Calcul Gini centralisé
            # CORRECTION V4.6 : Application CHAQUE année pour capturer phasing/temporalité
            # Évite double-comptage car impacts sont calculés en DELTA, pas en cumulatif
            # Lot 4 (méthode unique ; arbitrage du mainteneur) : la somme des effets
            # émis × GINI_IMPACT_SCALE (1,0 : coefficients physiques et bornés un par
            # un) s'ajoute à la base, et l'indice publié de l'année EST cette valeur :
            # l'effet arrive l'année où la mesure s'applique. La convergence de 35 %
            # par an (v0.4.0) et l'amortissement des seules baisses près du plancher,
            # sans source, sont retirés. Les bornes de sécurité [GINI_SOFT_FLOOR ;
            # GINI_HARD_CEILING] restent le seul garde-fou (avertissement tracé si
            # elles mordent ; aucun programme publié ne les approche).
            if year_idx > 0:  # Pas d'impact pour année base (2025)
                gini_impact = self.calculate_gini_impact(impacts, gdp_nominal)
                # Garde de finitude : un NaN/inf émis par un handler (division
                # numpy par 0.0 → pas d'exception, juste un RuntimeWarning)
                # empoisonnerait gini_cible_cumul pour TOUTES les années
                # restantes puis ressortirait du clip comme une valeur
                # plausible (np.clip(inf)=0.40) — 200 OK, zéro trace.
                if not np.isfinite(gini_impact):
                    raise RuntimeError(
                        f"Y{year_idx}: impact Gini agrégé non fini ({gini_impact!r}) — "
                        f"un handler émet NaN/inf (mesures actives : {sorted(leviers_presents(self.mesures))})"
                    )
                if gini_impact != 0:
                    _log_debug(self.debug_logs, f"Y{year_idx}: Impact Gini brut annuel = {gini_impact:.6f}")
                self.gini_cible_cumul += GINI_IMPACT_SCALE * gini_impact
                gini_cible = self.base_params['gini_base'] + self.gini_cible_cumul
                if gini_cible != self.gini_courant:
                    _log_debug(
                        self.debug_logs,
                        f"Y{year_idx}: Gini {self.gini_courant:.4f} → {gini_cible:.4f}",
                    )
                self.gini_courant = gini_cible
                if not GINI_SOFT_FLOOR <= self.gini_courant <= GINI_HARD_CEILING:
                    self._corrections.setdefault(
                        ('Gini', 'SORTIE'),
                        f"Gini borné à [{GINI_SOFT_FLOOR}, {GINI_HARD_CEILING}] "
                        f"dès {year} (filet ultime du modèle : résultat hors "
                        f"de son domaine de validité)")
                self.gini_courant = np.clip(self.gini_courant, GINI_SOFT_FLOOR, GINI_HARD_CEILING)

            # Indice de pouvoir d'achat RDB-MOTEUR (v0.6.8, engine/rdb.py) : RDB des
            # ménages déflaté par le prix de leur consommation, par unité de
            # consommation, base 100 en 2025 — la définition de l'INSEE. Indice de
            # NIVEAU : l'année t ne lit que les grandeurs de t (PIB nominal,
            # déflateur, euros des mesures par canal ménages). La masse salariale
            # publique de BASE suit le volume tendanciel du statu quo
            # (spending_growth_rates['masse_salariale'] : le rythme hors prix de la
            # ligne « salaires », 0,3 %/an depuis le 22/11/2026, 0,6 % avant) au prix
            # du déflateur : identique en
            # réel pour tous les scénarios, ni la croissance, ni l'écart de
            # production, ni l'indexation passée n'y touchent (arbitrage 2 : seules
            # les mesures de rémunération la déplacent, par leur canal).
            # Remplace « croissance du PIB + Σ coefficients forfaitaires × 0,5
            # après 2026 » de la v0.6.7 (formule et tableau avant/après :
            # METHODOLOGIE § Indice de pouvoir d'achat).
            # Coin de prix OBSERVÉ (v0.6.9) : n'entre QUE dans le prix de la
            # consommation de l'indice ; déflateur, flux et dette n'y voient rien.
            coin_prix = conjoncture.COIN_PRIX_CONSOMMATION.get(year)
            if coin_prix is not None:
                facteur_prix_conjoncture *= 1 + coin_prix
            # Part de la TVA dans le prix du PIB (arbitrage du mainteneur du 23/11/2026) :
            # le prix de la consommation et le revenu privé sont lus hors de cette part
            # (engine/rdb.py) ; la masse salariale publique de base garde le prix du PIB
            # complet, comme la dépense qui la paie (engine/expenditures.py, indexée sur
            # ce même déflateur).
            indice_masse_publique = ((1 + self.spending_growth_rates['masse_salariale']) ** year_idx
                                     * self.deflateur_cumule)
            rdb = rdb_annee(
                impacts, gdp_nominal, pib_nominal_2025, self.deflateur_cumule,
                indice_masse_publique,
                year_idx, facteur_prix_conjoncture=facteur_prix_conjoncture,
                part_tva_prix_pib=self.part_tva_prix_pib)
            # Atterrissage (lot E) : IPC observé par le COIN de prix de la
            # consommation, calculé pour que la variation du prix de la
            # consommation vaille la cible (coin fiscal compris). Il ne touche
            # que l'indice de pouvoir d'achat et la colonne IPC — ni le
            # déflateur, ni les flux, ni la dette.
            if year in self._journal_atterrissage:
                cible_ipc = self._cadre.cible(year, 'ipc')
                j = self._journal_atterrissage[year]
                j['ipc'] = {'deflateur': float(inflation), 'observe': cible_ipc, 'coin': None}
                if cible_ipc is not None:
                    coin_atterrissage = (1 + cible_ipc) * prix_consommation_precedent / rdb.prix - 1
                    if abs(coin_atterrissage) > ECART_ATTERRISSAGE_MAX:
                        raise RuntimeError(
                            f"Atterrissage {year} : coin de prix {coin_atterrissage:+.4f} hors du "
                            f"domaine du mécanisme (±{ECART_ATTERRISSAGE_MAX})")
                    facteur_prix_conjoncture *= 1 + coin_atterrissage
                    j['ipc']['coin'] = coin_atterrissage
                    rdb = rdb_annee(
                        impacts, gdp_nominal, pib_nominal_2025, self.deflateur_cumule,
                        indice_masse_publique,
                        year_idx, facteur_prix_conjoncture=facteur_prix_conjoncture,
                        part_tva_prix_pib=self.part_tva_prix_pib)
            self._rdb_trace[year] = rdb
            # Colonne IPC (v0.7.0) : variation du prix de la consommation des
            # ménages de l'indice (déflateur hors part de la TVA × coin fiscal × coin
            # observé) ;
            # l'année de base, faute de 2024, reprend le déflateur.
            inflation_ipc = (inflation if prix_consommation_precedent is None
                             else rdb.prix / prix_consommation_precedent - 1)
            prix_consommation_precedent = rdb.prix
            # Même garde de finitude que le Gini : un NaN/inf ressortirait de la
            # borne comme une valeur plausible.
            if not np.isfinite(rdb.indice):
                raise RuntimeError(
                    f"Y{year_idx}: indice de pouvoir d'achat non fini ({rdb.indice!r}) — "
                    f"mesures actives : {sorted(leviers_presents(self.mesures))}")
            if year_idx > 0:
                # Borne physique (v0.6.7, PA_VARIATION_ANNUELLE_MAX) sur la
                # variation de l'indice : un RDB rendu négatif ou un prix
                # démultiplié (TVA à 2 000 %) sortent du domaine du modèle. Ne
                # mord sur aucun scénario publié.
                variation_pa, bornee = _borner_variation(
                    rdb.indice / purchasing_power - 1, PA_VARIATION_ANNUELLE_MAX)
                if bornee:
                    self._corrections.setdefault(
                        ('Pouvoir d\'Achat', 'SORTIE'),
                        f"Pouvoir d'achat : variation annuelle bornée à "
                        f"±{PA_VARIATION_ANNUELLE_MAX:.0%} dès {year} "
                        f"(résultat hors du domaine de validité du modèle)")
                purchasing_power *= (1 + variation_pa)
                if rdb.effet_mesures or rdb.coin_indirect:
                    _log_debug(self.debug_logs,
                        f"Y{year}: PA = {purchasing_power:.1f} (RDB {rdb.rdb:.1f} Md€ dont "
                        f"mesures {rdb.effet_mesures:+.1f}, prix ×{rdb.prix:.4f})")

            # Compétitivité des entreprises - Mise à jour MULTIPLICATIVE (comme PA)
            # Sources : OCDE 2024, Banque de France, DG Trésor
            # IMPORTANT : Appliqué CHAQUE ANNÉE pour cumuler impacts RÉCURRENT (éducation, transition)
            # Les impacts ONE-TIME sont émis une fois, en incrément, par _effet_ponctuel() (v0.7.0)
            competitivite_delta = self.calculate_competitivite(impacts, gdp_nominal, year)
            # Même borne physique que le PA (v0.6.7) : l'indice était sans
            # aucune borne, et une variation ≤ −100 points inversait son signe.
            competitivite_delta, bornee = _borner_variation(
                competitivite_delta, COMPETITIVITE_VARIATION_ANNUELLE_MAX)
            if bornee:
                self._corrections.setdefault(
                    ('Competitivite', 'SORTIE'),
                    f"Compétitivité : variation annuelle bornée à "
                    f"±{COMPETITIVITE_VARIATION_ANNUELLE_MAX:.0f} % dès {year} "
                    f"(résultat hors du domaine de validité du modèle)")
            if abs(competitivite_delta) > 0.0001:
                # Conversion points d'indice → pourcentage : 0.795 pts = 0.795% = 0.00795
                competitivite_index *= (1 + competitivite_delta / 100)  # Application multiplicative

                if abs(competitivite_delta) > 0.001:
                    _log_debug(self.debug_logs,
                        f"Y{year}: Compétitivité = {competitivite_index:.2f} (delta {competitivite_delta:+.3f} pts = {competitivite_delta/100:+.2%})")

            # Validation annuelle : bornes de vraisemblance du moteur, rapportées au PIB
            # nominal INTERNE (gdp_nominal), pas au PIB publié (lot 5d : les colonnes
            # publiées le sont au PIB publié, qui porte l'effet prix des rémunérations
            # publiques). Ces alertes ne vont qu'au journal de débogage (validation_log) ;
            # le rapport publié (validate_trajectory, plus bas) lit les ratios publiés.
            year_data = {
                'Recettes/PIB %': revenues / gdp_nominal * 100,
                # Dépenses avec intérêts, comme la colonne publiée — revue 2026-06-10 :
                # le validateur bornait un ratio primaire que personne ne voit (écart
                # 2-3 pts) ; le dénominateur reste le PIB interne (voir ci-dessus).
                'Dépenses/PIB %': (spending + interests) / gdp_nominal * 100,
                'Dette/PIB %': debt / gdp_nominal * 100,
                'Gini': self.gini_courant,
                'Inflation %': inflation * 100,
                'Output_Gap %': output_gap * 100,
                'Taux_Intérêt %': interest_rate * 100
            }

            violations = self.validator.validate_year(year_data)
            if violations:
                validation_log.append(f"An {year}: {', '.join(violations)}")

            # Résultats. Lot 5d : PIB, déflateur et ratios PUBLIÉS portent l'effet prix des
            # rémunérations publiques (au_pib_publie) ; tout le reste, et tout le moteur, garde
            # le PIB interne. Sans rémunération, publié = interne au bit.
            pib_publie, deflateur_publie, inflation_publiee, self._rapport_pib_publie = au_pib_publie(
                gdp_nominal, self.deflateur_cumule, inflation, cout_remunerations,
                self._rapport_pib_publie)
            results_list.append({
                'Année': year,
                'PIB': round(pib_publie, 1),
                'Croissance %': round(growth * 100, 2),
                'Inflation %': round(inflation_publiee * 100, 2),
                # IPC (v0.7.0) : prix de la consommation des ménages (cf. bloc
                # pouvoir d'achat) ; « Inflation % » reste le déflateur du PIB.
                'Inflation IPC %': round(inflation_ipc * 100, 2),
                'Déficit': round(deficit, 1),
                'Déficit/PIB %': round(deficit / pib_publie * 100, 2),
                'Dette': round(debt, 1),
                'Dette/PIB %': round(debt / pib_publie * 100, 2),
                'Chômage %': round(unemployment * 100, 2),
                'Gini': round(self.gini_courant, 3),
                'Pouvoir d\'Achat': round(purchasing_power, 1),
                'Competitivite': round(competitivite_index, 2),
                'Recettes/PIB %': round(revenues / pib_publie * 100, 1),
                'Dépenses/PIB %': round((spending + interests) / pib_publie * 100, 1),  # AVEC intérêts
            })

            results_detailed.append({
                'Année': year,
                'Recettes_Totales': round(revenues, 1),
                'Dépenses_Totales': round(spending, 1),
                'Intérêts_Dette': round(interests, 1),
                'Dépenses_Totales_Avec_Intérêts': round(spending + interests, 1),
                'Taux_Intérêt %': round(interest_rate * 100, 2),
                'Effort_Budgétaire %': round(budget_effort * 100, 2) if year_idx > 0 else 0,
                'Multiplicateur': round(multiplier, 2),
                'PIB_Réel_Base2025': round(gdp_real, 1),
                'Déflateur': round(deflateur_publie, 3),
                'Output_Gap %': round(output_gap * 100, 2),
                # Colonnes de potentiel = valeurs CONSOMMÉES par l'année
                # (photographie `potentiel_annee`, prise avant la clôture
                # d'année — v0.6.10, V2-02), jamais l'état préparé pour t+1.
                # Tendanciel (hystérèse) puis offre STRUCTURELLE (SUPPLY_EFFECTS).
                'Croissance_Potentielle %': round(potentiel_annee.tendanciel * 100, 2),
                'Bonus_Potentiel_Supply %': round(potentiel_annee.offre_structurelle * 100, 3),
                # Canal emploi seniors (v0.6.1) : INCRÉMENT de l'année, exposé
                # séparément de l'offre STRUCTURELLE ci-dessus — sans colonne
                # dédiée, un lecteur ne peut pas décomposer la croissance
                # potentielle totale entre offre de travail et capital public.
                'Bonus_Offre_Travail %': round(potentiel_annee.offre_travail * 100, 3),
                # Somme consommée par la croissance, Okun et l'output gap de
                # l'année : tendanciel + offre structurelle + offre de travail,
                # les trois colonnes ci-dessus. Avec elle,
                # (1 + gap_t) = (1 + gap_{t−1})(1 + g_t)/(1 + g*_t) se
                # reconstruit depuis les seules sorties.
                'Croissance_Potentielle_Totale %': round(potentiel_annee.total * 100, 2),
                # Indice de pouvoir d'achat RDB-moteur (v0.6.8) : RDB nominal des
                # ménages, dont effet direct des mesures, et prix de la
                # consommation (2025 = 1). Décomposition complète : engine/rdb.py.
                'RDB_Ménages_Md€': round(rdb.rdb, 1),
                'RDB_Effet_Mesures_Md€': round(rdb.effet_mesures, 2),
                'Prix_Consommation': round(rdb.prix, 4),
                # Part de la TVA dans le prix du PIB, F (2025 = 1 ; 1,0 exactement sans changement
                # de TVA) : le prix de la consommation lit le déflateur hors de cette part,
                # Déflateur / F, ce qui rend sa formule rejouable depuis les seules sorties publiques
                # (engine/rdb.py ; réfutation du 23/11/2026, constat E4).
                'Part_TVA_Prix_PIB': round(rdb.part_tva_prix_pib, 6),
            })

        # Validation finale
        results_df = pd.DataFrame(results_list)
        trajectory_report = self.validator.validate_trajectory(results_df)

        if validation_log:
            _log_debug(self.debug_logs, "\n" + "="*50)
            _log_debug(self.debug_logs, "ALERTES VALIDATION")
            for alert in validation_log:
                _log_debug(self.debug_logs, f"⚠ {alert}")

        if trajectory_report['warnings']:
            _log_debug(self.debug_logs, "\n" + "="*50)
            _log_debug(self.debug_logs, "AVERTISSEMENTS")
            for warning in trajectory_report['warnings']:
                _log_debug(self.debug_logs, f"⚠ {warning}")

        if trajectory_report['critical']:
            _log_debug(self.debug_logs, "\n" + "="*50)
            _log_debug(self.debug_logs, "ALERTES CRITIQUES")
            for critical in trajectory_report['critical']:
                _log_debug(self.debug_logs, f"🚨 {critical}")

        if trajectory_report['tests']:
            _log_debug(self.debug_logs, "\n" + "="*50)
            _log_debug(self.debug_logs, "TESTS ÉCONOMIQUES")
            for test in trajectory_report['tests']:
                _log_debug(self.debug_logs, f"📊 {test}")

        # Rapport d'entrée/sortie (v0.6.7). `valid` = le résultat se lit TEL
        # QUEL : aucune entrée corrigée (clamp, retrait d'un non-fini), aucun
        # levier en échec, aucune borne de sortie atteinte. Avant : `valid`
        # valait « dette finale < 160 % » (jugement macro, déjà porté par
        # `critical`) — le statu quo sortait `false`, une TVA à 2 000 % `true`.
        # Les avis (bloc vide, plafond 5 % PIB du modèle) informent sans
        # invalider : l'entrée a été lue telle quelle.
        rabot_vivier = self._rabot_vivier_au_rapport(int(results_df['Année'].iloc[-1]))
        # Avis du plafond en mode 'avertissement' (release E, W1) : complété
        # avec toutes les années au-delà du seuil.
        if ('*', 'PLAFOND_10') in self._avis:
            self._avis[('*', 'PLAFOND_10')] = _avis_plafond_total(self._annees_plafond_total)
        if self._filet_croissance:
            self._avis[('*', 'FILET_CROISSANCE')] = _avis_filet_croissance(self._filet_croissance)
        if self._borne_inflation:
            self._avis[('*', 'BORNE_INFLATION')] = _avis_borne_inflation(self._borne_inflation)
        corrections = list(self._corrections.values())
        trajectory_report['valid'] = not corrections
        trajectory_report['warnings'] = (
            [f"Entrée ou sortie corrigée — {texte}" for texte in corrections]
            + [f"Avis — {texte}" for texte in self._avis.values()]
            + trajectory_report['warnings']
        )
        # Écrêtages structurés (v0.7.2) : motif « domaine », chaque paramètre
        # ramené à une borne de PARAM_DOMAINS ou INTENSITE_DOMAINS, dans l'ordre
        # de l'entrée (même information que les corrections « hors du domaine »
        # ci-dessus, qui restent, lisible sans analyser une phrase) ; puis motif
        # « vivier », le rabot du curseur effectifs. Liste vide si rien n'est
        # écrêté.
        trajectory_report['leviers_ecretes'] = (
            list(self._ecretages.values())
            + ([rabot_vivier] if rabot_vivier is not None else []))
        # Corrections lisibles par l'écran (release E, W1, contrat § 4.1 et
        # W5-15) : levier inconnu et exclusions mutuelles, une entrée par règle
        # {regle, leviers_ignores, message} ; toujours présent, vide sans
        # correction. Le message figure aussi dans `warnings` (« Entrée ou
        # sortie corrigée »).
        trajectory_report['corrections'] = [dict(e, leviers_ignores=list(e['leviers_ignores']))
                                            for e in self._corrections_regles.values()]

        # NOUVEAU: Ajouter les impacts détaillés au rapport
        trajectory_report['measure_impacts_by_year'] = measure_impacts_by_year
        # Cadre temporel (v0.7.0) : publié tel quel (l'API le remonte au niveau
        # de la réponse, bloc `cadre`).
        # Plafond de l'impact total (PLAFOND_IMPACT_TOTAL_PIB, inchangé) : il
        # porte sur les écarts AU DÉFAUT DU MOTEUR, pas au droit voté ; avis
        # existant exposé dans le bloc, années comprises.
        # Release E (W1) : mode du plafond, impact maximal mesuré et son année
        # (première année du maximum), publiés si le seuil est dépassé.
        impact_max = None
        if self._annees_plafond_total and self._impact_total_par_annee:
            annee_max = None
            for an in sorted(self._impact_total_par_annee):
                if annee_max is None or self._impact_total_par_annee[an] > self._impact_total_par_annee[annee_max]:
                    annee_max = an
            impact_max = (annee_max, self._impact_total_par_annee[annee_max])
        trajectory_report['cadre'] = self._cadre.rapport(self._journal_atterrissage,
                                                         self._annees_plafond_total,
                                                         impact_max=impact_max,
                                                         filet_croissance=self._filet_croissance)

        return results_df, pd.DataFrame(results_detailed), trajectory_report
