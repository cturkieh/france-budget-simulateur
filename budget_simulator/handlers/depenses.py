"""Section 2 — Maîtrise des dépenses.

Mesures couvertes (6 handlers) :
- ``retraites`` : âge de départ, durée de cotisation (réf. 42,5 ans) et
  indexation des pensions. Barème d'âge PLAT et SYMÉTRIQUE à 6,0 Md€/an par
  année d'écart au DROIT EN VIGUEUR de l'année (calendrier légal post-LFSS
  2026 : 62,75 ans jusqu'en 2027, puis 63 à 63,75 de 2028 à 2032, 64,0 dès 2033),
  net de 9,6 % de fuite sociale résiduelle, montée en charge sur cinq ans
  (hypothèse commune, constants.PHASING_RETRAITES_5ANS) ou au rythme qu'écrit le
  programme (part de l'âge appliquée tout de suite, montée en N années de l'âge
  et de la durée : ``_seniors.termes_ecart_age``). Sans âge posé, 62,75 ans
  demandés chaque année (atteints en 2032) ; la clé ``age_suit_la_loi``
  applique la loi (écart nul). Gini/PA modulés selon la mortalité différentielle et la
  désindexation. Le « -16 Md€/an » de la v0.5.1 et le barème à deux segments
  de la v0.6.0 (14,2 sous 64 ans) sont RETIRÉS : ils venaient d'une collision
  entre deux « 17,7 Md€ » sans rapport (cf. constants.py § barème d'âge).
- ``sante`` : réforme structurelle 3 leviers (hôpital, ambulatoire,
  prévention/organisation, potentiel -30 Md€ à phasage complet, phasing admin
  vs structurel distinct ; l'effort VOTÉ du droit en vigueur reste figé au
  niveau de la première année de l'horloge, seule la part au-dessus du droit
  monte en charge — décision du 22/11/2026, arbitrage du mainteneur) +
  franchise/participation forfaitaire + budget
  prévention absolu (base 7,5 Md€ = prévention institutionnelle DREES,
  borne haute 11,2 Md€ = convergence OCDE ; taux de compensation différé de
  4 ans, +10 pts/an, plafonné à 50 % et SYMÉTRIQUE). Le rendement de la
  v0.5.1 — 25 points par an, plafond à 200 % après 8 ans — est RETIRÉ :
  au-delà de 100 % la mesure rapportait plus qu'elle ne coûtait, ce
  qu'aucune source n'autorise (cf. constants.py § prévention).
- ``chomage_alloc`` : assurance chômage Unédic. Taux de remplacement %
  (mode v4.5) ou montant Md€ (mode legacy) × durée, dégressivité
  optionnelle. Impacts Gini/PA/chômage one-time sur changement effectif.
- ``asu`` : Allocation Sociale Unique. Périmètre officiel = RSA + prime
  d'activité + APL (39 Md€) ; les prestations familiales sont HORS
  réforme. Phasing 4 ans, curseur 50-70 % du SMIC pilotant l'EFFORT
  budgétaire pérenne (0 à +2 Md€/an, les deux variantes chiffrées par la
  DREES/Igas), net de la seule économie de gestion défendable
  (0,3 Md€/an) et PLANCHÉ à zéro — la source ne chiffre aucun scénario où
  la réforme rapporte —, plus un coût de transition sur les 4 premières
  années.
  Le modèle de la v0.5.1 — une machine à économies de 11,5 Md€/an, un
  bonus emploi et un Gini amélioré à coût nul — est RETIRÉ : la seule
  évaluation administrative de la réforme chiffre un effet pérenne de 0
  à +2 Md€/an de COÛT (cf. constants.py § ASU).
- ``abattement_retraites`` : réforme de l'abattement fiscal sur pensions
  (PLF 2026, forfait 2000 €). Effet ``recettes`` (+4 Md€ régime permanent,
  phasing 2 ans), Gini légèrement progressif one-time.
- ``prestations_indexation`` : indexation des prestations sociales hors
  pensions (RSA/APL/allocations familiales, base 90 Md€). Érosion composée
  si sous-indexation. Neutralisé EN TOTALITÉ (anti-double-comptage) quand
  l'ASU est active dans le scénario — prédicat SOURCE UNIQUE
  ``_phasing.asu_is_active(self.mesures)``.
  Précision v0.6.1 : le périmètre de l'ASU est un SOUS-ENSEMBLE de cette
  base (39 contre 90), et non son égal comme l'écrivaient la v0.5.1 et
  la v0.6.0. Neutraliser en totalité reste le choix retenu, et c'est un
  choix CONSERVATEUR assumé : il ne peut qu'ÔTER des économies à un
  programme qui cumule les deux leviers, jamais lui en offrir. Re-baser
  le levier d'indexation (dont l'assiette n'est PAS auditée par le lot
  ASU) est un chantier distinct.

Convention d'application :
- Effets ``gini`` / ``competitivite`` (et parfois ``chomage``) PONCTUELS,
  émis au changement de paramètres par
  ``self._effet_ponctuel(<clé>, params, effet)`` (méthode de l'hôte ; en
  INCRÉMENT depuis v0.7.0) ou par un suivi cross-année dédié (cf
  ``chomage_alloc`` ci-dessous, même règle d'incrément). Chaque
  sous-effet a sa propre clé de gating (``retraites_gini_indexation``,
  ``sante``, ``chomage_alloc_competitivite``, ``abattement_retraites``,
  ``prestations_indexation``).
  Leviers d'indexation (lot 4, méthode unique du Gini) : l'effet Gini suit
  l'ÉCART EN EUROS de l'année (euros de 2025), en incrément ; un gel d'une année
  garde exactement l'écart qu'il laisse (aucun rattrapage), sans règle séparée
  au retour au calendrier (jusqu'ici la part min(k, N)/N d'un effet « par
  point », relecture adverse finale de la release E, I-1).
  EXCEPTION, et elle est structurelle : le canal d'ÂGE des retraites ne
  passe pas par ``_effet_ponctuel`` mais par l'horloge du CHOC
  (``_seniors.retraites_annee_debut_ecart_age_handler``). Sa référence est
  le CALENDRIER LÉGAL, mobile jusqu'en 2033 : l'horloge du run y plaçait
  l'effet plein sur un écart encore nul pour tout programme s'écartant
  après 2026 (cf. le détail dans ``_apply_retraites``).
- Pouvoir d'achat (v0.6.8) : chaque handler émet ses montants par canal
  ménages (clé ``menages``) — PRESTATIONS (pensions, allocations, minima,
  remboursements) ou prélèvements directs (``abattement_retraites``) — lus
  chaque année, en niveau, par l'indice RDB-moteur (``engine/rdb.py``). Les
  coefficients forfaitaires ``pouvoir_achat`` ont disparu.
- Effet ``depenses`` : négatif = économie. ``abattement_retraites`` est le
  seul handler de la section à porter son effet sur ``recettes``.
- Voir docs/METHODOLOGIE.md § "Effets NIVEAU vs FLUX" pour le contrat de
  gating, et § "Sante" pour le détail des leviers santé.

Sources principales :
- COR Rapport annuel 2024 — retraites (l'OFCE Policy Brief n° 124, cité
  jusqu'au lot 4 pour le Gini de l'indexation, ne contient aucun indice de
  Gini : citation retirée, constants.py § canal indexation) ;
  DG Trésor (COR 27/01/2022, doc n° 12) et Cour des comptes 02/2025 T6 p. 72
  pour le barème d'âge ; DREES/DARES via Cour 02/2025 p. 67-68 pour la fuite
  sociale résiduelle (détail et URL : constants.py).
- PLFSS 2026, IGAS 2024, CCSS 2024 — santé.
- Unédic 2025, OFCE 2023, INSEE 2024, France Stratégie 2019 — chômage.
- AN mission flash 07/2025 (chiffrages DREES/Igas 06/2024), Cour des comptes
  (prime d'activité, communication au Sénat 01/2026 ; certification des
  comptes de la sécurité sociale 05/2025), IPP octobre 2023 — ASU. Les
  quatre attributions de la v0.5.1 sont RETIRÉES et non réécrites : deux
  étaient introuvables, une nommait un organisme inexistant, une était une
  note de plaidoyer réfutée au fond (motifs détaillés : constants.py § ASU).
- PLF 2026, DGFiP, France Stratégie 2025 — abattement retraites.
- PLFSS 2026, OFCE 2024, IPP 2023, DREES — prestations indexation.

Couplages avec ``BudgetSimulatorV45`` (instance hôte du mixin) :
- LIT la méthode ``self._effet_ponctuel`` et le sink de logs
  ``self.debug_logs`` (via ``_log_debug``, sans incidence sur les sorties
  de simulation), fournis par la base class (simulator.py).
- ``_apply_asu`` n'écrit AUCUN attribut d'instance partagé. Son phasing
  de montée en charge (4 ans) vient de la SOURCE UNIQUE
  ``handlers._phasing.asu_phasing(self.mesures, year)``, la même que le
  consommateur ``efficience._apply_fraude_sociale`` utilise pour son
  anti-double-comptage (-30 %·phasing). L'ancien état d'instance
  ``self.asu_active``/``self.asu_phasing`` (couplage producteur/
  consommateur fragile, sensible à l'ordre d'exécution) a été SUPPRIMÉ
  (état mort une fois le consommateur rendu auto-suffisant — cf
  efficience.py). Plus d'init/reset hôte à maintenir pour cet état.
- ÉCRIT/LIT ``self._chomage_params_prev`` dans ``_apply_chomage_alloc``
  comme état cross-année : détecte un changement effectif des paramètres
  (taux/durée/dégressivité) pour gater l'impact Gini/PA one-time, là où
  ``_effet_ponctuel`` ne suffit pas (traqueur initialisé à la RÉFÉRENCE,
  propre au handler, initialisé paresseusement ; même règle d'incrément
  depuis v0.7.0). La suppression de cet
  attribut entre deux simulations est à la charge de l'hôte.
- Aucun handler n'appelle un handler d'un autre mixin (invariant ADR).

Tolérance ponctuelle au contrat ``ImpactsDict`` : ``_apply_asu`` ajoute
une clé ``description`` (str) à son dict d'impacts. Comme ``rabot_details``
(cf handlers/_types.py), c'est un écart toléré : le moteur filtre par type
avant clip/agrégation, donc pas d'erreur runtime. À aplatir lors d'un
futur chantier de durcissement du contrat (typage strict) — ne pas
reproduire le pattern.
"""
import math
from typing import TYPE_CHECKING, Dict, Optional, Tuple

