"""Bloc moteur — Croissance (PIB potentiel + multiplicateur keynésien).

Méthodes couvertes :
- ``calculate_growth`` : croissance réelle de l'année. Croissance
  potentielle + écart de chômage, puis multiplicateur
  keynésien à profils temporels différenciés (v0.6.7 : une impulsion par
  levier, par flux et par année où son effort varie, profil du levier
  INVEST/TRANSFERS/TAXES — ``_stocker_impulsions``), clamp [-3,5 % ;
  +2,5 %]. Déterministe (bruit tiré retiré en v0.6.7 ; cicatrice d'austérité et
  éviction retirées au lot 1, voir leurs commentaires dans ``calculate_growth``).
- ``update_potential_growth`` : ajuste la croissance POTENTIELLE
  (hystérèse conjoncturelle + effet d'offre structurel ``SUPPLY_EFFECTS``,
  release E, W6 : contributions sourcées dans constants.py ; lot 2 : recherche
  publique en forme stock logarithmique, sans plafond fixe ; somme des canaux en
  flux saturée vers ±0,20 pt, comme avant).

Constante de classe ``SUPPLY_EFFECTS`` : portée par ce mixin (et non
plus par ``BudgetSimulatorV45``). Elle était délibérément maintenue sur
l'hôte pendant les splits ``DebtMixin`` / ``ExpendituresMixin`` parce
qu'elle « appartient à growth » ; son unique consommateur est
``update_potential_growth`` — elle migre donc ici avec lui. Les autres
constantes de classe utilisées par ``calculate_growth``
(``DECAY_PROFILE_*``, ``INVESTMENT_FLOW_MEASURES``,
``TRANSFER_MEASURES``) restent sur ``BudgetSimulatorV45`` (config
niveau simulateur, résolues via ``self`` par le MRO) — non migrées.

LECTEUR UNIQUE de la croissance potentielle (v0.6.1, correction I6) :
``croissance_potentielle_totale()`` agrège les trois composantes
(tendanciel + offre structurelle + offre de travail). Ses TROIS
consommateurs — ``calculate_growth`` ici, ``calculate_unemployment``
(loi d'Okun, ``engine/unemployment.py``) et la mise à jour de l'output
gap (``engine/orchestrator.py``) — doivent passer par lui. Jusqu'en
v0.6.0 les deux derniers lisaient la composante tendancielle NUE : tout
bonus d'offre était alors lu comme un excès de demande et ouvrait un
écart d'Okun permanent (amplifié ≈15,67× par la convergence NAIRU) et
un output gap permanent. Le contrat est verrouillé en CI par
``tests/test_okun_potentiel_v061.py``, gardes de source incluses.

Paire PRODUCTEUR → CONSOMMATEUR inter-méthodes (invariant load-bearing) :
- ``update_potential_growth`` (appelée APRÈS ``calculate_growth`` dans
  la boucle de ``simulate()``) MUTE ``self.base_params
  ['croissance_potentielle']`` EN PLACE (hystérèse) et réécrit
  ``self._potential_growth_bonus``. ``calculate_growth`` de l'année
  N+1 consomme ces deux valeurs (via
  ``croissance_potentielle_totale()``). Ce sont les SEULS producteurs
  dans la boucle ; ``simulate()`` ne fait que LIRE ``_fiscal_impulses``
  / ``_potential_growth_bonus`` pour le reporting (jamais réécrire).
- Corollaire pour le reporting (v0.6.10, contre-audit externe V2-02) :
  après ``update_potential_growth``, l'état d'offre est celui PRÉPARÉ pour
  N+1. ``simulate()`` photographie donc le potentiel de l'année par
  ``potentiel_de_l_annee()`` AVANT cet appel, et c'est cette photographie
  — pas l'état relu en fin d'itération — qui alimente la récurrence de
  l'output gap et les colonnes de potentiel publiées.
- ``_labour_supply_bonus`` (offre de TRAVAIL) est le troisième terme du
  lecteur unique. Son producteur est ``update_labour_supply``, appelée en
  TÊTE de l'année par ``simulate()`` (et non en fin, comme
  ``update_potential_growth``) : un choc d'offre de travail ne dépend que
  du paramètre de politique et du calendrier légal, il n'entre dans
  aucune boucle de rétroaction qu'il faudrait casser par un lag. Elle
  écrit aussi ``_labour_supply_level``, le NIVEAU de PIB déjà acquis, dont
  le bonus de l'année est l'incrément. Il vit hors du tendanciel à
  dessein — voir la docstring de ``croissance_potentielle_totale``.
- Conséquence non évidente : ``base_params['croissance_potentielle']``
  N'EST PAS immutable — il dérive année après année. L'hôte
  ``_reset_state`` DOIT le restaurer à la valeur utilisateur entre deux
  simulations (il le fait). Ne pas supposer ``base_params`` constant.
- États accumulateurs cross-année mutés par ces méthodes :
  ``_fiscal_impulses`` (dict {(année, levier, flux, sens): (variation,
  k, profil)}) et ``_niveaux_impulsion`` (effort de chaque (levier, flux) au
  budget précédent), ``_supply_years`` /
  ``_supply_bonus_by_key`` (dépréciation progressive de l'offre),
  ``_supply_stock`` / ``_supply_flux`` (canaux en forme stock, lot 2 :
  stock ajouté et écarts de dépense de chaque année).
  Tous initialisés / réinitialisés par l'hôte (``__init__`` /
  ``_reset_state``), hors périmètre du split (non touché).

Catch large du bloc effet d'offre — GARDE DÉFENSIF INERTE (re-analyse
adverse 2026-05-16) : le ``except Exception`` de
``update_potential_growth`` est **inatteignable en run normal**. Preuve :
aucune opération du bloc ne peut lever (``_get_default_values`` =
return dict littéral pur ; ``.get`` sur dict ; ``isinstance`` neutralise
les types tordus avant arithmétique ; depuis la release E (W6) le calcul
est ``pente × delta`` puis ``plafond × tanh(Σ / plafond)`` pour les canaux en
flux, ``ε × log1p(pas / (K + A))`` pour la recherche (lot 2 ; argument
au-dessus de −1 sur tout le domaine du levier), définis pour tout delta du
domaine, jamais d'exception ; depuis v0.6.7
la valeur passe par la porte ``validate_param_domains`` — non finie →
défaut, hors domaine → clampée —, exactement comme côté handler). Exception
connue : un entier hors de la plage des flottants (JSON de 400 chiffres)
lève OverflowError, attrapée et tracée ci-dessous. Le seul autre
vecteur (bloc non-dict dans ``self.mesures`` : ``null`` ou mal formé)
n'est PAS arrêté en amont — ``apply_measures`` saute un bloc null et
absorbe un bloc mal formé dans son ``try`` per-mesure — : il est
neutralisé dans la boucle par ``valeur_brute`` (levier lu comme absent,
l'anomalie d'un bloc mal formé restant signalée par la porte unique,
Sentry FRANCE-BUDGET-Z). Sévérité réelle : LOW / dette défensive,
PAS un silent-failure atteignable. Néanmoins, par conformité à la règle
projet « zéro catch silencieux » et pour qu'un futur refactor qui le
rendrait atteignable ne dégrade pas la croissance potentielle en
silence, le ``except`` émet désormais ``logger.error(exc_info=True)``
(auto-capté Sentry via LoggingIntegration, no-op sans DSN), aligné sur
``apply_measures``. ``_potential_growth_bonus = 0.0`` conservé : le bloc
ne s'exécutant jamais sur input atteignable, golden master byte-identique
(vérifié). Item Phase 2 « catch silencieux » CLÔTURÉ par cette
instrumentation (cf ``docs/REFACTOR_SPLIT_PLAN.md``).

Helpers hôte via MRO : ``self._get_decay_profile()``,
``self._get_default_values()``. Lecture seule : ``self.economic_coeffs``,
``self.multipliers`` (instance ``FiscalMultipliers``), ``self.mesures``.
Sink de logs : ``self.debug_logs`` via ``_log_debug``.
Tous attributs d'instance de ``BudgetSimulatorV45``.
"""
import logging
import math
from typing import Dict, NamedTuple, Tuple

import numpy as np

from .._logging import _log_debug
from .._seniors import offre_seniors_niveau_pib
from ..constants import (
    CAPITAL_RD_PUBLIC_MD_EUR,
    CROISSANCE_FILET_MAX,
    CROISSANCE_FILET_MIN,
    DELAI_EFFET_RD_PUBLIQUE_ANNEES,
    croissance_potentielle_de_l_annee,
    DEPRECIATION_RD_PUBLIQUE,
    ELASTICITE_PIB_CAPITAL_RD_PUBLIC,
    HYSTERESE_POTENTIEL_ECART_BAS,
    HYSTERESE_POTENTIEL_ECART_HAUT,
    HYSTERESE_POTENTIEL_MARGE_BASSE,
    HYSTERESE_POTENTIEL_MARGE_HAUTE,
    OFFRE_PENTE_CAPITAL_PUBLIC,
    OFFRE_PENTE_EDUCATION,
    OFFRE_PENTE_RENOVATION,
    OFFRE_PLAFOND,
    OUTPUT_GAP_RAPPEL,
    REGIME_DEMI_LARGEUR_CROISSANCE,
    HANDLER_FAILED_KEY,
)
from ._regimes import au_dessus, en_dessous
from ._param_domain import ValeurNonNumerique, validate_param_domains, valeur_brute
from .paie_publique import (
    COEFFICIENT_VA_PUBLIQUE,
    PROFIL_VA_PUBLIQUE,
    facteur_cout_employeur,
    part_hors_demande,
    postes_en_volume,
    taux_de_retour,
)
from .prelevements_prestations import retour_du_levier