from ..constants import (
    ASU_PERIMETRE_MD_EUR,
    ASU_PLAFONNEMENT_DEFAUT,
    CHOMAGE_DUREE_REF_MOIS,
    CHOMAGE_MONTANT_REF_MD,
    CHOMAGE_TAUX_REF,
    CHOMAGE_DEGRESSIVITE_FACTEUR_COUPE,
    CHOMAGE_DEGRESSIVITE_FACTEUR_HAUSSE,
    COUT_CHOMAGE_MARGINAL_MOIS_MD,
    GINI_ABATTEMENT_RETRAITES_PAR_MD,
    GINI_ALLOC_PAR_MD_EUR,
    GINI_DUREE_SURPOIDS,
    GINI_SOLIDARITE_PAR_MD,
    FUITE_SOCIALE_RESIDUELLE,
    POLICY_START_YEAR,
    PREVENTION_BASE_MD_EUR,
    PREVENTION_OFFSET_CENTRAL_CAP,
    PREVENTION_OFFSET_LAG_YEARS,
    PREVENTION_OFFSET_RAMP_PER_YEAR,
    PRESTATIONS_REVALORISATIONS_MAX,
    RETRAITES_COEFF_AGE_MD_EUR,
    RETRAITES_COEFF_DUREE_MD_EUR,
    RETRAITES_EROSION_PLATEAU_ANS,
    GINI_PENSIONS_PAR_MD,
    GINI_SOLIDARITE_PAR_MD,
    RETRAITES_GINI_PAR_ANNEE_ECART,
    RETRAITES_GINI_RESIDU_FLUX,
    RETRAITES_REF_DUREE_ANS,
    REVALORISATION_PENSIONS_2026,
    asu_cout_annuel_md_eur,
    asu_cout_recours_md_eur,
    asu_effort_perenne_md_eur,
    asu_plafonnement_borne,
    asu_solde_perenne_md_eur,
)
from .._logging import _log_debug
from ..depense.lignes import ASSIETTE_DESINDEXATION_MINIMA_2025_EN_ATTENTE, PENSIONS_GELABLES_2025
from .._seniors import (
    CANAL_PENSIONS,
    annees_de_montee,
    part_des_generations,
    retraites_annee_debut_ecart_age_handler,
    retraites_ecart_age_ans,
    retraites_rythme_age_handler,
    somme_des_termes,
    termes_ecart_age,
)
from ..engine.cadre import charger_droit_en_vigueur, reference_du_profil
from ._phasing import asu_is_active, asu_phasing
from ._types import ImpactsDict, canaux_menages


# Curseurs de la réforme structurelle de santé (0-100), dans l'ordre des trois
# leviers : hôpital, ambulatoire, prévention et organisation.
CURSEURS_EFFORT_SANTE = ('effort_hopital', 'effort_ambu', 'effort_prev_org')


def phasages_sante(ecoulees: int) -> Tuple[float, float]:
    """(administratif, structurel) du levier santé selon les années écoulées sur
    son horloge (v0.7.0 ; années 2026-2030 écrites en dur jusqu'ici, identiques
    en mode historique : 0 = 2026). Administratif 50 / 80 / 100 %, structurel
    20 / 40 / 60 / 80 / 100 % ; rien avant la première année."""
    if ecoulees < 0:
        return 0, 0
    if ecoulees == 0:
        return 0.50, 0.20
    if ecoulees == 1:
        return 0.80, 0.40
    if ecoulees == 2:
        return 1.00, 0.60
    if ecoulees == 3:
        return 1.00, 0.80
    return 1.00, 1.00  # 2030+ en mode historique


def economies_reformes_sante(effort_hopital: float, effort_ambu: float, effort_prev_org: float,
                             phasing_admin: float, phasing_struct: float) -> Tuple[float, float, float]:
    """Économies (Md€, négatives) des trois leviers de la réforme structurelle
    de santé pour des efforts en fraction (0-1) et des phasages donnés.
    Potentiel total : −30 Md€ à phasage complet. Sources : PLFSS 2026, IGAS 2024,
    CCSS 2024 (docs/METHODOLOGIE.md § Santé)."""
    # Potentiels max (Md€)
    POT_HOPITAL = 13.0     # Réforme hospitalière (100% structurel)
    POT_AMBU = 10.0        # Ambulatoire (70% struct + 30% admin)
    POT_PREV_ORG = 7.0     # Prévention & organisation (80% admin + 20% struct)

    # === LEVIER 1: HOPITAL (100% structurel) ===
    # Composantes:
    # - Réorganisation filières (-5 Md€)
    # - Rationalisation plateau technique (-4 Md€)
    # - Optimisation achats/logistique (-2 Md€)
    # - Efficience RH médicale (-2 Md€)
    econ_hopital = -POT_HOPITAL * effort_hopital * phasing_struct

    # === LEVIER 2: AMBULATOIRE (mixte 70% struct + 30% admin) ===
    # Composantes:
    # - Virage ambulatoire/HAD (-6 Md€, structurel)
    # - Contrôle prescriptions/iatrogénie (-2 Md€, admin)
    # - Forfaits parcours coordonnés (-2 Md€, mixte)
    phasing_ambu = (0.70 * phasing_struct) + (0.30 * phasing_admin)
    econ_ambu = -POT_AMBU * effort_ambu * phasing_ambu

    # === LEVIER 3: PREVENTION & ORGANISATION (mixte 80% admin + 20% struct) ===
    # Composantes:
    # - Numérique santé/DMP (-3 Md€, admin)
    # - Prévention/dépistage (-2 Md€, admin rapide + ROI moyen terme)
    # - Pertinence soins/référentiels HAS (-2 Md€, mixte)
    phasing_prev_org = (0.80 * phasing_admin) + (0.20 * phasing_struct)
    econ_prev_org = -POT_PREV_ORG * effort_prev_org * phasing_prev_org
    return econ_hopital, econ_ambu, econ_prev_org


def efforts_sante_du_droit_en_vigueur() -> Tuple[float, float, float]:
    """Efforts (fraction 0-1) des trois curseurs de la réforme de santé dans le
    droit en vigueur livré : ``data/droit_en_vigueur.json``, ``mesures.sante``,
    lu par ``engine.cadre.charger_droit_en_vigueur`` (jamais recopié ici). Un
    curseur absent du droit prend sa référence (``cadre.reference_du_profil`` :
    neutre, à défaut le défaut du moteur, 0). ``RuntimeError`` si le fichier est
    absent ou invalide, ou si une référence n'est pas un nombre fini."""
    droit = charger_droit_en_vigueur().mesures
    efforts = []
    for cle in CURSEURS_EFFORT_SANTE:
        valeur = reference_du_profil('sante', cle, droit)
        if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur):
            raise RuntimeError(f"droit en vigueur : sante.{cle} = {valeur!r}, nombre fini attendu")
        efforts.append(valeur / 100)
    return efforts[0], efforts[1], efforts[2]


# Base des deux leviers d'indexation (pensions, prestations) : la pleine
# indexation sur l'inflation (coefficient 1,0), contre laquelle se mesure
# l'écart de niveau en euros, que l'effet sur le Gini suit (lot 4). Ce n'est
# PAS la référence d'un calendrier (le droit en vigueur de l'année) : aucun
# retour ne se reconnaît à l'égalité à cette constante (relecture adverse
# finale de la release E, I-1).
INDEXATION_PLEINE = 1.0


# Idiome mixin-self typing : NE PAS factoriser dans _types.py (casse la
# liaison self mypy + risque MRO). Réplication volontaire 7×. Cf Lot D.
if TYPE_CHECKING:
    from ._types import _SimulatorState

    _MixinBase = _SimulatorState
else:
    _MixinBase = object


def ratio_revalorisation_partielle(delta: float, pi: float) -> float:
    """Rapport EXACT d'une masse revalorisée de ``(1 − δ) × π⁺`` à la même masse
    revalorisée de ``π⁺`` (pleine indexation), ``π⁺ = max(π, 0)`` — v0.6.10.

    ``(1 + (1 − δ)π⁺) / (1 + π⁺) = 1 − δ × π⁺ / (1 + π⁺)``, δ = 1 − taux
    d'indexation. Le dénominateur vient de la masse de référence : c'est la masse
    APRÈS revalorisation complète (une masse de 100 revalorisée de 2 % vaut 102 ;
    gelée, elle reste à 100 — l'économie est 102 × 0,02 / 1,02 = 2, exactement).

    - δ = 1 (gel total) : ``1 / (1 + π⁺)`` ;
    - δ = 0 (pleine indexation) : 1, aucun écart ;
    - δ < 0 (sur-indexation) : la même formule, rapport > 1 (surcoût). Pour UNE
      revalorisation, l'écart ``δ × π⁺ / (1 + π⁺)`` est linéaire en δ : la
      sur-indexation est le miroir exact de la sous-indexation de même ampleur ;
    - π < 0 (déflation) : la loi ne revalorise jamais à la baisse (π⁺ = 0),
      rapport 1, aucun écart nouveau.

    Jusqu'en v0.6.9 : ``1 − δ × π⁺``, premier ordre sans le dénominateur
    ``1 + π⁺`` (contre-audit externe, réserve V2-03) — le gel de la masse
    revalorisée à 102 économisait 2,04.
    """
    pi_pos = max(pi, 0.0)
    return 1.0 - delta * pi_pos / (1.0 + pi_pos)


class DepensesMixin(_MixinBase):
    """Handlers Section 2 — Maîtrise des dépenses."""

    # --- Assiettes des leviers d'indexation : une source par levier ---------
    # (masse de l'année, base de 2025) : l'écart de revalorisation s'applique à
    # la masse de l'année (budget) et à la base de 2025 (Gini, montant d'année
    # pleine) ; l'une et l'autre suivent le chemin ORGANIQUE de leur ligne
    # (masse_organique_nominale : jamais la composante votée de la ligne).

    def assiette_gel_pensions(self) -> Tuple[float, float]:
        """Assiette d'un écart d'indexation des pensions (arbitrage du
        mainteneur du 23/11/2026) : les pensions dont la LOI fixe la
        revalorisation, 301,8 Md€ en 2025 (``PENSIONS_GELABLES_2025``, COR,
        juin 2026 : régimes de base et pensions publiques, hors régimes
        complémentaires revalorisés par leurs instances ; sous-masse de la
        ligne « retraites », ``depense/lignes.py``), sur le chemin organique des
        retraites. Jusqu'ici : la ligne « retraites » (380 Md€) × une part
        indexée de 0,86 calée sur un chiffrage de l'OFCE (336 Md€ de masse
        indexée en 2026), dérivée d'une ligne qui n'existe plus."""
        return (self.masse_organique_nominale('retraites', PENSIONS_GELABLES_2025),
                PENSIONS_GELABLES_2025)

    def assiette_desindexation_minima_en_attente(self) -> Tuple[float, float]:
        """Assiette d'un écart d'indexation des aides sociales, EN ATTENTE de
        l'arbitrage du mainteneur (question Q3 du plan de la vague du moteur du
        23/11/2026 : prestations revalorisées par la loi, ligne entière, ou
        ancienne valeur) : 90 Md€ de 2025, l'ancienne ligne « minima_sociaux »,
        sans source (limite déclarée), sous-masse de la ligne des aides sociales
        du découpage (``depense/lignes.py``). Un seul commit la remplace quand
        la question est tranchée."""
        return (self.masse_organique_nominale('minima_sociaux', ASSIETTE_DESINDEXATION_MINIMA_2025_EN_ATTENTE),
                ASSIETTE_DESINDEXATION_MINIMA_2025_EN_ATTENTE)

    def _deltas_revalorisations(self, cle: str, year: int, delta: float) -> Dict[int, float]:
        """Sous-indexation δ de CHAQUE revalorisation vue par un levier
        d'indexation dans le monde courant (release E, gel d'une année, décision
        du mainteneur du 12/11/2026) : l'année ``year`` est inscrite au traqueur
        du monde (état propre de chaque monde de la composition, comme les
        déclencheurs ponctuels), sous la clé ``cle``, puis l'historique est
        rendu. Une revalorisation écoulée garde le coefficient de SON année :
        revenir à la pleine indexation ne rattrape rien."""
        historique = self._measure_params_tracker.setdefault(cle, {})
        historique[year] = delta
        return historique

    def _ecart_revalorisations(self, delta: float, year: int, inflation: float,
                               max_revalorisations: int, taux_2026: float,
                               origine: int = POLICY_START_YEAR,
                               deltas: Optional[Dict[int, float]] = None) -> float:
        """Écart de NIVEAU d'une masse sous-indexée, en part de la masse
        pleinement revalorisée (v0.6.7 ; ratio exact v0.6.10).

        ``1 − Π_s r(δ, π_s)``, ``r(δ, π) = (1 + (1 − δ)π⁺) / (1 + π⁺)``
        (``ratio_revalorisation_partielle``), sur les revalorisations écoulées.

        CONVENTION DE MASSE : les appelants appliquent cet écart à la masse
        nominale de l'année de leur assiette (``masse_organique_nominale`` :
        assiette de 2025 × facteur organique de sa ligne × indice de prix),
        celle du statu quo APRÈS revalorisation complète — elle porte l'indice
        de prix cumulé des dépenses, Π (1 + π_idx), calculé par
        ``calculate_expenditures`` avant les handlers. La masse sous-indexée vaut masse × Π r, l'économie
        masse × (1 − Π r), exactement. Limite connue, hors de ce helper :
        l'indice de la masse est l'indexation mixte π_idx du moteur (part
        passée / part contemporaine), pas le seul taux de revalorisation ;
        elle porte sur le NIVEAU de la masse de référence, pas sur le rapport.
        Jusqu'en v0.6.9 : ``1 − Π (1 − δ × π⁺)``, premier ordre sans le
        dénominateur (contre-audit externe V2-03 : gel d'une masse revalorisée
        de 100 à 102 = 2,04 au lieu de 2).

        CALENDRIER : une revalorisation par an dès POLICY_START_YEAR (la première
        année simulée — un gel voté pour 2026 rapporte en 2026), au plus
        ``max_revalorisations``, chacune à l'inflation de l'ANNÉE PRÉCÉDENTE : la
        loi revalorise les pensions au 1er janvier et les prestations au 1er
        avril sur l'inflation passée, et
        c'est elle que l'OFCE chiffre (gel 2026 : 1,1 %, 3,7 Md€, sur sa propre
        masse indexée). La revalorisation de 2026 porte
        ``taux_2026``, un fait que l'appelant fournit (pensions : le taux légal
        effectif REVALORISATION_PENSIONS_2026 ; prestations : l'inflation 2025
        réalisée, ``base_params['inflation_base']``), jamais une sortie du
        moteur ; les suivantes, l'inflation que le
        moteur a calculée l'année d'avant (``_inflation_par_annee``, écrit par
        ``simulate()`` avant les handlers ; hors simulation, une année absente
        vaut l'inflation de l'appel). v0.6.7 jusqu'à la réfutation des handlers :
        inflation de l'année COURANTE (gel 2026 : 4,48 Md€).

        SIGNES : une revalorisation n'est jamais négative — une année de
        déflation n'ouvre pas d'écart, sans effacer les précédents. δ < 0
        (sur-indexation) rend un écart négatif, un surcoût : miroir exact de la
        sous-indexation de même ampleur pour UNE revalorisation ; composées,
        économie et surcoût s'écartent de O((δπ)²), le produit n'étant pas
        linéaire en δ. δ = 0 : écart nul.

        HORLOGE (v0.7.0) : la première revalorisation sous-indexée est celle de
        l'année ``origine`` (horloge du levier : POLICY_START_YEAR en mode
        historique, ``annee_debut`` pour un programme qui modifie l'indexation).
        La revalorisation de 2026 porte toujours ``taux_2026`` (fait légal) ;
        celle d'une année ultérieure, l'inflation de l'année d'avant.

        COEFFICIENT DE CHAQUE REVALORISATION (release E, gel d'une année) :
        ``deltas`` = {année: δ} des revalorisations écoulées
        (``_deltas_revalorisations``) ; chaque revalorisation porte le δ de SON
        année (``delta`` pour une année absente : hors simulation, monde
        jetable). Un gel en 2028 puis la pleine indexation laissent ainsi
        l'écart de 2028 tel quel, appliqué à la masse de chaque année : aucun
        rattrapage. À coefficient constant, calcul identique au bit.
        """
        dernier = min(year, origine + max_revalorisations - 1)
        facteur = 1.0
        for annee in range(origine, dernier + 1):
            if annee == POLICY_START_YEAR:
                pi = taux_2026
            else:
                pi = self._inflation_par_annee.get(annee - 1, inflation)
            delta_annee = delta if deltas is None else deltas.get(annee, delta)
            facteur *= ratio_revalorisation_partielle(delta_annee, pi)
        return 1.0 - facteur

    def _apply_retraites(self, measure: Dict, params: Dict, year: int, gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, ImpactsDict]:
        # Convention : les handlers ne sont jamais appeles en annee baseline (year=2025).
        # Garde defensive : si appel direct hors boucle simulate(), retourne neutre.
        if year < POLICY_START_YEAR:
            return 0, 0, {}
        # Écart à l'ÂGE LÉGAL de l'année simulée (calendrier de la loi
        # n° 2025-1403 : 62,75 ans jusqu'en 2027, 64 ans dès 2033), qui est déjà
        # dans la dépense de base (mission IGF 07/2026, COR 06/2026) : le chiffrer
        # une seconde fois serait du double comptage, dans les deux sens (cf.
        # constants.py § référence d'âge).
        # SOURCE UNIQUE `_seniors.retraites_ecart_age_ans` : le canal
        # budgétaire (ici) et les canaux macro du moteur (offre de travail,
        # bosse de chômage) doivent partir du MÊME écart, sans quoi un
        # recalibrage du calendrier légal n'en atteindrait qu'une partie.
        # Horloge du levier (v0.7.0) : origine des phasages du run et de la
        # recherche de l'ouverture de l'écart d'âge (horloge du CHOC).
        origine = self._origine('retraites')
        if 'age_suit_la_loi' in params:
            # « Appliquer la loi » : l'âge de chaque année est l'âge légal, aucun
            # écart. Exclusif de `age_depart` et du rythme de l'âge (modes
            # exclusifs générés depuis ce test : la porte refuse les clés
            # ensemble).
            ecart_age, annee_ouverture_age, rythme_age = 0.0, origine, None
        else:
            # Âge posé : son écart à la loi de l'année s'ouvre l'année de début et
            # se monte sur cinq ans, ou au rythme que le programme écrit (part
            # tout de suite, durée de la montée : `_seniors.termes_ecart_age`) ;
            # sans âge, 62 ans et 9 mois demandés chaque année
            # (constants.RETRAITES_AGE_STATU_QUO_ANS), atteints en 2032.
            ecart_age = retraites_ecart_age_ans(params, year)
            annee_ouverture_age = retraites_annee_debut_ecart_age_handler(params, origine)
            rythme_age = retraites_rythme_age_handler(params, origine)
        # NOTE (lot 7) : il n'y a plus de clé d'identité `age` dans le gating
        # one-time du Gini ci-dessous. Elle n'y a plus sa place depuis que le
        # canal d'âge lit l'horloge du CHOC, qui est déjà stable d'une année
        # sur l'autre par construction — l'ancienne clé ne servait qu'à
        # empêcher le déclencheur ponctuel de re-déclencher chaque année sous
        # l'effet du calendrier légal 2028-2033.
        indexation = params.get('indexation', 1.0)
        duration = params.get('duree_cotisation', RETRAITES_REF_DUREE_ANS)
        # Montée en charge par générations (règle commune de cinq ans, sources et
        # limite dans constants.py ; ou le nombre d'années qu'écrit le programme).
        # Formules SYMÉTRIQUES autour des références : hausse = économie, baisse =
        # surcoût miroir (cf METHODOLOGIE.md § Retraites).
        year_idx = max(0, year - origine)
        # Horloge du RUN — pour la durée de cotisation, dont la référence est
        # FIXE : son écart s'ouvre dès l'année de début. `duree_annees_montee` :
        # plein effet en ce nombre d'années au lieu de cinq (même part des
        # générations que l'âge, `_seniors.part_des_generations`), un entier
        # (`_seniors.annees_de_montee`, la règle que la porte signale).
        phasing_duree = part_des_generations(year_idx, annees_de_montee(params.get('duree_annees_montee'))[0])
        # Horloge du CHOC — pour le levier d'âge, dont la référence est un
        # CALENDRIER (I3) : la même que les canaux macro (offre de travail,
        # chômage), qui partent des MÊMES termes (`termes_ecart_age`, source
        # unique). Sans cet alignement (revue adverse 25/08), un programme
        # s'écartant en 2028 avait les mêmes générations réputées entrées à 100 %
        # pour les moindres pensions et à 60 % pour l'offre de travail, la même
        # année. Les deux horloges COÏNCIDENT dès que l'écart s'ouvre à l'année de
        # début, ce qui est le cas de tout âge posé autre que 62 ans et 9 mois.
        termes_age = termes_ecart_age(CANAL_PENSIONS, ecart_age, year, annee_ouverture_age, rythme_age)
        delta_spending = 0.0
        # v0.6.1 — barème d'âge PLAT et STRICTEMENT SYMÉTRIQUE : une année
        # d'âge = RETRAITES_COEFF_AGE_MD_EUR de moindres dépenses de pension,
        # partout sur [60 ; 67] et dans les deux sens (DG Trésor, COR
        # 27/01/2022, doc n° 12, diapo 5 ; Cour des comptes 02/2025, T6 p. 72
        # — sources, choix assumés et bande de sensibilité dans constants.py).
        # Le barème v0.6.0 (14,2 sous 64 ans) reposait sur une collision entre
        # deux « 17,7 Md€ » sans rapport ; sa falaise de −58 % à 64 ans venait
        # entièrement de ce premier segment, pas d'un phénomène sourcé. Chaque
        # terme de l'écart (règle commune : un seul) compte à sa part de l'année.
        economie_age = somme_des_termes(RETRAITES_COEFF_AGE_MD_EUR * terme.ecart * terme.part
                                        for terme in termes_age)
        delta_spending -= economie_age
        # Fuite sociale résiduelle (v0.6.1, I9) : une partie des seniors
        # décalés bascule sur d'autres prestations, ce qui ANNULE une part de
        # l'économie brute. On ne retient que 9,6 % (indemnités journalières
        # 36 % + minima sociaux 12 % de la clé DREES/DARES relayée par la Cour
        # des comptes) et NON les 20 % de la clé complète : la part
        # assurance-chômage (52 %) est déjà produite endogènement par la
        # catégorie de dépense `chomage`, indexée sur le taux de chômage — que
        # la bosse seniors (engine/unemployment.py) fait précisément bouger.
        # SYMÉTRIQUE comme le reste du levier : un abaissement d'âge économise
        # ces mêmes prestations. Sources : constants.py § CANAL EMPLOI SENIORS.
        delta_spending += economie_age * FUITE_SOCIALE_RESIDUELLE
        delta_spending -= RETRAITES_COEFF_DUREE_MD_EUR * (duration - RETRAITES_REF_DUREE_ANS) * phasing_duree
        # Indexation (v0.6.7, audit Codex bloc B constat 2) : écart de NIVEAU
        # composé des revalorisations écoulées, chacune à l'inflation de SON
        # année, sur la masse nominale indexée de l'année — même forme que
        # les prestations. Plateau RETRAITES_EROSION_PLATEAU_ANS
        # revalorisations (renouvellement des cohortes). Jusqu'en v0.6.6 :
        # 1,5 Md€ × (1 − indexation) × années, insensible à l'inflation
        # (inflation implicite 0,39 % sur la masse des pensions).
        # Release E (gel d'une année) : chaque revalorisation garde le
        # coefficient de SON année — un retour à la pleine indexation laisse
        # l'écart des années gelées, sans rattrapage.
        deltas = self._deltas_revalorisations('retraites_revalorisations', year, 1.0 - indexation)
        ecart_indexation = self._ecart_revalorisations(1.0 - indexation, year, inflation,
                                                       RETRAITES_EROSION_PLATEAU_ANS,
                                                       REVALORISATION_PENSIONS_2026,
                                                       origine, deltas)
        # Assiette : ``assiette_gel_pensions`` (masse de l'année, base de 2025).
        masse_indexee, base_indexee_2025 = self.assiette_gel_pensions()
        delta_spending -= masse_indexee * ecart_indexation

        # === IMPACTS MACROÉCONOMIQUES ===
        # Gini du canal d'âge : RETRAITES_GINI_PAR_ANNEE_ECART × écart d'âge à
        # la référence de l'ANNÉE (v0.6.1 : le statu quo reste neutre). Lot 4 :
        # coefficient à ZÉRO faute de source (aucune des sources consultées ne
        # chiffre l'effet d'un âge de départ sur le Gini du niveau de vie) —
        # limite déclarée, avec son sens, dans constants.py ; jusqu'ici +0,001
        # par 1,25 année d'écart, sans source. Le mécanisme est gardé.
        gini_age = RETRAITES_GINI_PAR_ANNEE_ECART * ecart_age

        # Gini : Indexation ↓ = paupérisation retraités (faiblement régressif).
        # Lot 4 (méthode unique, constants.py § CANAUX GINI) : convention des
        # pensions par Md€ (GINI_PENSIONS_PAR_MD) × écart EN EUROS — les pensions
        # non versées par l'indexation, en euros de 2025 : l'écart de niveau
        # appliqué à la masse indexée de 2025 (l'unité de Y), hors prix et hors
        # croissance de la masse. Émis en INCRÉMENT : le cumul vaut l'effet de
        # l'écart atteint ; un gel d'une année garde l'écart qu'il laisse
        # (aucun rattrapage), un gel permanent le voit croître jusqu'au plateau
        # des cohortes, puis plus rien, sans flux résiduel conventionnel.
        # Jusqu'au lot 4 : 0,005 × (1 − indexation) à l'ouverture de l'écart, puis
        # 10 % de flux par an, et la part min(k, N)/N au retour au calendrier ;
        # la citation « OFCE Brief 124 » est retirée (aucun indice de Gini).
        versement_indexation = -(base_indexee_2025 * ecart_indexation)

        def _effet_retraites_indexation(p):
            return GINI_PENSIONS_PAR_MD * p['versement']

        gini = self._effet_ponctuel('retraites_gini_indexation', {'versement': versement_indexation},
                                    _effet_retraites_indexation)
        # Gini du canal d'ÂGE — plein effet l'année où la mesure OUVRE SON
        # ÉCART, puis RETRAITES_GINI_RESIDU_FLUX (flux annuel des nouvelles
        # cohortes de retraités). Horloge du CHOC : sa référence est le
        # CALENDRIER LÉGAL, mobile jusqu'en 2033 (I3) ; `gini_age` dérive de
        # l'écart de l'ANNÉE, donc un programme figeant l'âge à 62,75 a un
        # `gini_age` RIGOUREUSEMENT NUL en 2026-2027 ; l'horloge du run y
        # servait les 100 % sur zéro (clôture de la revue adverse, lot 7). →
        # `retraites_annee_debut_ecart_age_handler`, la même que les quatre
        # autres canaux d'une mesure d'âge.
        if year == annee_ouverture_age:
            gini += gini_age
        else:
            gini += gini_age * RETRAITES_GINI_RESIDU_FLUX

        # Pouvoir d'achat (v0.6.8) : les pensions non versées (âge, durée,
        # indexation) sont le revenu retiré aux retraités — canal
        # ``prestations``, au montant du budget. L'ancien « −0,7 %/an pour un
        # gel total » se composait d'une année sur l'autre (un niveau devenait
        # une croissance). Le salaire des seniors maintenus en emploi passe
        # par la croissance (offre de travail, update_labour_supply).

        # Compétitivité : Pas d'impact direct
        competitivite = 0

        impacts = {
            'depenses': delta_spending,
            'gini': gini,
            'competitivite': competitivite,
            'menages': canaux_menages(prestations=delta_spending),
            # Montant de chaque levier sur le solde (engine/par_levier.py) : les trois termes
            # additionnés ci-dessus, âge net de sa fuite sociale.
            'par_levier': {
                'age_depart': 0.0 - (economie_age * FUITE_SOCIALE_RESIDUELLE - economie_age),
                'duree_cotisation': 0.0 - (-RETRAITES_COEFF_DUREE_MD_EUR
                                           * (duration - RETRAITES_REF_DUREE_ANS) * phasing_duree),
                'indexation': 0.0 - (-masse_indexee * ecart_indexation),
            },
        }
        return delta_spending, 0, impacts

    def _apply_sante(self, measure: Dict, params: Dict, year: int, gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, ImpactsDict]:
        """
        Mesures santé v2025.1 - Réforme structurelle avec 3 leviers d'action

        Nouveaux paramètres (0-1):
        - effort_hopital: Réforme hospitalière (max -13 Md€)
        - effort_ambu: Réforme ambulatoire (max -10 Md€)
        - effort_prev_org: Prévention & organisation (max -7 Md€)

        Potentiel total: -30 Md€ à phasage complet

        Phasing progressif (horloge du levier, ``phasages_sante``) :
        - Admin: 50%(2026) → 80%(2027) → 100%(2028+)
        - Structural: 20%(2026) → 40%(2027) → 60%(2028) → 80%(2029) → 100%(2030+)

        Effort VOTÉ figé (décision du 22/11/2026, arbitrage du mainteneur ;
        règle « la base porte ce qui est voté, pour la durée votée ») : pour
        chaque curseur, la part jusqu'au niveau du droit en vigueur
        (``efforts_sante_du_droit_en_vigueur``) garde les phasages de la
        PREMIÈRE année de l'horloge du levier, pour toujours ; seule la part
        au-dessus du droit monte en charge. Avant et pendant la première année :
        inchangé. Même règle en mode historique et en mode cadre (chaque monde de
        la composition des horloges l'applique). Franchises et prévention :
        inchangées. LIMITE : le montant figé est celui que le moteur calcule la
        première année, pas un montant lu dans la LFSS 2026.

        Sources: PLFSS 2026, IGAS 2024, CCSS 2024
        Voir METHODOLOGIE.md § Sante
        """

        # === PARAMETRES ===
        # Les sliders sont maintenant en % (0-100), on les convertit en 0-1
        effort_hopital = params.get('effort_hopital', 0) / 100
        effort_ambu = params.get('effort_ambu', 0) / 100
        effort_prev_org = params.get('effort_prev_org', 0) / 100

        # === PHASING ===
        # Coefficients de phasing selon les années écoulées sur l'horloge du
        # levier (v0.7.0).
        ecoulees = year - self._origine('sante')
        phasing_admin, phasing_struct = phasages_sante(ecoulees)

        # === LEVIERS 1 À 3 : HÔPITAL, AMBULATOIRE, PRÉVENTION & ORGANISATION ===
        # (formules et potentiels : ``economies_reformes_sante``)
        if ecoulees <= 0:
            econ_hopital, econ_ambu, econ_prev_org = economies_reformes_sante(
                effort_hopital, effort_ambu, effort_prev_org, phasing_admin, phasing_struct)
        else:
            # Effort voté figé : part jusqu'au droit en vigueur aux phasages de
            # la première année de l'horloge, part au-dessus à ceux de l'année.
            efforts = (effort_hopital, effort_ambu, effort_prev_org)
            part_votee = [min(e, d) for e, d in zip(efforts, efforts_sante_du_droit_en_vigueur())]
            part_au_dessus = [e - v for e, v in zip(efforts, part_votee)]
            figee = economies_reformes_sante(*part_votee, *phasages_sante(0))
            montante = economies_reformes_sante(*part_au_dessus, phasing_admin, phasing_struct)
            econ_hopital, econ_ambu, econ_prev_org = (f + m for f, m in zip(figee, montante))

        # === MESURES ADDITIONNELLES (indépendantes des réformes structurelles) ===

        # MESURE 1: FRANCHISE MÉDICALE ET PARTICIPATION FORFAITAIRE (0-200%)
        # Paramètre distinct du levier "effort_prev_org" (qui concerne l'efficience organisation)
        # Ici: impact direct sur reste à charge patients
        BASE_2025_BRUT = 2.52  # Recettes franchise+participation actuelles (Md€)
        RECOUVREMENT_RATE = 0.93  # Taux de recouvrement sur nouvelles créances
        RENONCEMENT_IMPACT = 0.10  # Baisse du gain brut par renoncement aux soins

        taux_franchise = params.get('franchise_participation_taux', 100)

        if taux_franchise <= 100:
            # Diminution ou suppression : surcoût croissant
            # À 0% → +2.52 Md€ (perte totale des recettes)
            # À 100% → 0 Md€ (statu quo)
            delta_franchise = BASE_2025_BRUT * (1 - taux_franchise / 100)
        else:
            # Augmentation : économies additionnelles
            # Gain brut théorique : 2.0 Md€ si doublement complet
            # Ajusté par : renoncement aux soins (-10%) et non-recouvrement (-7%)
            gain_brut = (taux_franchise - 100) / 100 * 2.0
            gain_net = gain_brut * (1 - RENONCEMENT_IMPACT) * RECOUVREMENT_RATE
            delta_franchise = -gain_net  # Négatif car économies

        # MESURE 2 : PRÉVENTION (budget ABSOLU de prévention institutionnelle)
        # Paramètre distinct du levier "effort_prev_org" (qui optimise la
        # prévention existante) : ici, investissement additionnel pour
        # AUGMENTER le volume de prévention. Le handler ne consomme que
        # l'ÉCART à la base — la base elle-même ne fait que positionner le
        # curseur, et vaut la prévention institutionnelle réellement observée
        # (DREES, comptes de la santé, fiche 21 ; corroborée par l'OCDE).
        # Base, plafond, périmètre SHA et pièges de lecture : constants.py
        # § CALIBRATION PRÉVENTION SANTÉ.
        prevention_budget_montant = params.get('prevention_budget', PREVENTION_BASE_MD_EUR)
        prevention_var = prevention_budget_montant - PREVENTION_BASE_MD_EUR

        # Taux de compensation = part de l'euro investi que la moindre dépense
        # de santé future rembourse.
        # v0.6.1 (I20) — LE DERNIER « REPAS GRATUIT » DU MOTEUR EST RETIRÉ. La
        # v0.5.1 faisait monter ce taux à 2,00 : au-delà de 1,00 la mesure
        # RAPPORTE autant qu'elle coûte, chaque année et pour toujours
        # (+10 Md€/an de prévention réduisaient la dette 2035 d'environ
        # 42 Md€). Cohen 2008 (NEJM), van Baal 2008 (PLoS Med), ACE-Prevention
        # 2010 et OCDE 2019 ch. 6 bornent le retour très en dessous de 1 ;
        # le plafond central retenu est un CHOIX DE MODÉLISATION ASSUMÉ,
        # jamais présenté comme sourcé (aucune institution française ne publie
        # cet effet — IGAS 2024). Sources exactes : constants.py.
        # Décompte : PREVENTION_OFFSET_LAG_YEARS années pleines sans aucun
        # retour, puis la rampe démarre à sa valeur d'UN an (le « +1 ») — la
        # première année de rampe porte déjà un pas complet, elle n'est pas une
        # année de délai supplémentaire déguisée.
        annees_de_rampe = ecoulees - PREVENTION_OFFSET_LAG_YEARS + 1
        taux_compensation = min(
            max(annees_de_rampe, 0) * PREVENTION_OFFSET_RAMP_PER_YEAR,
            PREVENTION_OFFSET_CENTRAL_CAP,
        )
        # SYMÉTRIQUE, et c'est une correction de neutralité à part entière :
        # la v0.5.1 gatait le retour sur `prevention_var > 0`, si bien qu'une
        # COUPE de prévention rendait 100 % de son montant en économie, pour
        # toujours, sans aucun retour de dépense de santé. Même classe de
        # défaut que le fallback Gini `if spending_impact > 0` : une asymétrie
        # silencieuse au bénéfice d'un seul bord. La même convention appliquée
        # dans les deux sens ne prend pas parti. Effet numérique sur les
        # scénarios publiés : nul (la borne basse du curseur EST la base).
        delta_prevention = prevention_var * (1.0 - taux_compensation)
        # Trajectoire pour +3 Md€/an (cf. METHODOLOGIE.md § Investissement
        # prevention) : 2027 +3,00 → 2031 +2,40 → 2035 +1,50 Md€. La
        # prévention coûte toujours, mais coûte de moins en moins.

        # === TOTAL (réformes structurelles + mesures additionnelles) ===
        delta_spending = econ_hopital + econ_ambu + econ_prev_org + delta_franchise + delta_prevention

        # === PIB SANTE ===
        # Dépenses santé France 2025: 342 Md€ = 11.4% PIB
        # Avec effort max (-30 Md€ en 2030): 312 Md€ = 10.6% PIB
        depenses_sante_base = 342.0  # Md€
        depenses_sante_nouvelle = depenses_sante_base + delta_spending  # delta_spending négatif
        pib_sante_pct = (depenses_sante_nouvelle / gdp) * 100

        # === IMPACTS MACROECONOMIQUES ===
        # Gini: Impact ONE-TIME (réforme structurelle, première année changement)
        params_sante = {
            'hopital': effort_hopital,
            'ambu': effort_ambu,
            'prev_org': effort_prev_org,
            'franchise': taux_franchise,
            'prevention': prevention_budget_montant
        }
        # v0.6.0 (audit 08/2026, constats 5-6) : les mesures d'EFFICIENCE sont
        # réellement neutres — Gini 0, PA 0, compétitivité 0 — conformément à
        # METHODOLOGIE.md (« NEUTRALITE TOTALE »). Le triple bonus v0.5.1
        # (gini −0,002 / PA +0,003 / compétitivité +0,001 par effort) n'avait
        # AUCUNE source : couper 30 Md€ ne coûtait rien dans aucune dimension
        # (repas gratuit). Règle du chantier : contrepartie SOURCÉE ou
        # neutralité réelle. Seules les FRANCHISES gardent un impact (pouvoir
        # d'achat, ci-dessous).
        # Gini (lot 4, PÉRIMÈTRE) : 0, franchises comprises. Un remboursement
        # de soins est un transfert EN NATURE, hors du revenu disponible de
        # l'INSEE (constants.py § CANAUX GINI) : une franchise payée par le
        # patient ne change pas le niveau de vie mesuré, comme le rabot qui ne
        # compte pas la santé. Jusqu'ici +0,003 pour un doublement des
        # franchises (« OFCE 2024 », passage non retrouvé). Le canal pouvoir
        # d'achat, lui, compte la franchise (reste à charge). Le déclencheur
        # ponctuel garde sa clé (traqueur du monde inchangé).
        def _effet_sante(p):
            return 0.0

        gini = self._effet_ponctuel('sante', params_sante, _effet_sante)

        # Pouvoir d'achat (v0.6.8) : seules les franchises et participations
        # touchent le reste à charge des ménages (canal ``prestations`` : un
        # remboursement en moins est payé par le patient). Les économies
        # d'organisation (hôpital, ambulatoire) et la prévention passent par la
        # croissance.

        # Compétitivité : neutre (optimisation interne, cf. doc)
        competitivite = 0.0

        impacts = {
            'depenses': delta_spending,
            'hopital': econ_hopital,
            'ambulatoire': econ_ambu,
            'prevention_organisation': econ_prev_org,
            'franchise_forfaits': delta_franchise,
            'prevention_budget': delta_prevention,
            'pib_sante_pct': pib_sante_pct,
            'phasing_admin': phasing_admin,
            'phasing_struct': phasing_struct,
            'gini': gini,
            'competitivite': competitivite,
            'menages': canaux_menages(prestations=delta_franchise),
            # Montant de chaque levier sur le solde (engine/par_levier.py) : l'opposé des
            # composantes ci-dessus, curseur par curseur.
            'par_levier': {
                'effort_hopital': 0.0 - econ_hopital,
                'effort_ambu': 0.0 - econ_ambu,
                'effort_prev_org': 0.0 - econ_prev_org,
                'franchise_participation_taux': 0.0 - delta_franchise,
                'prevention_budget': 0.0 - delta_prevention,
            },
        }

        # Debug
        if hasattr(self, 'debug_logs'):
            _log_debug(self.debug_logs,
                f"Y{year}: Santé v2025.1 - Hôpital={econ_hopital:.1f}, "
                f"Ambu={econ_ambu:.1f}, Prev/Org={econ_prev_org:.1f}, "
                f"Franchise={delta_franchise:+.2f}, PrevBudget={delta_prevention:+.2f}, "
                f"Total={delta_spending:.1f} Md€ (PIB santé={pib_sante_pct:.1f}%)"
            )

        return delta_spending, 0, impacts

    def _apply_chomage_alloc(self, measure: Dict, params: Dict, year: int, gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, ImpactsDict]:
        """
        Allocations chômage - Assurance chômage (Unédic)

        Frontend v4.5+ : Taux de remplacement % (0.45-0.80) + Durée (12-36 mois)
        Legacy : Montant Md€ (30-60) + Durée (12-36 mois)

        DEUX CANAUX SÉPARÉS — la durée ne passe plus par la base (v0.6.3,
        fin du double comptage ; « séparés », pas « orthogonaux » : le canal
        durée porte un terme d'interaction × taux/TAUX_REF, assumé et testé) :
        - Canal TAUX : Montant = 36,6 × (taux/0.60) — base v0.6.4 = la somme
          des lignes ∝ à l'allocation du rapport financier Unédic 2025
          (dérivation et exclusions : bloc CHOMAGE_MONTANT_REF_MD,
          constants.py). Un changement de taux touche TOUS les allocataires :
          proportionnel.
        - Canal DURÉE : delta = (durée − 18) × COUT_CHOMAGE_MARGINAL_MOIS_MD
          × (taux/0.60). Le mois MARGINAL ne concerne que la minorité qui
          épuise ses droits (~30 % des allocataires entrants) : son coût (~0,75 Md€/an
          par mois, ancre Unédic) est très inférieur au coût moyen 36,6/18 ≈
          2,0. L'ancienne formule comptait la durée deux fois (dans montant
          × durée/18 PUIS via un delta_duree additif ⇒ ~2,89 Md€/mois).

        Sources : Unédic 2025, OFCE 2023, INSEE 2024
        Réforme avril 2025 : 18 mois (<55 ans), 22.5 mois (55-56 ans), 27 mois (≥57 ans)
        """
        # Constantes de référence (réforme avril 2025) — source unique
        # constants.py, aux côtés de COUT_CHOMAGE_MARGINAL_MOIS_MD dont le
        # bloc de sourcing les cite (v0.6.3, revue : les séparer laissait la
        # dérivation du 0,75 orpheline de ses ancres).
        DUREE_REF = CHOMAGE_DUREE_REF_MOIS
        MONTANT_REF = CHOMAGE_MONTANT_REF_MD
        TAUX_REF = CHOMAGE_TAUX_REF

        # v0.6.3 : l'ex-clamp `if duree <= 0: duree = DUREE_REF` est SUPPRIMÉ —
        # il gardait une division legacy disparue, et réinterprétait en
        # silence une valeur absurde comme « statu quo ». Le domaine
        # (12-36 mois) est désormais porté par PARAM_DOMAINS, comme partout.
        duree = params.get('duree', DUREE_REF)
        degressivite = params.get('degressivite', False)

        # Tracker première année activation (pour impact Gini one-time)
        if not hasattr(self, '_chomage_params_prev'):
            self._chomage_params_prev = {'taux': TAUX_REF, 'duree': DUREE_REF, 'degressivite': False}

        # Compatibilité : Nouveau mode (taux %) ou Legacy mode (Md€).
        # `montant` = canal TAUX SEUL (la durée ne passe QUE par le canal
        # marginal ci-dessous) — il alimente aussi les impacts Gini/PA, qui
        # ont leur propre terme durée (gini_duree) : y laisser la durée
        # revenait à la compter deux fois là aussi.
        if 'taux_remplacement' in params:
            # Mode nouveau : Taux de remplacement % (0.45-0.80).
            # Le défaut est INATTEIGNABLE (le `in` ci-dessus le garantit)
            # mais il reste : le générateur du registre public dérive le
            # contrat de l'AST — `params[...]` publiait « requis (KeyError
            # si absent) », faux pour un paramètre optionnel (revue).
            taux_remplacement = params.get('taux_remplacement', TAUX_REF)
            cle_taux = 'taux_remplacement'  # nom du canal taux dans par_levier (engine/par_levier.py)
        else:
            # Mode legacy : Montant direct en Md€ (à durée de référence)
            taux_remplacement = TAUX_REF * (params.get('montant', MONTANT_REF) / MONTANT_REF)
            cle_taux = 'montant'
        montant = MONTANT_REF * (taux_remplacement / TAUX_REF)

        # Détecter si paramètres ont changé (première année activation)
        # IMPORTANT: Inclure dégressivité pour tracker son activation
        params_current = {'taux': taux_remplacement, 'duree': duree, 'degressivite': degressivite}
        reference = {'taux': TAUX_REF, 'duree': DUREE_REF, 'degressivite': False}
        precedent = self._chomage_params_prev
        self._chomage_params_prev = params_current

        def euros_allocations(taux, duree_mois, degressif):
            """(delta_montant, delta_duree) en Md€ pour des paramètres donnés —
            une seule écriture, lue pour l'année ET pour l'incrément ponctuel
            (v0.7.0). Dégressivité appliquée à la source (cf. ci-dessous)."""
            d_montant = (MONTANT_REF * (taux / TAUX_REF) - MONTANT_REF)
            # Mois marginal proportionnel au taux : les allocations du mois
            # supplémentaire sont versées au taux courant, pas au taux de réf.
            d_duree = (duree_mois - DUREE_REF) * COUT_CHOMAGE_MARGINAL_MOIS_MD \
                * (taux / TAUX_REF)
            if degressif:
                d_montant *= (CHOMAGE_DEGRESSIVITE_FACTEUR_HAUSSE
                              if d_montant > 0
                              else CHOMAGE_DEGRESSIVITE_FACTEUR_COUPE)
                d_duree *= (CHOMAGE_DEGRESSIVITE_FACTEUR_HAUSSE
                            if d_duree > 0
                            else CHOMAGE_DEGRESSIVITE_FACTEUR_COUPE)
            return d_montant, d_duree
        # Somme € des allocations, nommée une fois et consommée par la
        # dépense ET les canaux d'indice (PA, compétitivité). v0.6.3 (revue) :
        # la dégressivité s'applique À CETTE SOMME, pas à la seule dépense —
        # les 15 % d'économies supplémentaires qu'elle achète sont des
        # allocations que les ménages ne reçoivent pas. L'ancien câblage en
        # faisait un « free lunch » : du déficit gagné à coût distributif
        # strictement nul, la forme exacte que test_asu_no_free_lunch
        # interdit au handler voisin. (Une part de l'économie vient de
        # retours à l'emploi, déjà créditée séparément par impact_chomage —
        # aucune source ne publie la décomposition, le choix est déclaré.)
        # v0.6.4 (revue adverse, constat 27 + revues Altitude et passe 1) : la
        # dégressivité scale LES EUROS À LA SOURCE — delta_montant et
        # delta_duree portent le facteur, donc tout canal EN EUROS (dépense,
        # PA, compétitivité, Gini) l'hérite d'office ; le canal COMPORTEMENTAL
        # (incitation emploi, France Stratégie, plus bas) ne scale pas — voulu.
        # L'ancienne forme (facteur sur la seule somme delta_alloc) obligeait
        # chaque canal à se souvenir de l'appliquer : c'est ce qui a produit
        # DEUX FOIS le même free lunch (PA corrigé en v0.6.3, Gini en v0.6.4 —
        # la forme que test_asu_no_free_lunch interdit au handler voisin).
        # Le facteur se choisit PAR CANAL, sur le signe des euros de CE canal
        # (revue passe 1) : choisi sur la somme puis appliqué aux composantes,
        # il donnait au canal minoritaire d'une réforme à signes mixtes
        # (ex. taux ↑ + durée ↓) le facteur INVERSE de ce que les constantes
        # déclarent, et rendait le Gini discontinu (saut ~26 %) au point où la
        # somme change de signe. À signes égaux — tous les cas atteints par
        # l'UI et les scénarios — delta_alloc est inchangé.
        # ⚠️ DETTE NOMMÉE (non traitée ici, cf. backlog parent) : la
        # dégressivité SEULE reste non modélisée en euros — l'économie de
        # ~15 % sur le STOCK d'allocations n'a pas de source chiffrée dans ce
        # handler ; son seul effet émis (incitation emploi) est de surcroît
        # filtré par l'orchestrateur (has_macro_impact ne lit pas la clé
        # 'chomage') → activer la dégressivité sans toucher taux/durée est
        # aujourd'hui un no-op de bout en bout.
        delta_montant, delta_duree = euros_allocations(taux_remplacement, duree, degressivite)
        delta_alloc = delta_montant + delta_duree
        delta_spending = delta_alloc

        # === IMPACTS MACROÉCONOMIQUES ===
        # IMPORTANT : Impacts ONE-TIME uniquement (demande, effet niveau)
        # Évite cumul absurde sur 10 ans. v0.7.0 (lot B) : à un changement,
        # l'INCRÉMENT f(paramètres) − f(précédents) ; au premier changement
        # depuis la référence, f(paramètres) (f(référence) = 0, valeur
        # inchangée au bit) ; sans changement, 0.
        def effets_ponctuels(p):
            d_montant, d_duree = euros_allocations(p['taux'], p['duree'], p['degressivite'])
            # Gini (v0.6.4) : les DEUX canaux se pèsent sur LES MÊMES euros que
            # la dépense (delta_montant / delta_duree — interaction × taux et
            # dégressivité déjà DANS les euros, revue adverse constat 23),
            # chacun multiplié par son poids distributif : canal taux =
            # GINI_ALLOC_PAR_MD_EUR (lot 4 : euros d'allocations au classement
            # final de l'INSEE ; « OFCE 2023 », sans passage, retiré) ; canal durée
            # × GINI_DUREE_SURPOIDS — le même euro coupé frappe la cohorte fin
            # de droits, k fois plus bas (dérivation sourcée constants.py +
            # METHODOLOGIE § M35 ; ex-0,002/6 mois sans source). Signes :
            # couper (delta < 0) émet un Gini POSITIF (régressif) — symétrie
            # v0.6.3.
            gini_montant = GINI_ALLOC_PAR_MD_EUR * (-d_montant)
            gini_duree = GINI_DUREE_SURPOIDS * GINI_ALLOC_PAR_MD_EUR * (-d_duree)
            gini_p = gini_montant + gini_duree
            # Chômage : Incitation emploi via dégressivité (ONE-TIME)
            # Source: France Stratégie 2019, réforme assurance chômage 2019
            # Dégressivité + durée réduite → Incitation retour emploi rapide
            # Impact: -0.10 à -0.15 points (France Stratégie)
            # v0.6.3 (revue) : le canal durée devient SYMÉTRIQUE — la garde
            # `duree < DUREE_REF` le rendait unilatéral : couper des mois
            # gagnait un bonus d'emploi, en AJOUTER ne coûtait rien (la théorie
            # de la recherche d'emploi joue dans les deux sens : des droits plus
            # longs allongent les durées de recherche). Doctrine du projet :
            # symétrie par instrument, sauf source contraire — même arbitrage
            # que le barème d'âge des retraites (C1, v0.6.1).
            # Durée vs référence, dans les deux sens (nul à la référence)
            chomage_p = -0.0005 * (DUREE_REF - p['duree']) / 6  # 12m → -0.05 pt ; 24m → +0.05 pt
            # v0.6.4 (revue passe 1) : l'incitation dégressivité s'AJOUTE au
            # canal durée au lieu de l'ÉCRASER — l'ancienne branche `if
            # degressivite` remplaçait tout : durée 36 + dégressivité
            # basculait de +0,15 à −0,15 pt (0,30 pt de swing sur un booléen),
            # perdant la symétrie durée restaurée en v0.6.3.
            if p['degressivite']:
                chomage_p += -0.0015  # -0.15 points (France Stratégie)
            return gini_p, chomage_p

        if params_current == precedent:
            # Années suivantes : impacts déjà intégrés dans indices courants
            gini, impact_chomage = 0.0, 0.0
        elif precedent == reference:
            gini, impact_chomage = effets_ponctuels(params_current)
        else:
            (gini_apres, chomage_apres) = effets_ponctuels(params_current)
            (gini_avant, chomage_avant) = effets_ponctuels(precedent)
            gini, impact_chomage = gini_apres - gini_avant, chomage_apres - chomage_avant

        # Compétitivité : Léger (flexibilité marché du travail) — ONE-TIME
        # Règle : Baisse alloc = +0.0005 compétitivité (réforme Hartz IV).
        # v0.6.3 : sur le canal € TOTAL (taux ET durée) — la fin du double
        # comptage avait rendu ce canal inerte à la durée (même fuite que le
        # PA, attrapée en revue), alors que Hartz IV, sa justification
        # affichée, est précisément une réforme de DURÉE. À durée de
        # référence la formule est identique à l'ancienne. En INCRÉMENT (v0.7.0).
        def competitivite_alloc(p):
            d_montant, d_duree = euros_allocations(p['taux'], p['duree'], p['degressivite'])
            return -0.0005 * (d_montant + d_duree) / 5

        competitivite = self._effet_ponctuel('chomage_alloc_competitivite', params_current,
                                             competitivite_alloc)

        # Pouvoir d'achat (v0.6.8) : les allocations (taux ET durée) sont un
        # revenu des chômeurs — canal ``prestations``, au montant du budget,
        # chaque année (couper des mois de droits est un choc de revenu réel :
        # Unédic ex-post 18/12/2025, p. 10-11).
        impacts = {
            'depenses': delta_spending,
            'gini': gini,
            'competitivite': competitivite,
            'chomage': impact_chomage,
            'menages': canaux_menages(prestations=delta_spending),
            # Montant de chaque levier sur le solde (engine/par_levier.py) : les deux canaux,
            # dégressivité comprise (sans clé propre) ; le taux prend le nom du mode lu ci-dessus.
            'par_levier': {cle_taux: 0.0 - delta_montant, 'duree': 0.0 - delta_duree},
        }
        _log_debug(self.debug_logs, f"Y{year}: Chômage - taux={taux_remplacement*100:.0f}%, durée={duree}m, montant={montant:.1f}Md€, delta={delta_spending:.1f}Md€")
        return delta_spending, 0, impacts

    def _apply_asu(self, measure: Dict, params: Dict, year: int, gdp: float,
                   inflation: float, unemployment: float) -> Tuple[float, float, ImpactsDict]:
        """Allocation sociale unique (ASU) — v0.6.1, items I22 à I26.

        CE QUE LA RÉFORME EST, d'après la seule évaluation administrative
        publiée : Assemblée nationale, commission des affaires sociales,
        mission « flash » sur l'opportunité et les modalités de la création
        d'une allocation sociale unique, rapporteures N. Colin-Oesterlé et
        S. Runel, juillet 2025, restituant les chiffrages DREES + Igas
        (modèle Ines) de juin 2024. Trois faits en découlent, et ils
        contredisent point par point le modèle de la v0.5.1 :

        1. PÉRIMÈTRE — « une harmonisation des bases de ressources et une
           évolution des barèmes » plutôt qu'« une création d'allocation
           unique » ; en clair : RSA + prime d'activité + APL, via un revenu
           social de référence. Les prestations familiales n'y sont pas
           (même position chez F. Lenglart : « unifier […] et non pas les
           fusionner »). Le handler les fusionnait, et les chiffrait à un
           montant supérieur de 60 % à leur valeur réelle (32,3 Md€ de
           prestations familiales) : deux erreurs en une, le champ ET le
           montant. Chiffres exacts : constants.py § ASU.
        2. SIGNE — les scénarios chiffrés valent 0 (variante à coût
           constant) ou +2 Md€/an de COÛT (variantes +2 Md€ pérennes).
           Aucun ne produit d'économie. Le curseur de plafonnement pilote
           donc désormais cet EFFORT, entre les deux seules valeurs que la
           source publie.
        3. TRANSITION — « un coût cumulé de 2 à 13,4 milliards d'euros »
           sur quatre ans, « hors hausse du taux de recours (2,4 milliards
           d'euros d'après DGALN) ». Réduire le non-recours AUGMENTE la
           dépense : le moteur en faisait un gain redistributif gratuit.

        CE QUI RESTE UNE ÉCONOMIE, ET LA SEULE : la gestion. Elle est bornée
        par l'arithmétique (Cour des comptes, communication au Sénat de
        janvier 2026 : la gestion de TOUTE la branche famille vaut environ
        3 Md€ ; sur RSA + prime d'activité + APL la masse mobilisable est de
        0,8 à 1,0 Md€/an). La valeur retenue, 0,3 Md€/an, est une DÉRIVATION
        assumée : la mission parlementaire déclare explicitement que « les
        moyens à la disposition des rapporteurs durant cette mission n'ont
        pas permis d'en estimer précisément le montant ».

        CE QUI EST SUPPRIMÉ, ET POURQUOI — aucune valeur n'est remplacée par
        une autre valeur : les canaux sont RETIRÉS.
        - Effet emploi et bonus d'incitation au travail. Cour des comptes
          2026, chapitre 3, dont le titre est « Des effets significatifs sur
          les revenus des ménages modestes mais pas d'effets observables sur
          l'emploi » ; l'étude sous-jacente est celle de l'Institut des
          politiques publiques d'octobre 2023, commandée par la Cour. Un
          dispositif de 10,6 Md€ et 4,81 millions de bénéficiaires ne produit
          aucun effet emploi mesurable : il est exclu qu'une refonte de
          barèmes en produise un.
        - Effet de compétitivité : aucune source ne le chiffre.
        - Économie de fraude structurelle : le résiduel de fraude qualifiée
          est déjà porté par le curseur « Fraude sociale » (contrat
          anti-double-comptage `_phasing.asu_phasing`), et la masse
          d'anomalies CAF invoquée mélange des indus ET des rappels dus aux
          allocataires, dont la détection AUGMENTE la dépense (Cour des
          comptes, certification des comptes de la sécurité sociale 2024).
        - Économie de « doublons » : sa source ne désignait aucun organisme
          existant.

        Détail complet des sources, URL comprises, et motif de chaque
        retrait : constants.py, section « CALIBRATION ALLOCATION SOCIALE
        UNIQUE ».

        Paramètres
        ----------
        asu_activation : 0/1 — 0 = système actuel, tout impact nul.
        asu_plafonnement : 0,50 à 0,70 — niveau du plafond en part du SMIC
            net. Borné (jamais extrapolé) par `asu_plafonnement_borne`.

        Conventions du moteur respectées ici
        ------------------------------------
        - `delta_spending` POSITIF = surcoût (le handler en produit
          désormais, c'est tout l'objet du lot) ;
        - `gini` est un effet de NIVEAU : le moteur le CUMULE
          (`gini_cible_cumul += …`). Émettre le même delta chaque année en
          ferait un flux perpétuel — une réforme de barème déplace le niveau
          des transferts UNE FOIS. Le Gini émet donc l'INCRÉMENT de montée
          en charge, dont la somme vaut exactement le niveau atteint, et zéro
          une fois le régime permanent atteint ;
        - le canal ménages (``menages``, v0.6.8) émet au contraire le NIVEAU
          du transfert de l'année : l'indice RDB-moteur le lit en niveau.
        """
        # CONTRAT (cf. docs/MEASURE_REGISTRY.md) : asu_activation /
        # asu_plafonnement sont lus ici depuis `params` = mesures['asu']
        # (source canonique, IDENTIQUE à celle lue par
        # _phasing.asu_is_active — le prédicat booléen anti-double-comptage
        # consommé par _apply_prestations_indexation et, via asu_phasing,
        # par la fraude sociale). v0.6.3 : la COHÉRENCE sous la porte de
        # finitude est rétablie CÔTÉ PRÉDICAT — asu_is_active traite
        # désormais une activation non finie comme INACTIVE, exactement ce
        # que la porte fait ici (clé NaN retirée → défaut 0 → early return).
        # Avant : ASU fantôme — ce handler n'émettait rien pendant que la
        # fraude amputait son gisement de 30 % (~2 Md€/an effacés sans log).
        activation = params.get('asu_activation', 0)
        plafonnement = asu_plafonnement_borne(
            params.get('asu_plafonnement', ASU_PLAFONNEMENT_DEFAUT))

        if activation == 0:
            return 0.0, 0.0, {}

        # === MONTÉE EN CHARGE (4 ans) — source unique partagée ===
        # Même calendrier que l'anti-double-comptage côté fraude_sociale
        # (cf asu_phasing). L'INCRÉMENT sert aux effets de NIVEAU.
        # Horloge de l'ASU (v0.7.0).
        origine = self._origine('asu')
        phasing = asu_phasing(self.mesures, year, origine)
        increment = phasing - asu_phasing(self.mesures, year - 1, origine)

        effort = asu_effort_perenne_md_eur(plafonnement)

        # === BUDGET ===
        # Pérenne : l'effort de la réforme, NET de l'économie de gestion,
        # tous deux montant en charge sur le même calendrier — et PLANCHÉ à
        # zéro par la source unique `asu_solde_perenne_md_eur` (v0.6.1, lot 7).
        # Sans ce plancher, tout plafond sous 53 % du SMIC — dont le premier
        # cran du curseur — dégageait un gain net PERMANENT de 0,3 Md€/an :
        # l'économie de gestion dérivée y dépassait l'effort interpolé, alors
        # que la variante officielle la moins coûteuse (« à coût constant »)
        # a un solde pérenne EXACTEMENT nul. Motif complet : constants.py.
        # Coût de l'année via LA porte de composition (constants.py,
        # v0.6.3) : transition (4 ans) + recours pérenne (2,4 Md€/an DGALN
        # montée avec le phasing — le chiffrage de la mission flash se
        # déclare lui-même « hors hausse du taux de recours », l'ajouter
        # COMPLÈTE la source, détail bloc I22/I26) + solde de barème phasé.
        # Le handler ne compose plus les trois conventions temporelles à la
        # main — c'était le piège relevé en revue type-design.
        cout = asu_cout_annuel_md_eur(plafonnement, year, phasing, origine)
        delta_spending = cout.total
        delta_revenue = 0.0

        impacts = {
            'depenses': delta_spending,
            'recettes': delta_revenue,
            'description': (
                f"ASU plafond {plafonnement:.0%} SMIC — périmètre "
                f"{ASU_PERIMETRE_MD_EUR:.0f} Md€ (RSA + prime d'activité "
                f"+ APL), effort pérenne {effort:.1f} Md€/an"
            ),
        }

        # === POUVOIR D'ACHAT ===
        # Reconstitution depuis le scénario bis DREES/Igas : 4,6 millions de
        # gagnants à +110 €/mois moins 2,9 millions de perdants à
        # -110 €/mois font un transfert net d'environ +2,3 Md€/an,
        # c'est-à-dire, par construction, l'effort budgétaire lui-même.
        # L'effet sur le revenu disponible agrégé vaut donc l'effort
        # rapporté au RDB — et il est NUL à coût constant, où la réforme
        # compte 4,0 millions de perdants pour 3,9 millions de gagnants.
        # v0.6.3 : le recours résorbé est lui aussi un transfert aux ménages
        # (des prestations DUES atteignent enfin leurs titulaires) — même
        # convention comptable transfert/RDB que l'effort, et même borne
        # Gini (cf. bloc GINI ci-dessous : une première version de ce
        # commentaire refusait le Gini au motif d'une « borne DREES dérivée
        # du barème » — FAUX, la borne est le majorant théorique C = −1,
        # dont le domaine est « tout transfert net vers le bas » ; le
        # recours y a même le titre le plus fort : zéro perdant, concentré
        # en bas par construction — ce sont les études DREES du non-recours).
        # v0.6.8 : canal ``prestations`` en NIVEAU de l'année — l'effort phasé
        # plus le recours de l'année (le coût de bascule n'est pas un revenu
        # des ménages) ; l'indice RDB-moteur le lit chaque année. L'ancienne
        # ligne émettait l'incrément de ce même transfert / 1 380 Md€, à 50 %
        # dès 2027 (atténuation calendaire de l'ancien indice).
        impacts['menages'] = canaux_menages(prestations=effort * phasing + cout.recours)

        # === GINI ===
        # AUCUNE source ne publie l'effet Gini de l'ASU (les scénarios
        # officiels donnent un taux de pauvreté). Lot 4 (arbitrage du
        # mainteneur) : coefficient des prestations ciblées de l'INSEE au
        # classement final (GINI_SOLIDARITE_PAR_MD, la famille que l'ASU
        # fusionne) × le transfert net, au lieu de la borne théorique C = −1
        # (majorant délibéré jusqu'ici). v0.6.3 (revue) : l'euro de RECOURS
        # entre dans le transfert au même titre que l'euro de barème — c'est
        # un transfert net vers le bas, PAYÉ au budget (2,4 Md€/an pérennes) ;
        # appliquer la règle quand elle CHARGE le programme (budget, PA) et la
        # retenir quand elle le CRÉDITE aurait été l'asymétrie. Limite de sens
        # non établi (constants.py, ASU_GINI_BORNE_PAR_MD_EUR).
        impacts['gini'] = (GINI_SOLIDARITE_PAR_MD
                           * (effort + asu_cout_recours_md_eur(1.0))
                           * increment)

        _log_debug(self.debug_logs,
                   f"Y{year}: ASU plaf={plafonnement:.0%} - phasing={phasing:.0%}, "
                   f"effort={effort:.2f}Md€, transition={cout.transition:.2f}Md€, "
                   f"recours={cout.recours:.2f}Md€, total={delta_spending:+.2f}Md€")

        return delta_spending, delta_revenue, impacts

    # =======================================================================
    # NOUVELLES MESURES 2026 (PLF/PLFSS)
    # =======================================================================

    def _apply_abattement_retraites(self, measure: Dict, params: Dict, year: int,
                                     gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, ImpactsDict]:
        """
        Réforme abattement fiscal sur pensions de retraite

        Système actuel (2025):
        - Abattement 10% sur pensions
        - Plancher: 450€ par personne
        - Plafond: 4399€ par foyer fiscal

        Réforme PLF 2026 (rejetée en commission):
        - Abattement forfaitaire: 2000€ par personne
        - Sans plafond (sauf montant brut pension)

        Impact budgétaire: +1.2 Md€ (2026) → +4 Md€/an (régime permanent)
        Population: 13.4M foyers retraités, 50% concernés

        Sources: PLF 2026, DGFiP, France Stratégie 2025
        """
        reforme = params.get('reforme_active', 0)  # 0 = système actuel, 1 = réforme 2000€
        phasing = 0.0

        # === BUDGET IMPACT ===
        if reforme == 1:
            # Phasing progressif sur 2 ans (montée en charge administrative),
            # horloge du levier (v0.7.0) : 1 = première année d'application.
            year_idx = year - self._origine('abattement_retraites') + 1
            if year_idx <= 0:
                phasing = 0.0
            elif year_idx == 1:  # 2026
                phasing = 0.3  # +1.2 Md€
            else:  # 2027+
                phasing = 1.0  # +4 Md€

            delta_revenue = 4.0 * phasing  # Positif = gain fiscal (plus d'impôts collectés)
        else:
            delta_revenue = 0

        # === MACRO IMPACTS ===

        # Gini: ONE-TIME (first year only)
        # Réforme = hausse impôts retraités aisés = LÉGÈREMENT PROGRESSIF
        # Mais 10% plus riches = 60% du gain = distribution inégale
        # Légèrement progressif (taxe les riches) ; en INCRÉMENT (v0.7.0).
        # Lot 4 (méthode unique) : recette de régime permanent (4 Md€) × le
        # coefficient à plage publiée GINI_ABATTEMENT_RETRAITES_PAR_MD
        # (constants.py § CANAUX GINI : la source chiffre la suppression, le
        # levier décrit le forfait, limite déclarée) ; jusqu'ici −0,004
        # forfaitaire, sans source (−0,001 par Md€, deux fois la borne
        # arithmétique d'un prélèvement).
        params_tracking = {'reforme': reforme}
        def _effet_abattement_retraites(p):
            return GINI_ABATTEMENT_RETRAITES_PAR_MD * 4.0 if p['reforme'] == 1 else 0.0

        gini = self._effet_ponctuel('abattement_retraites', params_tracking, _effet_abattement_retraites)

        # Competitiveness: No direct impact
        competitivite = 0

        impacts = {
            'recettes': delta_revenue,  # Positif = gain fiscal
            'gini': gini,
            'competitivite': competitivite,
            # IR des retraités (v0.6.8) : prélèvement direct sur les ménages.
            'menages': canaux_menages(prelevements_directs=delta_revenue),
        }

        _log_debug(self.debug_logs,
            f"Y{year}: Abattement retraites - Réforme {'ACTIVE' if reforme == 1 else 'INACTIVE'}, "
            f"Phasing {phasing*100:.0f}%, Recettes {delta_revenue:+.1f}Md€"
        )

        return 0, delta_revenue, impacts

    def _apply_prestations_indexation(self, measure: Dict, params: Dict, year: int,
                                       gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, ImpactsDict]:
        """
        Indexation des prestations sociales (hors pensions de retraite)

        Prestations concernées (90 Md€ en 2025, l'ancienne catégorie
        `minima_sociaux` ; assiette EN ATTENTE, sous-masse de la ligne des aides
        sociales, en euros de l'année depuis v0.6.7) :
        - RSA: 12 Md€
        - APL (aides au logement): 15 Md€
        - Allocations familiales: 50 Md€
        - Autres prestations: 13 Md€

        Indexation par défaut: 100% de l'inflation
        Gel (PLFSS 2026): 0% → économies 2-3 Md€

        CONDITION: Seulement si ASU NON activée
        (Si ASU activée, elle suit automatiquement le SMIC)

        Sources: PLFSS 2026, OFCE 2024, IPP 2023, DREES
        """
        # CONTRAT: taux_indexation est un coefficient (1.0 = 100% inflation, 0 = gel total),
        # PAS un taux d'inflation cible (0.02, 0.025...).
        indexation = params.get('taux_indexation', 1.0)

        # Anti-double-comptage : le périmètre de l'ASU (39 Md€ : RSA + prime
        # d'activité + APL) est un SOUS-ENSEMBLE de cette base de 90 Md€ —
        # et non son égal, comme l'écrivaient la v0.5.1 et la v0.6.0. On
        # neutralise quand même EN TOTALITÉ : c'est le choix CONSERVATEUR
        # (il ne peut qu'ôter des économies à un scénario qui cumule les deux
        # leviers, jamais lui en offrir), et re-baser le levier d'indexation
        # est un chantier distinct que le lot ASU v0.6.1 n'a pas audité.
        # Prédicat = SOURCE UNIQUE `mesures['asu']`, PAS `params['asu_active']`
        # (jamais propagé → garde inerte ex. lr_2027). Cf. `asu_is_active`.
        if asu_is_active(self.mesures):
            # ASU suit le SMIC → pas d'indexation séparée
            _log_debug(self.debug_logs,
                f"Y{year}: Prestations indexation - INACTIVE (ASU activée)"
            )
            return 0, 0, {}

        # === BUDGET IMPACT ===
        indexation_ref = INDEXATION_PLEINE  # Référence: indexation complète

        # Érosion composée : chaque revalorisation multiplie la masse de
        # prestations par r(δ, π) = (1 + (1 − δ)π) / (1 + π) relativement à la
        # masse pleinement revalorisée (ratio exact v0.6.10, contre-audit V2-03 ;
        # jusqu'en v0.6.9, 1 − δπ au premier ordre).
        # SYMETRIQUE (aligné sur les retraites, revue 2026-08-04) : sous-
        # indexation = économie, sur-indexation = surcoût miroir — le gate de
        # signe historique (`delta_indexation > 0`) rendait la sur-indexation
        # budgétairement gratuite alors que Gini et PA y répondaient déjà.
        #
        # v0.6.7 (audit Codex, bloc B constat 2, lot 2) : produit des
        # revalorisations RÉELLEMENT écoulées, chacune à l'inflation de SON
        # année — l'ancienne écriture (1 - δ·π_t)^k réécrivait tout l'écart passé
        # à l'inflation du jour (gel total : −1,80 Md€ en 2027 à π = 2 %, 0,00 en
        # 2028 à π = 0).
        # v0.6.7 (lot 3C) : même convention que les pensions
        # (`_ecart_revalorisations`) — assiette = masse NOMINALE de la catégorie
        # `minima_sociaux` de l'année (90 Md€ en 2025 : RSA, prime d'activité,
        # APL, prestations familiales) au lieu de 90 Md€ figés en euros 2025, et
        # première revalorisation dès POLICY_START_YEAR (2026 valait 0 : un gel
        # voté pour 2026 ne rapportait rien en 2026). Dix revalorisations au plus
        # (PRESTATIONS_REVALORISATIONS_MAX, l'ancien plafond « 10 ans »), sans
        # plateau de cohortes : un barème sous-indexé le reste pour tous les
        # bénéficiaires.
        # Release E (gel d'une année) : coefficient de chaque revalorisation
        # écoulée, comme les pensions (aucun rattrapage au retour à 1).
        deltas = self._deltas_revalorisations('prestations_indexation_revalorisations', year,
                                              indexation_ref - indexation)
        ecart = self._ecart_revalorisations(indexation_ref - indexation, year, inflation,
                                            PRESTATIONS_REVALORISATIONS_MAX,
                                            self.base_params['inflation_base'],
                                            self._origine('prestations_indexation'), deltas)
        # Assiette EN ATTENTE (question Q3) : assiette_desindexation_minima_en_attente.
        masse, base_2025 = self.assiette_desindexation_minima_en_attente()
        delta_spending = -masse * ecart  # <0 économie, >0 surcoût

        # === MACRO IMPACTS ===

        # Gini (lot 4, méthode unique, constants.py § CANAUX GINI) : coefficient
        # des prestations ciblées de l'INSEE (GINI_SOLIDARITE_PAR_MD) × écart EN
        # EUROS — les prestations non versées (ou versées en plus), en euros de
        # 2025 : l'écart de niveau appliqué à la masse de 2025 de la catégorie
        # (l'unité de Y), hors prix et hors croissance. Émis en INCRÉMENT : le
        # cumul vaut l'effet de l'écart atteint ; un gel d'une année garde
        # exactement l'écart qu'il laisse.
        # Jusqu'au lot 4 : +0,008 pour 10 points de sous-indexation (« OFCE
        # 2024 », passage non retrouvé), sans lien avec les euros — un gel d'un an
        # (≈ 1,4 Md€) émettait autant qu'un retrait de 10 Md€, six fois la borne
        # arithmétique ; puis la part min(k, N)/N au retour au calendrier.
        versement = -base_2025 * ecart

        def _effet_prestations_indexation(p):
            return GINI_SOLIDARITE_PAR_MD * p['versement']

        gini = self._effet_ponctuel('prestations_indexation', {'versement': versement},
                                    _effet_prestations_indexation)

        # Pouvoir d'achat (v0.6.8) : l'écart de revalorisation EST le revenu
        # retiré (ou rendu) aux allocataires — canal ``prestations``, au
        # montant du budget. L'ancien « −0,3 % par 10 points », réémis chaque
        # année, composait un niveau en croissance.

        # Competitiveness: No direct impact
        competitivite = 0

        impacts = {
            'depenses': delta_spending,
            'gini': gini,
            'competitivite': competitivite,
            'menages': canaux_menages(prestations=delta_spending),
        }

        _log_debug(self.debug_logs,
            f"Y{year}: Prestations indexation - Taux {indexation*100:.0f}%, "
            f"Inflation {inflation*100:.1f}%, Écart de niveau {ecart*100:.2f} %, "
            f"Économies {-delta_spending:+.1f}Md€"
        )

        return delta_spending, 0, impacts