logger = logging.getLogger(__name__)


class ErreurDuCanalStock(RuntimeError):
    """Erreur du canal en forme stock (recherche publique) : elle remonte hors
    de la garde générale d'``update_potential_growth``. Ce canal tourne chaque
    année, même sans programme, et il est le premier de ``SUPPLY_EFFECTS`` :
    éteinte par la garde, une erreur de programmation y mettrait à zéro tous
    les canaux d'offre de tous les programmes dans une réponse « valide »."""


class PibDeReferenceIndisponible(ErreurDuCanalStock):
    """Le PIB en valeur de référence (programme vide du même mode,
    ``_simuler_le_pib_de_reference``) manque pour une année que lit le stock de
    base du canal recherche : défaut du moteur ou appel hors simulation, jamais
    remplacé par un stock figé."""


class PotentielAnnee(NamedTuple):
    """Croissance potentielle CONSOMMÉE par une année simulée (v0.6.10, V2-02).

    Photographie prise par ``GrowthMixin.potentiel_de_l_annee()`` après les
    trois lecteurs de l'année (croissance, Okun, output gap) et AVANT
    ``update_potential_growth``, qui prépare l'année suivante. Taux annuels
    (0,01 = 1 %). ``total`` est la valeur du lecteur unique
    ``croissance_potentielle_totale()`` — somme des trois composantes,
    dans cet ordre.
    """
    tendanciel: float          # base_params['croissance_potentielle'] (hystérèse)
    offre_structurelle: float  # _potential_growth_bonus (SUPPLY_EFFECTS : recherche hors plafond, canaux en flux ±0,20 pt)
    offre_travail: float       # _labour_supply_bonus (canal emploi seniors)
    total: float               # croissance_potentielle_totale()


def flux_par_levier(impacts: Dict, mesures_nettes: frozenset, *,
                    leviers_de_transfert: frozenset,
                    prestations_non_reclassees: frozenset) -> Dict[Tuple[str, str], float]:
    """Flux budgétaires d'une année, levier par levier, en Md€ signés comme un
    EFFORT : positif = consolidation (hausse de recettes, baisse de dépense),
    négatif = expansion (hausse de dépense, baisse de recettes).

    Convention des impulsions keynésiennes (``_stocker_impulsions`` ; v0.6.10,
    contre-audit externe V2-01, qui l'imposait aussi à la composition de
    l'éviction, retirée au lot 1). Chaque levier compte FLUX PAR FLUX —
    ``(levier, 'recettes')`` = Δrec, ``(levier, 'depenses')`` = −Δdép —, sauf
    les leviers calibrés sur leur effet NET
    (``FiscalMultipliers.MESURES_MULTIPLICATEUR_NET``) : un seul flux
    ``(levier, 'solde')`` = Δrec − Δdép. Un levier en échec porte 0/0
    (``HANDLER_FAILED_KEY``) : flux nuls, comme dans le budget de l'année.

    Part d'investissement productif d'une dépense (release E,
    contre-vérification I2 ; clé ``depenses_investissement`` posée par
    l'orchestrateur, ``INVESTISSEMENT_PRODUCTIF_PARTIEL``) : flux distinct
    ``(levier, 'investissement')`` = −part, le reste de la dépense restant dans
    ``(levier, 'depenses')``. Sans cette clé, rien ne change.

    Rémunération des agents publics à effectifs constants (lot 5b, arbitrage du
    mainteneur du 16/11/2026) : la part de la dépense que le levier émet au canal
    ménages ``remunerations_publiques`` (point d'indice, revalorisation des
    enseignants en place ; coût de l'année, le MÊME montant que celui du pouvoir
    d'achat) forme un flux distinct ``(levier, 'remunerations')`` = −part, pris au
    traitement des transferts ; le reste de la dépense (budget, autres crédits)
    reste dans ``(levier, 'depenses')``, avec sa famille. Sans ce canal, rien ne
    change. Un levier à coefficient propre garde tout dans son solde ; le SMIC n'en
    est plus un depuis le lot SMIC : sa paie publique suit cette règle.

    Règle unique de la paie publique (arbitrages du mainteneur du 17/11/2026,
    ``engine/paie_publique.py``) : ce flux ne porte que la part du montant qui
    devient un revenu des agents, 1 − ``part_hors_demande`` (le salaire net ; la
    part qui revient aux administrations est un retour direct, ajouté aux recettes
    par l'orchestrateur). Les postes en volume (clé d'impact ``emplois_publics``,
    coût employeur des postes d'un service collectif) sortent aussi de la dépense
    du levier : leur salaire net s'ajoute au flux ``(levier, 'remunerations')``
    (1 − ``taux_de_retour``) et leur production forme un flux distinct
    ``(levier, 'va_publique')`` = −coût, au coefficient 1. Quand toute la dépense du
    levier est ainsi reclassée, le résidu d'arrondi de ``(levier, 'depenses')``
    (de l'ordre de 1e-16) est remis à 0 : sans quoi le levier garderait un flux de
    dépense courante vide.

    Prestations en espèces hors des leviers de transfert (lot 5e, même mécanique) :
    la part de la dépense qu'un levier émet au canal ménages ``prestations``
    (pensions, allocations, minima sociaux coupés par le rabot uniforme) forme un
    flux distinct ``(levier, 'prestations')`` = −part, au traitement des transferts,
    si le levier n'est pas déjà un levier de transfert (``leviers_de_transfert``,
    dont tout le flux l'est déjà) ni exclu (``prestations_non_reclassees`` : canal
    qui porte une prestation EN NATURE, en attente d'un arbitrage). Les deux
    ensembles sont OBLIGATOIRES (arguments nommés sans valeur par défaut) : un
    appelant qui les oublierait désactiverait la règle en silence.

    Prélèvements sociaux sur les prestations en espèces (arbitrage du mainteneur du
    18/11/2026, ``engine/prelevements_prestations.py``) : la demande des ménages porte
    sur la prestation NETTE de sa CSG, de sa CRDS et de sa Casa. Le retour τ ×
    prestation (rendu aux recettes de l'année par l'orchestrateur) sort du flux qui
    porte la prestation : ``(levier, 'prestations')`` s'il est reclassé, sinon la
    dépense du levier (levier de transfert) ou son solde (coefficient propre). Sans
    prestation, ou à taux nul, rien ne change.
    """
    flux: Dict[Tuple[str, str], float] = {}
    for m_id, m_impact in impacts.items():
        if not isinstance(m_impact, dict):
            continue
        dep = float(m_impact.get('depenses', 0) or 0)
        rec = float(m_impact.get('recettes', 0) or 0)
        if m_id in mesures_nettes:
            flux[(m_id, 'solde')] = rec - dep
        else:
            flux[(m_id, 'recettes')] = rec
            inv = float(m_impact.get('depenses_investissement', 0) or 0)
            canaux = m_impact.get('menages')
            rem = float((canaux.get('remunerations_publiques', 0) or 0)
                        if isinstance(canaux, dict) else 0)
            presta = (float(canaux.get('prestations', 0) or 0)
                      if (isinstance(canaux, dict)
                          and m_id not in leviers_de_transfert
                          and m_id not in prestations_non_reclassees) else 0.0)
            emplois = postes_en_volume(m_impact)
            if rem or presta or emplois:
                reste = dep - inv - rem - presta - emplois
                if (rem or emplois) and abs(reste) <= 1e-9 * max(1.0, abs(dep)):
                    reste = 0.0   # résidu d'arrondi d'une dépense de paie entièrement reclassée
                flux[(m_id, 'depenses')] = -reste
                if rem or emplois:
                    flux[(m_id, 'remunerations')] = -((1.0 - part_hors_demande(m_id)) * rem
                                                      + (1.0 - taux_de_retour(m_id)) * emplois)
                if emplois:
                    flux[(m_id, 'va_publique')] = -emplois
                if presta:
                    flux[(m_id, 'prestations')] = -presta
                if inv:
                    flux[(m_id, 'investissement')] = -inv
            elif inv:
                flux[(m_id, 'depenses')] = -(dep - inv)
                flux[(m_id, 'investissement')] = -inv
            else:
                flux[(m_id, 'depenses')] = -dep
        retour = retour_du_levier(m_id, m_impact)
        if retour:
            cle = next(c for c in ((m_id, 'prestations'), (m_id, 'depenses'), (m_id, 'solde')) if c in flux)
            flux[cle] += retour   # flux = effort : −prestation devient −(1 − τ) × prestation
    return flux


def niveaux_du_budget(impacts: Dict, pib: float, mesures_nettes: frozenset, *,
                      leviers_de_transfert: frozenset,
                      prestations_non_reclassees: frozenset) -> Dict[Tuple[str, str], float]:
    """Effort de chaque flux d'un budget (``flux_par_levier``), en part du PIB
    nominal ``pib`` de son année : les NIVEAUX dont la variation d'un budget au
    suivant est l'impulsion keynésienne (``_stocker_impulsions``). Les deux
    ensembles de ``flux_par_levier`` (lot 5e) sont obligatoires ici aussi et
    transmis tels quels : source unique, le même appel quel que soit l'appelant
    (budget évalué hors de son effet propre, ou budget précédent)."""
    return {cle: montant / pib for cle, montant in flux_par_levier(
        impacts, mesures_nettes, leviers_de_transfert=leviers_de_transfert,
        prestations_non_reclassees=prestations_non_reclassees).items()}
def cout_employeur_des_remunerations(impacts: Dict) -> float:
    """Coût employeur de l'année (Md€, signé : + pour une hausse) des rémunérations publiques à
    effectifs constants : la somme du canal ménages ``remunerations_publiques`` de TOUS les leviers
    (SOURCE UNIQUE : le canal que lisent l'impulsion du lot 5b et le pouvoir d'achat), la part
    « agents publics » de la hausse du SMIC comprise. L'effet prix est une identité comptable
    (production non marchande évaluée à ses coûts) : il ne dépend pas du coefficient par lequel la
    croissance prend le levier — l'exception du SMIC ne vaut que pour la demande (lot 5b). Lu par
    l'effet prix sur le PIB publié (lot 5d, ``au_pib_publie``). Règle unique de la paie publique
    (``engine/paie_publique.py``) : le canal porte aussi les postes rendus dans un service individuel,
    comptés comme un prix ; la part « agents publics » du SMIC, lue au brut, est portée au coût
    employeur (``facteur_cout_employeur``)."""
    total = 0.0
    for levier, impact in impacts.items():
        canaux = impact.get('menages') if isinstance(impact, dict) else None
        if isinstance(canaux, dict):
            remuneration = float(canaux.get('remunerations_publiques', 0) or 0)
            if remuneration:
                total += facteur_cout_employeur(levier) * remuneration
    return total


def au_pib_publie(pib_interne: float, deflateur_interne: float, inflation_interne: float,
                  cout_remunerations: float, rapport_precedent: float) -> Tuple[float, float, float, float]:
    """Effet prix des rémunérations publiques sur le PIB en valeur PUBLIÉ (lot 5d). La production
    non marchande est évaluée à la somme de ses coûts (SEC 2010 § 10.28) ; une hausse de rémunération à effectifs constants en est un PRIX, pas un
    volume (§ 10.30, § 10.44). Le coût employeur de l'année s'ajoute donc au PIB en valeur publié,
    en niveau, dans les deux sens ; le déflateur publié en est relevé d'autant (PIB publié = PIB
    réel × déflateur publié) et l'inflation publiée du déflateur est sa variation. Rend
    ``(PIB publié, déflateur publié, inflation publiée, rapport PIB publié / PIB interne)``.

    Rien de cela n'entre dans le moteur : PIB nominal, déflateur et inflation internes (recettes,
    indexations, courbe de Phillips, taille des impulsions, prime de taux, pouvoir d'achat, IPC…)
    restent ceux de l'état sans effet prix. Sans rémunération, les quatre valeurs sont identiques
    au bit aux valeurs internes (rapport 1,0 exactement)."""
    pib_publie = pib_interne + cout_remunerations
    rapport = pib_publie / pib_interne
    deflateur_publie = deflateur_interne * rapport
    inflation_publiee = inflation_interne + (1 + inflation_interne) * (rapport / rapport_precedent - 1)
    return pib_publie, deflateur_publie, inflation_publiee, rapport


class GrowthMixin:
    """Bloc moteur — Croissance (PIB potentiel + multiplicateur keynésien)."""

    def _cout_remunerations_annee(self, impacts: Dict) -> float:
        """Coût employeur de l'année des rémunérations publiques à effectifs constants, pour
        l'effet prix sur le PIB publié (lot 5d) : ``cout_employeur_des_remunerations``, source unique."""
        return cout_employeur_des_remunerations(impacts)

    def potentiel_de_l_annee(self) -> PotentielAnnee:
        """Photographie du potentiel de l'année en cours (v0.6.10, V2-02).

        Appelée par ``simulate()`` entre les lecteurs de l'année et
        ``update_potential_growth``. Jusqu'en v0.6.9 la ligne de sortie relisait
        l'état APRÈS cette mise à jour : les colonnes de potentiel publiaient
        celui de l'année suivante (cas du contre-audit, recherche publique à
        20 Md€, 2030 : 1,248 % publié pour 1,048 % consommé), et l'identité de
        l'output gap ne se reconstruisait pas depuis les sorties.
        Lecteur PUR : ne mute rien. Chaque champ est converti en ``float``
        Python (même double, valeur inchangée au bit) : l'état vaut float en
        début de simulation puis ``numpy.float64`` après le ``np.clip`` de la
        clôture d'année, et ``round(·, 2)`` n'arrondit pas un demi-centième
        de la même façon selon le type — une même colonne suivrait deux
        conventions selon l'année.
        """
        return PotentielAnnee(
            tendanciel=float(self.base_params['croissance_potentielle']),
            offre_structurelle=float(self._potential_growth_bonus),
            offre_travail=float(self._labour_supply_bonus),
            total=float(self.croissance_potentielle_totale()),
        )

    def croissance_potentielle_totale(self) -> float:
        """Croissance potentielle TOTALE — lecteur unique de la trajectoire
        d'offre (v0.6.1, correction I6).

        Trois blocs du moteur ont besoin de cette valeur : la croissance
        (point de départ de l'année), la loi d'Okun (référence de l'écart
        conjoncturel) et l'output gap (référence de l'écart d'activité).
        Jusqu'en v0.6.0 seul le premier ajoutait les bonus d'offre, les deux
        autres se contentaient de la composante tendancielle
        ``base_params['croissance_potentielle']`` : tout choc d'OFFRE était
        donc lu par Okun comme un excès de DEMANDE. L'écart ouvert chaque
        année valait ``okun × bonus`` et la convergence NAIRU
        (``u = 0,94·u + 0,06·nairu``) l'accumulait vers un état stationnaire
        ``0,94/0,06 ≈ 15,67`` fois plus grand — soit ±1,10 pt de chômage
        permanent au plafond de bonus ±0,20 pt, plus un output gap permanent
        de ±0,20 pt réinjecté dans la courbe de Phillips et dans le choix du
        multiplicateur budgétaire.

        Un choc d'offre déplace le PIB potentiel : par construction il ne
        crée ni écart d'Okun ni output gap. Les trois lectures passent donc
        par cette méthode, et l'égalité entre elles est verrouillée en CI
        (``tests/test_okun_potentiel_v061.py``).

        Trois composantes, volontairement séparées :

        - ``base_params['croissance_potentielle']`` — tendanciel, MUTÉ en
          place par l'hystérèse de ``update_potential_growth`` puis clippé
          dans ses bornes d'hystérèse (tendanciel de départ −0,4 / +0,1 pt,
          constants.py, HYSTERESE_POTENTIEL_MARGE_*) ;
        - ``_potential_growth_bonus`` — offre STRUCTURELLE (``SUPPLY_EFFECTS``
          : recherche, éducation, transition, rénovation, investissement local) :
          la recherche en forme stock logarithmique, hors plafond (lot 2), plus
          la somme des canaux en flux, plafonnée ±0,20 pt ;
        - ``_labour_supply_bonus`` — offre de TRAVAIL (canal emploi seniors,
          v0.6.1) : INCRÉMENT annuel d'un effet de NIVEAU de PIB, produit par
          ``update_labour_supply``.

        Aucune composante ne lit la dette : le moteur ne modélise pas de lien
        direct entre son niveau et la croissance (limite déclarée, sources dans
        constants.py, « Dette et croissance »).

        Les deux bonus vivent hors du tendanciel À DESSEIN : les reverser
        dans ``base_params['croissance_potentielle']`` les ferait écrêter par
        le clip ET figer par l'hystérèse, alors qu'ils sont transitoires.
        Lecteur PUR : cette méthode ne mute rien.
        """
        return (self.base_params['croissance_potentielle']
                + self._potential_growth_bonus
                + self._labour_supply_bonus)

    def update_labour_supply(self, year: int) -> None:
        """Canal d'offre de travail seniors → croissance potentielle (v0.6.1, I7).

        Une mesure d'âge augmente l'offre de travail, donc le PIB POTENTIEL :
        ``+0,80 pt de NIVEAU de PIB par année d'AOD`` à long terme (consensus
        des trois équipes du COR, séance du 26/03/2026 : « 0,7 à 0,9 point »,
        « 210 000 à 240 000 emplois »). Sources, profils et choix assumés :
        ``constants.py``, section « CANAL EMPLOI SENIORS ».

        NIVEAU ≠ TAUX — c'est tout l'objet de cette méthode. La table décrit
        un NIVEAU de PIB ; ``calculate_growth`` consomme un TAUX. Le bonus de
        l'année est donc l'INCRÉMENT du niveau : la somme des incréments
        reconstitue exactement le niveau visé, et l'incrément maximal vaut
        +0,12 pt de croissance une seule année (Y5). La v0.6.0 ajoutait
        « +0,8 pt » au taux CHAQUE année — ~+8 % de PIB en dix ans, quatorze
        fois l'effet publié : c'est l'une des deux raisons de son retrait.

        Le niveau se recalcule à chaque année à partir de l'écart d'âge de
        l'ANNÉE (la référence légale monte jusqu'en 2032) : un incrément
        NÉGATIF est donc normal et voulu quand l'avance d'un programme sur le
        droit en vigueur se réduit.

        Appelée en TÊTE de l'année simulée (``simulate()``), à la différence
        de ``update_potential_growth`` qui la clôt. Un choc d'offre de travail
        ne dépend QUE du paramètre de politique et du calendrier légal : il
        n'entre pas dans la circularité mesures → macro → flux → mesures que
        l'impulsion budgétaire résout par son évaluation hors effet propre
        (lot 6), et le retarder décalerait d'un an tout le profil publié.
        """
        # Horloge du levier des retraites (v0.7.0, lot C) : le choc d'âge d'un
        # programme s'ouvre au plus tôt à son annee_debut.
        niveau = offre_seniors_niveau_pib(self.mesures, year, self._origine('retraites'))
        self._labour_supply_bonus = niveau - self._labour_supply_level
        self._labour_supply_level = niveau

        if abs(self._labour_supply_bonus) > 0.00001:
            _log_debug(self.debug_logs,
                f"Y{year}: Offre de travail seniors = {self._labour_supply_bonus*100:+.3f}% "
                f"(niveau cumule {niveau*100:+.3f}% de PIB)")

    def _stocker_impulsions(self, year: int, eco_state: Dict, niveaux: Dict = None) -> None:
        """Impulsions budgétaires de l'année, levier par levier (v0.6.7, audit
        10/2026, bloc A constats 1 et 2).

        Une impulsion est la VARIATION de l'effort d'un levier entre deux
        budgets successifs, en % du PIB nominal de son année — la définition
        usuelle de l'impulsion budgétaire (variation du solde, FMI/CE). Les
        ``niveaux`` sont ceux du budget de l'ANNÉE : ``simulate()`` les évalue
        hors de l'effet propre de ce budget (orchestrateur, « calendrier de
        l'impulsion ») et l'impulsion agit dès son année, âge 0 du profil. Ils
        sont comparés au niveau mémorisé l'appel précédent
        (``_niveaux_impulsion``). Sans ``niveaux`` (appel direct, bancs
        unitaires) : budget tenu dans ``_last_impacts`` au PIB ``pib_nominal``.
        Convention de signe : effort > 0 =
        consolidation, donc effet sur la croissance = −k × impulsion, k ≥ 0.

        Ce que cela remplace (v0.6.6, deux erreurs de calcul) :
        - une impulsion n'était stockée qu'au changement du hash de
          ``self.mesures``, constant pendant une simulation : UNE impulsion par
          scénario, égale au NIVEAU de la première année ; la montée en charge
          (fraude : 0,10 → 0,47 % du PIB) n'était jamais multipliée ;
        - un seul multiplicateur par scénario, moyenne des multiplicateurs
          SIGNÉS pondérée par l'effort BRUT puis appliquée à l'effort NET : un
          programme équilibré n'avait aucun effet keynésien et une consolidation
          nette pouvait être comptée comme une relance.

        Granularité : chaque levier est multiplié FLUX PAR FLUX (recettes au
        canal fiscal, dépenses au canal investissement ou transferts/générique,
        rémunérations publiques à effectifs constants au traitement des
        transferts depuis le lot 5b ; production des postes en volume au
        coefficient 1, hors de la table des multiplicateurs, depuis la règle
        unique de la paie publique),
        sans quoi la même compensation se reproduirait à l'intérieur d'un levier
        à deux flux. Exception : les leviers dont le coefficient est calibré sur
        l'effet NET (``FiscalMultipliers.MESURES_MULTIPLICATEUR_NET``) sont
        multipliés sur leur solde. Décomposition : ``flux_par_levier``.
        Profil : celui du levier
        (``_get_decay_profile``), pour ses deux flux.

        Sens (consolidation / expansion) : celui du NIVEAU du flux par rapport
        au statu quo, pas celui de la variation. Retirer une hausse d'impôts
        porte donc le multiplicateur d'une hausse : la somme des effets
        d'IMPULSION d'une mesure retirée revient exactement à zéro, et ce cumul
        ne dépend que du niveau atteint, pas du chemin (même état macro). Ce
        n'est PAS le niveau du PIB : le rappel vers le potentiel (calculate_growth,
        OUTPUT_GAP_RAPPEL) « rembourse » pendant la mesure l'écart qu'elle ouvre,
        si bien qu'au retrait le PIB passe SOUS la référence avant d'y revenir
        lentement. Mesuré (lot 3b) : +1 % du PIB de transferts pendant 4 ans →
        +0,8 % de PIB au pic, puis −0,46 % en 2033-2034 et −0,35 % en 2039, dont
        ≈ 0,2 pt d'une traînée de la dette accumulée que le moteur n'a plus
        (−0,15 % sans elle). Un flux qui change de signe
        dans l'année est scindé en zéro.

        Aucun plafond sur la taille : la littérature qui calibre ces
        coefficients estime des effets linéaires dans la taille de l'ajustement
        (Guajardo, Leigh & Pescatori 2014 ; FMI, WEO oct. 2010 ch. 3) et
        Blanchard & Leigh (2013) trouvent des effets PLUS forts, jamais plus
        faibles, pour les grandes consolidations. L'ancien plafond (niveau
        d'effort ≤ 2 % du PIB) tronquait le coût — ou le gain — des seuls
        programmes les plus brutaux. La croissance n'est plus écrêtée (le
        domaine [−3,5 % ; +2,5 %] ne fait plus qu'un avis) ; l'effet est une
        convolution finie (6 ans) des impulsions, borné par
        k_max × 1,3 × Σ|impulsions récentes| (1,3 : branche de la borne zéro
        des taux, inerte).
        """
        if niveaux is None:
            niveaux = niveaux_du_budget(self._last_impacts, self.pib_nominal,
                                        self.multipliers.MESURES_MULTIPLICATEUR_NET,
                                        leviers_de_transfert=self.TRANSFER_MEASURES,
                                        prestations_non_reclassees=self.PRESTATIONS_NON_RECLASSEES)

        compositions = {
            'recettes': {'depenses': 0.0, 'recettes': 1.0, 'investissement': 0.0},
            'solde': {'depenses': 0.0, 'recettes': 1.0, 'investissement': 0.0},
        }
        for cle in sorted(set(niveaux) | set(self._niveaux_impulsion)):
            m_id, canal = cle
            # Release E (socle) : flux vers un agent non résident — aucun effet
            # sur la demande intérieure, donc aucune impulsion (k nul).
            if m_id in self.MESURES_HORS_DEMANDE_INTERIEURE:
                continue
            avant = self._niveaux_impulsion.get(cle, 0.0)
            apres = niveaux.get(cle, 0.0)
            troncons = [(avant, 0.0), (0.0, apres)] if avant * apres < 0 else [(avant, apres)]
            for debut, fin in troncons:
                delta = fin - debut
                if delta == 0.0:
                    continue
                sens = 'consolidation' if debut + fin > 0 else 'expansion'
                if canal == 'va_publique':
                    # Production des postes en volume (règle unique de la paie publique,
                    # engine/paie_publique.py) : identité comptable, coefficient 1 sans
                    # multiplicateur ni facteur conjoncturel, saut de niveau l'année du
                    # changement d'effectif ; l'éviction passe par le rappel vers le potentiel.
                    self._fiscal_impulses[(year, m_id, canal, sens)] = (
                        delta, COEFFICIENT_VA_PUBLIQUE, PROFIL_VA_PUBLIQUE)
                    continue
                profil = self._get_decay_profile(m_id)
                if canal == 'depenses':
                    # 'transferts' (v0.6.7, lot 3b) : une COUPE de transfert prend le
                    # multiplicateur des transferts, comme la hausse (convention du
                    # mainteneur : même instrument, même coefficient) — cf.
                    # FiscalMultipliers.get_multiplier.
                    # Sans investissement ni transfert, c'est de la dépense courante :
                    # même coefficient en hausse et en baisse (lot 5).
                    composition = {'depenses': 1.0, 'recettes': 0.0,
                                   'investissement': 1.0 if m_id in self.INVESTMENT_CORE_MEASURES else 0.0,
                                   'transferts': 1.0 if m_id in self.TRANSFER_MEASURES else 0.0}
                elif canal == 'investissement':
                    # Part d'investissement productif d'une dépense (release E,
                    # contre-vérification I2) : classe et persistance de
                    # l'investissement productif de l'État.
                    composition = {'depenses': 1.0, 'recettes': 0.0, 'investissement': 1.0,
                                   'transferts': 0.0}
                    profil = self.DECAY_PROFILE_INVEST
                elif canal in ('remunerations', 'prestations'):
                    # Rémunération des agents publics à effectifs constants (lot 5b,
                    # arbitrage du mainteneur) : un revenu versé aux agents, au
                    # traitement des transferts — coefficient et profil —, dans les
                    # deux sens. Comptabilité nationale : un effet prix, pas volume
                    # (SEC 2010 § 10.44, § 11.35-11.37) ; Mésange 2017 le fait jouer
                    # comme les prestations en espèces. Niveau encadré par QUEST
                    # 2010 et e-mod.fr 2017 ; limite : ces sources décrivent un
                    # effet différé, le profil des transferts ne l'est pas (profil
                    # par analogie, METHODOLOGIE, encadré du lot 5b).
                    # Prestations en espèces émises par un levier qui n'est pas de
                    # transfert (lot 5e : pensions, allocations et minima coupés par
                    # le rabot uniforme) : des transferts au sens du SEC (D.62), le
                    # même traitement que les leviers de transfert du moteur.
                    composition = {'depenses': 1.0, 'recettes': 0.0, 'investissement': 0.0,
                                   'transferts': 1.0}
                    profil = self.DECAY_PROFILE_TRANSFERS
                else:
                    composition = compositions[canal]
                    # Recette d'un levier de transfert prise comme un impôt (lot
                    # SMIC) : profil des impôts, comme son coefficient.
                    if canal == 'recettes' and m_id in self.RECETTES_AU_PROFIL_DES_IMPOTS:
                        profil = self.DECAY_PROFILE_TAXES
                # La matrice porte le signe de l'effet (négatif en
                # consolidation) ; ici le signe vient de l'impulsion, la
                # matrice n'en donne que l'amplitude.
                k = abs(self.multipliers.get_multiplier(sens, composition, eco_state, year, m_id))
                self._fiscal_impulses[(year, m_id, canal, sens)] = (delta, k, profil)
                if abs(delta) > 0.0005:
                    _log_debug(self.debug_logs,
                        f"Y{year}: [IMPULSION] {m_id}/{canal} {sens} "
                        f"{delta*100:+.3f}% PIB, k={k:.2f}")
        self._niveaux_impulsion = niveaux

    def calculate_growth(self, year: int, economic_state: Dict) -> float:
        output_gap = economic_state['output_gap']
        unemployment_gap = economic_state['unemployment_gap']
        # La dette n'est lue que par les multiplicateurs des impulsions
        # (eco_state ci-dessous) : aucun lien direct entre son niveau et la
        # croissance (limite déclarée, constants.py, « Dette et croissance »).
        debt_ratio = economic_state['debt_ratio']
        # Lues, jamais utilisées plus bas (relevé du 26/11/2026) : sans effet sur le calcul.
        unemployment = economic_state.get('unemployment', 0.076)
        deficit_ratio = economic_state.get('deficit_ratio', -0.054)

        croissance = self.croissance_potentielle_totale()
        croissance += self.economic_coeffs['chomage_gap_weight'] * unemployment_gap

        # Rappel vers le potentiel (v0.6.7, B3) : avec un output gap en NIVEAU,
        # rien ne ramenait le PIB vers son potentiel — un choc de demande restait
        # un écart permanent. La croissance de l'année corrige une fraction
        # OUTPUT_GAP_RAPPEL de l'écart de fin d'année précédente : persistance
        # 1 − λ = 0,8 par an, la forme des modèles semi-structurels du FMI
        # (cf. constants.py). Vitesse de croisière = potentiel ; écart → rappel.
        rappel = -OUTPUT_GAP_RAPPEL * output_gap
        croissance += rappel
        if abs(rappel) > 0.0005:
            _log_debug(self.debug_logs, f"Y{year}: Rappel vers le potentiel {rappel*100:+.2f}% (gap {output_gap*100:+.2f}%)")

        # === MULTIPLICATEUR KEYNÉSIEN — IMPULSIONS PAR LEVIER (v0.6.7) ===
        # effet(t) = Σ_levier Σ_âge −k × impulsion(t − âge) × profil(âge), où
        # l'impulsion est la VARIATION annuelle de l'effort du levier (en % du
        # PIB) : cf. `_stocker_impulsions`. Profils de décroissance par levier :
        # - INVEST : pic en Y2, persistance longue (Bom & Ligthart 2014, FMI 2020)
        # - TRANSFERS : front-loaded, decay rapide (Ramey 2019, FMI 2014)
        # - TAXES : profil intermédiaire (Blanchard & Leigh 2013)
        # Sommes normalisées <= 2.0
        eco_state = {
            'output_gap': output_gap,
            'debt_ratio': debt_ratio,
            'unemployment_gap': unemployment_gap,
            'interest_rate': economic_state.get('interest_rate', 0.023)
        }
        # Niveaux du budget de l'année (posés par simulate(), cf.
        # _stocker_impulsions) ; absents en appel direct.
        self._stocker_impulsions(year, eco_state, economic_state.get('niveaux_impulsion'))

        # Résidus de TOUTES les impulsions passées, sans condition sur l'effort
        # courant : jusqu'en v0.6.6 cette somme vivait sous `abs(effort) >
        # 0,001` et s'arrêtait net l'année où l'effort repassait sous 0,1 % du
        # PIB (taxe superprofits : −0,07 pt prévu en 2030, 0 servi).
        total_multiplier_effect = 0.0
        for (impulse_year, _m, _canal, _sens), (delta, k, profil) in self._fiscal_impulses.items():
            age = year - impulse_year
            if 0 <= age < len(profil):
                total_multiplier_effect -= k * delta * profil[age]
        croissance += total_multiplier_effect

        if total_multiplier_effect != 0:
            _log_debug(self.debug_logs,
                f"Y{year}: Effet multiplicateur total = {total_multiplier_effect*100:.3f}% "
                f"({len(self._fiscal_impulses)} impulsion(s) stockées)")

        # EFFET CONFIANCE « Alesina » : SUPPRIMÉ en v0.6.0 (audit 08/2026).
        # L'austérité expansionniste est réfutée sur échantillon corrigé (FMI
        # WEO oct. 2010 ch. 3 : « the opposite is true » ; Guajardo, Leigh &
        # Pescatori 2014 ; Jordà & Taylor 2016) ; la position finale de l'école
        # Alesina (AFG 2019) ne défend que la composition — dont l'atténuation
        # ÷1,10 des coupes (simulator.py) est RETIRÉE à son tour en v0.6.7 :
        # absorbée par la calibration sur l'effectif, et contredite par la table
        # par famille (METHODOLOGIE § Multiplicateurs). Le canal
        # confiance mesurable vit sur la prime de taux (engine/debt.py) :
        # consolidation → prime plus basse → charge d'intérêts plus faible.
        # Ne PAS réintroduire de bonus sur le taux de croissance, même réduit.

        # CICATRICE D'AUSTÉRITÉ : RETIRÉE (lot 1 des corrections d'équations,
        # 15/11/2026). Elle ôtait 0,10 × (effort intérieur − 3 % du PIB),
        # plafonné à 0,3 point par an, aux seules consolidations. Le seuil avait
        # été choisi « pour éviter le piège où l'utilisateur ne peut trouver
        # aucune solution viable » ; les deux sources citées (DeLong & Summers,
        # BPEA 2012 ; Fatás & Summers, NBER WP 22374) décrivent un effet de NIVEAU
        # sur le potentiel, proportionnel à l'impulsion (ΔY^f = ηµΔG chez DeLong
        # & Summers), propre aux économies déprimées à la borne zéro des taux :
        # ni seuil, ni plafond, ni sens unique. Elle doublait les multiplicateurs,
        # calés sur l'effet de niveau à 4 ans mesuré, et contredisait le rappel
        # vers le potentiel pour un seul programme. Une hystérèse symétrique sur
        # l'écart de production serait un autre modèle, à instruire à part. Ne pas
        # réintroduire de pénalité à seuil sur l'effort (garde :
        # tests/test_cicatrice_retiree.py).

        # Stabilisateurs automatiques : les escaliers v0.5.1 (+0,5 pt si
        # chômage > 9 %, +0,1 pt si déficit < −4 %) sont SUPPRIMÉS en v0.6.0.
        # Erreur de nature : un stabilisateur joue sur le SOLDE, pas sur le
        # taux de croissance (FIPECO/Ecalle ; OCDE ECO/WKP(2020)44 ; CE Mourre
        # et al. 2019) — et le second était vrai chaque année en baseline
        # (+0,10 pt/an permanent disparaissant pour qui assainit). Le moteur
        # produit la stabilisation par CONSTRUCTION (élasticité PO 1,0 +
        # dépenses chômage indexées) ; contrat vérifié en CI :
        # SEMI_ELASTICITE_SOLDE_PIB_FRANCE (constants.py) ∈ [0,50 ; 0,60].

        # ÉVICTION (« crowding-out ») : RETIRÉE (lot 1 des corrections
        # d'équations, 15/11/2026 ; arbitrage du mainteneur du 21/10/2026,
        # « option C »). Elle ôtait intensité × effort net de t−1 aux seules
        # EXPANSIONS au-delà de 100 % du PIB de dette, intensité 0,002 (relance
        # 100 % investissement productif) à 0,008 (0 %), coefficients déclarés
        # sans source. La littérature lue (Huidrom et al. 2020, Ilzetzki et al.
        # 2013, Nickel & Tudyka 2014) trouve un multiplicateur plus faible quand la
        # dette est haute, avec des modèles linéaires dans le signe du choc ; aucune
        # étude lue ne réserve l'effet aux relances. Ce qui reste : le facteur
        # ×0,95 des multiplicateurs au-delà de 110 % de dette
        # (FiscalMultipliers.adjustments['high_debt']). Dans tout le domaine
        # publié, la dette lue dépasse ce seuil : le facteur s'applique à tous les
        # appels et il est absorbé par la calibration des coefficients d'impact.
        # Aucune réduction des multiplicateurs liée au niveau de dette n'est donc
        # modélisée dans le domaine publié ; la dette agit par la prime de taux
        # (engine/debt.py), sur aucune croissance. Le facteur reste une
        # marche à 110 %, inerte dans ce domaine : dette de modèle déclarée. La
        # croissance ne lit plus ni l'effort net ni la composition de l'expansion
        # (gardes : tests/test_eviction_retiree.py, dont celle qui rougit le jour
        # où un scénario publié lit une dette sous 110 %).

        # NB v0.6.1 : le « volet emploi seniors » (COR, séance plénière du
        # 26 mars 2026, Document n° 2 — consensus des trois équipes :
        # +0,7-0,9 pt de PIB par année d'AOD) a été implémenté ICI en v0.6.0
        # PUIS RETIRÉ. Il est RÉINTRODUIT en v0.6.1, mais PAS à cet endroit —
        # et les trois défauts qui avaient motivé son retrait sont fermés par
        # construction, pas par un coefficient :
        #  1. écho de chômage divergent : il était routé comme un choc de
        #     DEMANDE. Il passe désormais par la croissance POTENTIELLE
        #     (update_labour_supply → croissance_potentielle_totale), donc
        #     Okun et l'output gap ne le voient pas (correction I6) ;
        #  2. sur-calibrage ~+49 % : « +0,8 pt » était ajouté au TAUX de
        #     croissance chaque année, alors que la source publie un effet de
        #     NIVEAU de PIB. Le moteur ne consomme plus que son incrément ;
        #  3. double comptage des cotisations retraite : le handler retraites
        #     n'a plus AUCUN slot recettes, la ligne naît du seul canal PIB.
        # Ne pas réintroduire de terme seniors dans ce bloc de DEMANDE.

        # Bruit stochastique RETIRÉ (v0.6.7, recalage du corridor) : un tirage
        # N(0 ; 0,3 %) à graine fixe, identique pour tous les scénarios, ne porte
        # aucune information. Avec l'output gap en NIVEAU il devenait un choc de
        # demande persistant (+0,6 % de PIB en 2029) qui sortait à lui seul le
        # scénario de référence du corridor de la mission (dette 2029 −2,26 pt ;
        # sans lui −0,39). Ne pas réintroduire : une incertitude se publie en
        # variante, pas en tirage caché dans la trajectoire centrale.
        # Domaine de validité des multiplicateurs linéaires [CROISSANCE_FILET_MIN ;
        # CROISSANCE_FILET_MAX] : plus d'écrêtage (arbitrage du mainteneur du
        # 16/11/2026 ; aucune source ne le fondait). Une croissance hors du
        # domaine est publiée telle qu'elle est calculée et consignée, année et
        # valeur (retenue = calculée), pour l'avis du rapport, qui la signale.
        if (not CROISSANCE_FILET_MIN <= croissance <= CROISSANCE_FILET_MAX
                and hasattr(self, '_filet_croissance')):
            self._filet_croissance.append(
                (self.annee_base + year, float(croissance), float(croissance)))
        if croissance < -0.025:
            _log_debug(self.debug_logs, f"Y{year}: Récession profonde")
        elif croissance > 0.024:
            _log_debug(self.debug_logs, f"Y{year}: Surchauffe")

        return croissance

    # Effet d'offre structurel — constante de classe (pas réallouée chaque appel).
    # Release E (W6, « échelle ») : `pente` = bonus de croissance potentielle
    # (en taux) par Md€/an d'écart au défaut, source unique constants.py, bloc
    # « RELEASE E — W6 » (ELASTICITE_*, CAPITAL_*, OFFRE_PENTE_*) : capital
    # public (Bom & Ligthart 2014 ; INSEE 2025 ; FMI 2015), R&D publique
    # (Fieldhouse & Mertens 2024 ; INSEE 2025), rénovation (ThreeME, Trésor-Éco
    # 394 : 0), éducation (convention, délai hors horizon).
    # Délais et dépréciations des canaux de capital public, de rénovation et
    # d'éducation : inchangés depuis la v3.1 (FMI 2015/2020, OCDE/IEA 2014,
    # Hanushek & Woessmann 2010 — non ré-audités).
    # Recherche publique en forme STOCK (lot 2, arbitrage du mainteneur du
    # 15/11/2026) : ``'forme': 'stock'``, voir ``_contribution_du_stock``. Stock
    # de base de 2025 CAPITAL_RD_PUBLIC_MD_EUR (il suit ensuite le PIB en valeur,
    # ``_stock_de_base_du_canal``) et dépréciation DEPRECIATION_RD_PUBLIQUE : les
    # deux de l'Insee (comptes de patrimoine 2025, constants.py). ``delay`` y
    # est le décalage, en années, réel, entre la dépense et son entrée au stock :
    # le délai de 6,5 ans entre la dépense et la productivité
    # (DELAI_EFFET_RD_PUBLIQUE_ANNEES), moins un an, car le stock de fin d'année
    # t sert la productivité de t + 1 (le bonus posé en fin d'année est consommé
    # l'année suivante) ; décalage non entier : _entree_au_stock.
    # Le canal lit l'écart du curseur ``recherche_publique.budget`` à sa valeur
    # par défaut (10), jamais la dépense de base : la loi n° 2020-1674 de
    # programmation de la recherche, trajectoire votée de la ligne
    # d'investissement (data/trajectoires_votees.json), entre dans la dépense
    # seulement (arbitrage du mainteneur du 23/11/2026). Raison : le stock de
    # base suit le PIB en valeur du budget voté, c'est-à-dire qu'il suppose
    # une recherche publique de référence qui grandit comme ce PIB ; la loi
    # est ce qui la fait grandir. La compter aussi au stock ajouté compterait
    # deux fois la même croissance et donnerait un effet d'offre au budget
    # voté lui-même. Le curseur se lit donc en écart au voté : 10 = suivre la
    # trajectoire votée ; chaque Md€ au-dessus s'y ajoute et entre au stock
    # (tests/test_loi_programmation_recherche.py).
    # Investissement des collectivités (revue adverse de la release E) : capital
    # public comme l'investissement de l'État, même pente, délai et
    # dépréciation ; canal distinct (un paramètre n'alimente qu'un canal), dont
    # la contribution s'ajoute avant la saturation commune.
    SUPPLY_EFFECTS = {
        'recherche_publique':    {'forme': 'stock', 'elasticite': ELASTICITE_PIB_CAPITAL_RD_PUBLIC, 'stock': CAPITAL_RD_PUBLIC_MD_EUR, 'delay': DELAI_EFFET_RD_PUBLIQUE_ANNEES - 1, 'deprec': DEPRECIATION_RD_PUBLIQUE, 'param': 'budget', 'measure_id': 'recherche_publique'},
        'transition_invest':     {'pente': OFFRE_PENTE_CAPITAL_PUBLIC,  'delay': 3,  'deprec': 0.05, 'param': 'investissement',  'measure_id': 'transition_ecologique'},
        'transition_renovation': {'pente': OFFRE_PENTE_RENOVATION,      'delay': 2,  'deprec': 0.03, 'param': 'renovation',      'measure_id': 'transition_ecologique'},
        'education':             {'pente': OFFRE_PENTE_EDUCATION,       'delay': 15, 'deprec': 0.05, 'param': 'budget',          'measure_id': 'education'},
        'collectivites_invest':  {'pente': OFFRE_PENTE_CAPITAL_PUBLIC,  'delay': 3,  'deprec': 0.05, 'param': 'investissement',  'measure_id': 'collectivites'},
    }

    def _pib_de_reference(self) -> Dict[int, float]:
        """PIB nominal de référence de la simulation en cours, {année : Md€} :
        celui du programme vide du même mode (``_simuler_le_pib_de_reference``,
        simulator.py), calculé à la première lecture et gardé jusqu'au
        ``simulate()`` suivant. Toute erreur pendant la construction ou la
        simulation de la référence devient ``PibDeReferenceIndisponible``, qui
        remonte hors de la garde générale d'``update_potential_growth`` : éteinte
        par elle, elle laisserait des effets d'offre faux dans une réponse
        « valide »."""
        if getattr(self, '_pib_reference', None) is None:
            try:
                self._pib_reference = self._simuler_le_pib_de_reference()
            except PibDeReferenceIndisponible:
                raise
            except Exception as e:
                raise PibDeReferenceIndisponible(
                    f"PIB en valeur de référence indisponible : sa construction a échoué ({e!r})") from e
        return self._pib_reference

    def _stock_de_base_du_canal(self, cfg: Dict, annee: int) -> float:
        """Stock de base d'un canal en forme stock à la fin de l'année civile
        ``annee`` : ``K_t = K_2025 × PIB_ref_t / PIB_2025`` (K_2025 =
        ``cfg['stock']``). Le stock net de R&D des APU est une part stable du PIB
        (4,42 à 4,55 % chaque année de 2010 à 2025 hors 2020-2021 : Eurostat,
        nama_10_nfa_bs, S13, N1171N, et nama_10_gdp ; arbitrage du mainteneur du
        23/11/2026) : figé à sa valeur de 2025, il ferait rapporter à chaque euro
        de stock ajouté de plus en plus à mesure que le PIB grandit.

        Série lue : le PIB nominal INTERNE de RÉFÉRENCE, celui du programme vide
        du même mode (``_pib_de_reference`` ; en mode cadre, le budget voté),
        rapporté au PIB de 2025 du moteur (``base_params['pib_base']``). Le même
        pour tous les programmes : la même dépense de recherche rapporte la même
        chose quel que soit le reste du programme ; lu sur le PIB du programme,
        un euro de recherche rapporterait moins dans un programme qui relève le
        PIB en valeur par ses autres leviers. PIB interne : celui de tous les
        ratios que lit le moteur ; le PIB publié (effet prix des rémunérations
        publiques en plus) n'est calculé qu'à l'écriture des sorties. Année
        absente de la référence : ``PibDeReferenceIndisponible``.

        Limite : la ligne d'investissement de la dépense de base, qui porte la
        recherche immobilisée des administrations, suit les prix seuls
        (``depense/rythmes.py``, ``'investissements'``, rythme 0,0 ;
        ``depense/lignes.py``), plus, jusqu'en 2030, les hausses de la loi de
        programmation de la recherche (``data/trajectoires_votees.json``,
        volume stable ensuite), quand ce stock de base suit le PIB en valeur :
        les deux ne grandissent pas au même rythme."""
        if annee == self.annee_base:
            return cfg['stock']
        reference = self._pib_de_reference()
        pib = reference.get(annee)
        if pib is None:
            raise PibDeReferenceIndisponible(
                f"PIB en valeur de référence de l'année {annee} absent (années connues : "
                f"{sorted(reference)}) — stock de base du canal {cfg.get('measure_id')}")
        return cfg['stock'] * pib / self.base_params['pib_base']

    @staticmethod
    def _entree_au_stock(flux: list, decalage: float) -> float:
        """Dépense qui entre au stock cette année, ``decalage`` années (réel ≥ 0)
        après avoir été dépensée ; ``flux`` : écarts de dépense de chaque année
        simulée, le dernier pour l'année en cours. Décalage non entier : partage
        linéaire entre les deux années entières qui l'encadrent,
        ``(1 − f) × Δ_{t−n} + f × Δ_{t−n−1}``, n = ⌊décalage⌋, f = décalage − n
        (5,5 ans : moitié de la dépense 5 ans après, moitié 6 ans après) ;
        entier : ``Δ_{t−n}`` exactement. Avant la première année simulée, aucune
        dépense."""
        n = math.floor(decalage)
        f = decalage - n

        def depense(retard: int) -> float:
            return flux[-1 - retard] if len(flux) > retard else 0.0

        return depense(n) if f == 0 else (1 - f) * depense(n) + f * depense(n + 1)

    def _contribution_du_stock(self, key: str, cfg: Dict, delta: float, annee: int) -> float:
        """Contribution d'un canal en forme STOCK (lot 2 ; recherche publique),
        à la clôture de l'année civile ``annee``.

        Inventaire permanent de l'écart de dépense au défaut, en Md€ :
        ``A_t = (1 − δ) × A_{t−1} + entrée_t``, entrée_t la dépense de L ans plus
        tôt (L = ``cfg['delay']``, réel : ``_entree_au_stock`` ; recherche :
        6,5 − 1 = 5,5, soit 0,5 × Δ_{t−5} + 0,5 × Δ_{t−6}, la productivité suivant
        la dépense de 6,5 ans, constants.py, DELAI_EFFET_RD_PUBLIQUE_ANNEES ; A = 0
        avant le programme), puis contribution à la croissance potentielle de
        l'année suivante ``ε × [ln(1 + A_t / K_t) − ln(1 + A_{t−1} / K_{t−1})]``
        (ε = ``cfg['elasticite']``, K_t le stock de base de l'année, qui suit le
        PIB en valeur de référence : ``_stock_de_base_du_canal``) : la
        productivité suit le STOCK, à élasticité constante
        (lot 2, arbitrage du mainteneur du 16/11/2026 : la forme que la même
        étude donne pour calibrer un modèle, p. PDF 31 ; rendements décroissants
        doux ; une coupe pèse plus qu'une hausse du même montant, d'autant plus
        que le stock ajouté est grand devant le stock de base ; aucun plafond
        fixe). Rendement du moteur ε × PIB_ref_t / K_t, en € de PIB de référence
        par an et par euro de stock entré : ε × PIB_2025 / K_2025 ≈ 1,34 chaque
        année, contre 1,71 dans l'étude. C'est l'équation structurelle de
        Fieldhouse & Mertens (Dallas Fed WP 2305, rév. 11/2024, éq. (6) : Δtfp_t =
        ϕ Δk_t, k_t log du stock de R&D publique), dont le moteur tire
        l'élasticité. Elle relie productivité et stock de la même année ; les
        mêmes auteurs écrivent de cette hypothèse (NBER WP 33780, 2025, p. 15)
        qu'elle est « not necessarily realistic. That said, Appendix Figure E.1 of
        Fieldhouse and Mertens (2024) shows that the Cobb-Douglas functional form
        seems reasonable in this context » : leur annexe E.1 vérifie ce
        calendrier sur données américaines. Le moteur retient le délai central de
        Jones & Summers (NBER WP 27863, 2020) : 6,5 ans entre la dépense et la
        productivité (arbitrage du mainteneur du 23/11/2026). Limite : ce chiffre
        est la moyenne pondérée de toute la R&D américaine (développement 3 ans,
        recherche appliquée 6, recherche fondamentale 20 ; leur note 9), alors que
        la R&D des administrations françaises est pour moitié de la recherche
        fondamentale (SIES, 2022) : un délai plus long serait défendable. Au
        contrat du site, le premier gain de productivité arrive en 2034 ; la dette
        2032 est la même pour tout délai de 6,5 ans ou plus (constants.py :
        citations et mesures). Stock de départ et
        dépréciation de l'Insee (comptes de patrimoine 2025, tableaux 8.204 et
        8.214, ligne R&D des APU) : 133,81 Md€ fin 2025, 26,17 / 130,50 ≈ 20 %/an
        (consommation de capital fixe de 2025 sur le stock d'ouverture).
        Symétrique : une coupe ôte du stock ce
        qu'une hausse y ajoute, au même délai ; une dépense d'une seule année
        donne un gain temporaire, 6 et 7 ans plus tard (6,5 en moyenne), qui
        s'efface ensuite au rythme de la dépréciation."""
        flux = self._supply_flux.setdefault(key, [])
        flux.append(delta)
        entree = self._entree_au_stock(flux, cfg['delay'])
        avant = self._supply_stock.get(key, 0.0)
        apres = (1 - cfg['deprec']) * avant + entree
        self._supply_stock[key] = apres

        def niveau(stock: float, an: int) -> float:
            # ln(1 + A / K) : nul au bit pour un stock ajouté nul, sans lire le PIB
            # (contribution nulle au bit sans programme). 1 + A / K reste positif
            # sur tout le domaine du levier (coupe maximale soutenue : A → −défaut
            # / δ, au-dessus de −K_2025, et K_t suit le PIB en valeur).
            return math.log1p(stock / self._stock_de_base_du_canal(cfg, an)) if stock else 0.0

        return cfg['elasticite'] * (niveau(apres, annee) - niveau(avant, annee - 1))

    def _marche_du_potentiel(self, annee: int) -> float:
        """Écart du tendanciel de la prévision de l'année civile ``annee`` à
        celui de la première année simulée (constants.py,
        croissance_potentielle_de_l_annee) : 0 de 2026 à 2028, −0,2 point dès
        2029. Le tendanciel d'une simulation (le défaut, ou celui
        qu'un appelant a posé) suit ainsi le profil de la prévision."""
        return (croissance_potentielle_de_l_annee(annee)
                - croissance_potentielle_de_l_annee(self.annee_base + 1))

    def update_potential_growth(self, growth: float, year: int):
        """Ajuste la croissance potentielle : hystérèse + effet d'offre structurel.
        Recherche publique en forme stock logarithmique, sans plafond fixe (lot 2,
        ``_contribution_du_stock``) ; autres canaux linéaires dans le flux, leur
        somme saturée vers ±0,20 pt comme avant le lot, dépréciation différenciée
        par type si dépense ramenée au défaut."""

        # --- Hystérèse conjoncturelle ---
        # ×0,997 si croissance < −2 %, ×1,002 si > 2 % (après l'an 3), à
        # transition CONTINUE (v0.6.7, engine/_regimes.py, ±0,5 pt) : c'étaient
        # des marches. Seul im_rabot_2029 effleure la zone négative (+0,01 pt de
        # dette 2035, mesuré au lot 3b).
        # Lue sur la croissance CYCLIQUE (écart au potentiel total, constants.py,
        # HYSTERESE_POTENTIEL_ECART_*) : la croissance d'offre ne se renforce pas
        # elle-même par l'hystérèse.
        ecart_croissance = growth - self.croissance_potentielle_totale()
        w_negative = en_dessous(ecart_croissance, HYSTERESE_POTENTIEL_ECART_BAS, REGIME_DEMI_LARGEUR_CROISSANCE)
        w_rebond = (au_dessus(ecart_croissance, HYSTERESE_POTENTIEL_ECART_HAUT, REGIME_DEMI_LARGEUR_CROISSANCE)
                    if year > 3 else 0.0)
        if w_negative > 0:
            self.base_params['croissance_potentielle'] *= 1 + (0.997 - 1) * w_negative
            _log_debug(self.debug_logs, f"Y{year}: Hystérèse négative (poids {w_negative:.2f})")
        # Bornes RELATIVES au tendanciel de départ décalé du profil de l'année qui
        # se clôt (constants.py, HYSTERESE_POTENTIEL_MARGE_*,
        # croissance_potentielle_de_l_annee).
        annee = self.annee_base + year
        profil_annee = self._marche_du_potentiel(annee)
        plancher = self._pre_simulate_croissance_potentielle + profil_annee - HYSTERESE_POTENTIEL_MARGE_BASSE
        plafond = self._pre_simulate_croissance_potentielle + profil_annee + HYSTERESE_POTENTIEL_MARGE_HAUTE
        if w_rebond > 0 and self.base_params['croissance_potentielle'] < plafond:
            self.base_params['croissance_potentielle'] *= 1 + (1.002 - 1) * w_rebond
            _log_debug(self.debug_logs, f"Y{year}: Rebond potentiel (poids {w_rebond:.2f})")

        # --- Effet d'offre structurel ---
        try:
            defaults = self._get_default_values()

            for key, cfg in self.SUPPLY_EFFECTS.items():
                default_val = defaults.get(cfg['measure_id'], {}).get(cfg['param'], 0)
                # Lecture BRUTE de self.mesures (hors porte unique) : bloc
                # null/mal formé ou clé à None → défaut, delta nul.
                current_val = valeur_brute(self.mesures, cfg['measure_id'],
                                           cfg['param'], default_val)

                if not isinstance(current_val, (int, float)) or not isinstance(default_val, (int, float)):
                    continue
                # v0.6.7 : la valeur passe par la MÊME porte que celle que lit le
                # handler (apply_measures, mode tolérant) — non finie → défaut,
                # hors domaine PARAM_DOMAINS → clampée. Lue brute, un
                # `recherche_publique.budget = inf` retiré côté dépense donnait
                # ici +0,2 pt de croissance potentielle, et un budget hors domaine
                # un effet d'offre que la dépense clampée ne finance pas. En
                # strict, la porte a déjà levé dans apply_measures la même année.
                # Une valeur que la porte REFUSE (booléen sur une quantité,
                # gardes d'entrée du lot 3) fait échouer le levier, compté nul :
                # son effet d'offre est nul aussi, sans éteindre les autres.
                try:
                    propre = validate_param_domains(
                        cfg['measure_id'], {cfg['param']: current_val}, strict=False,
                        warned=getattr(self, '_domain_clamp_warned', None))
                except ValeurNonNumerique:
                    continue
                current_val = propre.get(cfg['param'], default_val)

                delta = current_val - default_val
                # Lot 5c : le canal d'offre de l'investissement partiel d'un levier
                # (collectivites_invest) reçoit aussi la part investie des autres
                # paramètres (dotation aux collectivités), lue par la même porte,
                # comptée depuis le droit en vigueur de l'année (le statu quo ne
                # consomme aucune offre, contrat W6-10) ; aucune en mode historique
                # (références None : ce mode n'applique pas le droit en vigueur).
                if self.INVESTISSEMENT_PRODUCTIF_PARTIEL.get(cfg['measure_id']) == cfg['param']:
                    references = self.references_d_offre_des_parts_investies(
                        cfg['measure_id'], self.annee_base + year)
                    if references is not None:
                        def lire(param, defaut, levier=cfg['measure_id']):
                            valeur = valeur_brute(self.mesures, levier, param, defaut)
                            if not isinstance(valeur, (int, float)) or isinstance(valeur, bool):
                                return defaut
                            return validate_param_domains(
                                levier, {param: valeur}, strict=False,
                                warned=getattr(self, '_domain_clamp_warned', None)).get(param, defaut)
                        delta += self.part_investie_des_autres_parametres(
                            cfg['measure_id'], lire, references)

                # Lot 5c (réfutation m1) : un levier en échec cette année (ni dépense ni
                # impulsion, HANDLER_FAILED_KEY) n'a pas d'effet d'offre non plus — ni
                # son curseur, ni la part investie de ses autres paramètres.
                impact_du_levier = (getattr(self, '_last_impacts', None) or {}).get(cfg['measure_id'])
                if isinstance(impact_du_levier, dict) and impact_du_levier.get(HANDLER_FAILED_KEY):
                    delta = 0.0
                # Lot 5c (réfutation M1) : la part investie des coupes de la ligne
                # « Dotations » par d'autres leviers (rabot uniforme), en mode cadre.
                if (self.INVESTISSEMENT_PRODUCTIF_PARTIEL.get(cfg['measure_id']) == cfg['param']
                        and self.references_d_offre_des_parts_investies(
                            cfg['measure_id'], self.annee_base + year) is not None):
                    delta += self.part_investie_des_coupes_de_dotation()

                if cfg.get('forme') == 'stock':
                    try:
                        contribution = self._contribution_du_stock(key, cfg, delta, self.annee_base + year)
                    except ErreurDuCanalStock:
                        raise
                    except Exception as e:
                        raise ErreurDuCanalStock(
                            f"canal {key}, année {self.annee_base + year} : {e!r}") from e
                    self._supply_bonus_by_key[key] = contribution
                    continue

                # v0.6.0 (audit 08/2026) : effet SYMÉTRIQUE. Une coupe sous le
                # défaut érode la croissance potentielle comme une hausse
                # l'augmente — même délai, même forme, même dépréciation.
                # L'élasticité d'output au capital public porte sur le STOCK,
                # donc joue dans les deux sens par construction (Bom & Ligthart
                # 2014, méta-analyse 578 estimations, élasticité moyenne 0,106 ;
                # FMI WEO oct. 2010 ch. 3 ; Fieldhouse & Mertens 2025 pour la
                # R&D). v0.5.1 ne testait que `delta > 0.1` : les coupes
                # étaient structurellement gratuites côté offre.
                # v0.6.7 (lot 3b) : plus de porte à 0,1 Md€. Le bonus est nul en
                # 0 : la porte ne faisait que le faire naître d'un coup
                # (transition_ecologique à 0,1 Md€ : −0,80 pt de dette 2035 sur
                # « Budget 2026 (voté) »).
                # Release E (W6, échelle) : contribution LINÉAIRE dans le flux
                # annuel, pente × delta (signée), à la place de
                # coeff × log2(1 + |delta|) qui saturait le plafond ±0,20 pt dès
                # |delta| ≈ 1 Md€ — 1 Md€ et 50 Md€ recevaient la même prime
                # d'offre (revue adverse v0.6.11).
                # La dépréciation ci-dessous (retour au défaut) porte sur cette
                # contribution linéaire, la saturation s'appliquant ensuite à la
                # somme : jamais de dépréciation d'un bonus déjà saturé.
                # Les rendements décroissants ne sont plus par canal mais sur la
                # SOMME, par saturation douce vers le plafond (ci-dessous).
                # Sources et dérivation des pentes : constants.py, OFFRE_PENTE_*.
                if delta != 0:
                    years_active = self._supply_years.get(key, 0) + 1
                    self._supply_years[key] = years_active

                    if years_active >= cfg['delay']:
                        self._supply_bonus_by_key[key] = cfg['pente'] * delta
                else:
                    # Dépréciation progressive avec coefficient différencié
                    # (symétrique : l'amplitude décroît quel que soit le signe)
                    prev_bonus = self._supply_bonus_by_key.get(key, 0)
                    if abs(prev_bonus) > 0.00001:
                        self._supply_bonus_by_key[key] = prev_bonus * (1 - cfg['deprec'])
                    else:
                        self._supply_bonus_by_key[key] = 0
                    # Décroître aussi le compteur d'années
                    prev_years = self._supply_years.get(key, 0)
                    if prev_years > 0:
                        self._supply_years[key] = max(0, prev_years - 1)

            # Recherche publique : plus de plafond fixe (lot 2, arbitrage du
            # mainteneur du 16/11/2026). Le plafond ±0,20 pt (OFFRE_PLAFOND,
            # convention de la v3.1) qu'aucune étude lue ne fixe pesait surtout sur
            # le plus gros programme de recherche ; ses rendements décroissants
            # viennent désormais de sa forme logarithmique, et sa contribution
            # s'ajoute hors de toute saturation. Canaux en FLUX (capital public de
            # l'État et des collectivités, rénovation, éducation) : inchangés, leur
            # somme reste saturée en douceur vers ±0,20 pt, plafond × tanh(Σ /
            # plafond). Les retirer du plafond sans leur donner de forme stock
            # rendrait leur effet de niveau illimité (contribution linéaire, sans
            # dépréciation) ; leur forme stock attend une source pour sa
            # dépréciation et son délai : point ouvert, déclaré. Le clip final est
            # un filet contre l'arithmétique flottante, inerte sinon.
            stock = float(sum(v for k, v in self._supply_bonus_by_key.items()
                              if self.SUPPLY_EFFECTS.get(k, {}).get('forme') == 'stock'))
            flux = float(sum(v for k, v in self._supply_bonus_by_key.items()
                             if self.SUPPLY_EFFECTS.get(k, {}).get('forme') != 'stock'))
            self._potential_growth_bonus = stock + float(np.clip(
                OFFRE_PLAFOND * np.tanh(flux / OFFRE_PLAFOND), -OFFRE_PLAFOND, OFFRE_PLAFOND))

            if abs(self._potential_growth_bonus) > 0.0001:
                _log_debug(self.debug_logs,
                    f"Y{year}: Effet d'offre potentiel = {self._potential_growth_bonus*100:+.3f}% "
                    f"(actifs: {', '.join(k for k, v in self._supply_bonus_by_key.items() if abs(v) > 0.00001)})")

        except ErreurDuCanalStock:
            # Erreur du canal recherche (forme stock), dont PibDeReferenceIndisponible :
            # elle remonte à l'appelant (HTTP 500 par l'API). Absorbée par la garde
            # ci-dessous, elle éteindrait tous les canaux d'offre de l'année, de tous
            # les programmes (le canal tourne chaque année, même sans programme), et
            # laisserait l'inventaire de la recherche à moitié mis à jour. Aucun
            # chemin de simulate() ne la lève (gardes :
            # tests/test_recherche_stock_suit_le_pib.py, tests/test_recherche_pannes.py).
            raise
        except Exception as e:
            # Garde défensif : inatteignable en run normal — un bloc non-dict
            # (null ou mal formé) est neutralisé par `valeur_brute`, une valeur
            # non numérique par la garde de type avant l'arithmétique (cf.
            # docstring du module). Mais SI un refactor futur le rendait
            # atteignable, la dégradation (bonus→0) ne doit pas rester muette :
            # logger.error remonte au monitoring si l'opérateur en a configuré
            # un. Comportement runtime inchangé sur tout input atteignable →
            # golden master byte-identique.
            self._potential_growth_bonus = 0.0
            logger.error("Y%s: supply-side bonus désactivé: %s", year, e, exc_info=True)
            _log_debug(self.debug_logs, f"Y{year}: ERREUR supply-side (bonus désactivé): {e}")

        # Cap final hystérèse (hors bonus supply), relatif au tendanciel de départ
        # décalé du profil de l'année qui se clôt ; puis la marche du profil vers
        # l'année suivante (prévision du RAA 2026 : −0,2 point pour 2029 ; 0 les
        # autres années), que celle-ci consommera.
        self.base_params['croissance_potentielle'] = np.clip(
            self.base_params['croissance_potentielle'], plancher, plafond) + (
                self._marche_du_potentiel(annee + 1) - profil_annee)
