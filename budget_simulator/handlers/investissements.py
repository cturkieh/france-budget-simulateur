"""Section 5 — Investissements stratégiques.

Mesures couvertes :
- ``education`` : budget Éducation nationale (PLF 2025 base 64,5 Md€), recrutements
  enseignants, hausses salariales. Effet capital humain progressif sur 7 ans.
- ``transition_ecologique`` : investissements verts, primes rénovation, taxe
  carbone. Effet innovation verte progressif sur 4 ans (Porter Hypothesis).
- ``recherche_publique`` : R&D publique (base 10 Md€ hors CIR). Effet innovation
  progressif sur 5 ans (élasticité OECD 0.17).

Convention d'application :
- Effet ``competitivite`` PROGRESSIF (capital humain / innovation = long terme),
  pas gated sur ``years_elapsed == 0`` mais avec un ``phasing`` croissant.
- Effet ``gini`` (et compétitivité de la taxe carbone) PONCTUEL, émis au
  changement de paramètres par ``self._effet_ponctuel(<clé>, params, effet)``,
  en INCRÉMENT depuis v0.7.0.
- Pouvoir d'achat (v0.6.8, arbitrage du mainteneur) : la dépense publique
  (budget, investissement, rénovation, recherche) n'a AUCUN effet direct, elle
  passe par la croissance. Deux canaux ménages seulement : la paie des
  enseignants (``remunerations_publiques``) et la taxe carbone
  (``prelevements_indirects``, via les prix). Règle unique de la paie publique
  (arbitrages du mainteneur du 17/11/2026, ``engine/paie_publique.py``) : la
  revalorisation des enseignants en place et les postes d'enseignants (un
  service individuel, compté comme un prix) sont émis au même canal, au coût
  employeur ; leur part versée aux agents prend le traitement des transferts,
  le reste revient aux administrations (taux de retour des enseignants, le
  même pour les hausses et les postes) ; le budget de la mission reste au
  traitement de l'investissement productif. Les primes de rénovation sont des aides à l'investissement,
  hors du RDB au sens de l'INSEE.
- Effet ``recettes`` (transition_ecologique uniquement) : taxe carbone récurrente.
  Le retour fiscal propre de l'investissement (0 puis 5 puis 8 %) est retiré au
  lot 2 : double compte avec l'élasticité des recettes au PIB, références
  introuvables (voir le handler).
- Voir docs/METHODOLOGIE.md § "Effets NIVEAU vs FLUX" pour le contrat de gating.

Sources principales :
- Hanushek & Woessmann 2015, OECD Education at a Glance 2024, UK Gov K4D HDR 2018,
  Harvard Aghion et al. (éducation).
- IMF 2023 "Green Innovation and Diffusion", Porter & van der Linde 1995, CAE 2023,
  France Stratégie 2023 (transition écologique).
- OECD 2017 "Impact of Public R&D Expenditure", Oxford Academic 2021,
  Guellec & Van Pottelsberghe 2004, France Stratégie 2023 (recherche publique).

Le mixin accède à ``self.debug_logs`` et ``self._effet_ponctuel``,
attribut/méthode d'instance de ``BudgetSimulatorV45``.
"""
from typing import TYPE_CHECKING, Dict, Tuple

from ..constants import (
    BASE_REMUNERATIONS_ENSEIGNANTS_MD_EUR,
    COUT_POSTE_ENSEIGNANT_EUR,
    CARBONE_PRIX_REFERENCE_EUR_T,
    GINI_RENOVATION_PAR_MD_EUR,
    GINI_TAXE_CARBONE_PAR_EUR_TONNE,
    PART_MENAGES_COMPOSANTE_CARBONE,
)
from .._logging import _log_debug
from ..engine.paie_publique import repartir_postes
from .efficience import FP_EFFECTIFS_ANNEE_CIBLE, _fp_effectifs_annees_de_rampe, premiere_annee_de_mandat
from ._phasing import _year_phasing
from ._types import ImpactsDict, canaux_menages


# Idiome mixin-self typing : NE PAS factoriser dans _types.py (casse la
# liaison self mypy + risque MRO). Réplication volontaire 7×. Cf Lot D.
if TYPE_CHECKING:
    from ._types import _SimulatorState

    _MixinBase = _SimulatorState
else:
    _MixinBase = object


class InvestissementsMixin(_MixinBase):
    """Handlers Section 5 — Investissements stratégiques."""

    def _apply_education(self, measure: Dict, params: Dict, year: int, gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, ImpactsDict]:
        """Éducation nationale. PLF 2025 : 64,5 Md€ mission enseignement scolaire.

        SOURCES EMPIRIQUES COMPÉTITIVITÉ (IMD Infrastructure pilier) :
        - Hanushek & Woessmann (2015) : +1 écart-type qualité éducation = +2 pts croissance PIB/an sur 40 ans
        - OCDE (2024) : +1 pt % PIB éducation = +0.34-0.76% croissance PIB/capita long terme
        - UK Gov (2018) : réforme qualité 20 ans = +5% PIB cumulé
        - Harvard (Aghion et al.) : éducation supérieure = canal principal croissance OECD

        CALIBRAGE : +15 Md€ éducation = +0.10 compétitivité (progressif sur 7 ans)
        L'éducation représente 5% du poids IMD (pilier Infrastructure → sous-facteur Éducation)

        Sources: Hanushek & Woessmann 2015, OECD Education at a Glance 2024,
                 UK Gov K4D HDR 2018, Harvard Aghion et al.
        """
        budget = params.get('budget', 65)  # PLF 2025 : 64,5 Md€ mission enseignement scolaire
        teachers = params.get('enseignants', 0)
        salaries = params.get('salaires', 0)

        # Postes d'enseignants (v0.7.0, lot D ; règle 8 de l'audit des unités,
        # symétrie des rampes) : en mode CADRE, la cible est un STOCK atteint par
        # la même rampe de mandat que les effectifs de la fonction publique
        # (handlers/efficience.py) — un cinquième par an de 2028 à 2032 pour un
        # programme qui commence en 2028. Mode historique : stock entier dès 2026,
        # comme en v0.6.11.
        postes = teachers
        if teachers and self._mode_cadre():
            premiere = premiere_annee_de_mandat(self._origine('education'))
            postes = (teachers * _fp_effectifs_annees_de_rampe(year, premiere)
                      / (FP_EFFECTIFS_ANNEE_CIBLE - premiere + 1))

        cout_postes = postes * COUT_POSTE_ENSEIGNANT_EUR / 1e9
        delta_spending = (budget - 65) + cout_postes + salaries * 0.01 * BASE_REMUNERATIONS_ENSEIGNANTS_MD_EUR

        if delta_spending == 0 and teachers == 0 and salaries == 0:
            return 0, 0, {}

        # Horloge du levier (v0.7.0).
        years_elapsed = max(0, year - self._origine('education'))

        # === POUVOIR D'ACHAT (v0.6.8) ===
        # La revalorisation des enseignants en place est un revenu direct
        # (canal ``remunerations_publiques``, au coût de l'année) ; le budget
        # passe par la croissance. Ce montant est aussi la part que la croissance
        # prend au traitement des transferts (lot 5b).
        # Règle unique de la paie publique (engine/paie_publique.py, arbitrages
        # du mainteneur du 17/11/2026) : un poste d'enseignant est un service
        # individuel (méthode « output » de l'Insee pour l'éducation), compté
        # comme un prix — au même canal qu'une revalorisation du même coût, au
        # même taux de retour (TAUX_RETOUR_PAIE_ENSEIGNANTS).
        revalorisation_salaires = salaries * 0.01 * BASE_REMUNERATIONS_ENSEIGNANTS_MD_EUR
        prix_postes, volume_postes = repartir_postes('education', cout_postes)

        # === COMPÉTITIVITÉ : EFFET CAPITAL HUMAIN (PROGRESSIF LONG TERME) ===
        # Éducation = investissement dans le capital humain (effet différé 5-15 ans)
        # IMD classe l'éducation dans le pilier Infrastructure (5% du score total)
        #
        # CALIBRAGE EMPIRIQUE :
        # - Hanushek & Woessmann : +1 écart-type qualité = +2 pts croissance/an
        # - OECD : +1% PIB éducation → +0.34% à +0.76% croissance PIB/capita
        # - Notre coefficient : 0.001 par Md€ × phasing (effet retardé)
        #
        # Phase-in : Capital humain = très long terme (génération étudiants)
        #   Année 1-2: 10%, Année 3-4: 30%, Année 5-6: 60%, Année 7+: 100%
        #   (formation d'une cohorte = 3-7 ans minimum)

        if years_elapsed <= 1:
            phasing_edu = 0.1
        elif years_elapsed <= 3:
            phasing_edu = 0.3
        elif years_elapsed <= 5:
            phasing_edu = 0.6
        else:
            phasing_edu = 1.0

        # Coefficient calibré : 0.001 par Md€ (élasticité OECD moyenne 0.5, ajustée)
        # +15 Md€ → +0.015 compétitivité après maturation complète
        delta_budget = budget - 65
        competitivite_budget = delta_budget * 0.001 * phasing_edu

        # Bonus enseignants : qualité > quantité (Hanushek)
        # +10k enseignants avec meilleurs salaires = meilleure qualité
        competitivite_teachers = 0.0005 * (postes / 1000) * phasing_edu
        competitivite_salaires = 0.0003 * salaries * phasing_edu  # Attractivité métier

        competitivite = competitivite_budget + competitivite_teachers + competitivite_salaires

        # === GINI : ZÉRO PAR CONSTRUCTION DE L'INDICATEUR (v0.6.1, item I27) ===
        # L'indice publié est le Gini du NIVEAU DE VIE (revenu disponible par
        # unité de consommation, définition INSEE). Une dépense d'éducation est
        # un transfert EN NATURE : elle n'entre pas dans le revenu disponible.
        # L'effet mécanique direct est donc exactement nul — par PÉRIMÈTRE de
        # l'indicateur, pas par oubli du modèle.
        #
        # Le zéro est émis EXPLICITEMENT, et c'est le cœur de la correction :
        # tant que la clé était absente, la mesure retombait dans un fallback
        # générique de engine/micro_impacts.py qui retranchait 0,04 × (dépense
        # / PIB) — coefficient sans aucune source, appliqué UNIQUEMENT aux
        # hausses (une coupe d'éducation émettait 0, avantage silencieux aux
        # programmes de coupe) et RÉPÉTÉ chaque année dans un agrégateur
        # cumulatif. Cf. constants.py § CANAUX GINI pour les sources et l'ordre
        # de grandeur sur l'indicateur ÉLARGI, qui n'est pas celui du site.
        gini = 0.0

        impacts = {
            'depenses': delta_spending,
            'gini': gini,
            'competitivite': competitivite,
            'menages': canaux_menages(remunerations_publiques=revalorisation_salaires + prix_postes),
            # Montant de chaque levier sur le solde (engine/par_levier.py) : les trois termes de la dépense ci-dessus.
            'par_levier': {
                'budget': 0.0 - (budget - 65),
                'enseignants': 0.0 - cout_postes,
                'salaires': 0.0 - salaries * 0.01 * BASE_REMUNERATIONS_ENSEIGNANTS_MD_EUR,
            },
        }
        if volume_postes:
            impacts['emplois_publics'] = volume_postes

        _log_debug(self.debug_logs,
            f"Y{year}: Éducation - Budget {budget:.0f} Md€ (Δ{delta_budget:+.1f}), "
            f"Enseignants {teachers:+.0f}, Salaires +{salaries}%, "
            f"Phasing {phasing_edu*100:.0f}%, Compét {competitivite:+.4f}")

        return delta_spending, 0, impacts

    def _apply_transition_ecologique(self, measure: Dict, params: Dict, year: int, gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, ImpactsDict]:
        """Transition écologique : investissements verts, rénovation, taxe carbone.

        SOURCES EMPIRIQUES COMPÉTITIVITÉ (IMD Infrastructure technologique) :
        - IMF Staff Discussion Notes (2023) : Green innovation → productivité + compétitivité
        - Porter Hypothesis (confirmé empiriquement) : régulation environnementale bien conçue
          → innovation → gains compétitivité (compensation effect)
        - ScienceDirect (2024) : Environmental regulation + market competition = green innovation
        - EIB (2024) : Digital + green transition = positive effect on firm performance
        - Nature (2023) : Main burden transition = R&D investment → green sector productivity

        CALIBRAGE : +20 Md€ transition = +0.015 compétitivité (progressif sur 4 ans)
        L'infrastructure technologique représente 5% du poids IMD

        Sources: IMF 2023 "Green Innovation and Diffusion",
                 Porter & van der Linde 1995, CAE 2023, France Stratégie 2023
        """
        investment = params.get('investissement', 0)
        # SOURCE UNIQUE du prix de référence : cinq littéraux du même prix
        # cohabitaient ici (valeur par défaut, recettes, Gini, pouvoir d'achat,
        # compétitivité) — un recalibrage de la référence n'en aurait atteint
        # qu'une partie.
        carbon_tax = params.get('taxe_carbone', CARBONE_PRIX_REFERENCE_EUR_T)
        renovation = params.get('renovation', 0)

        delta_spending = investment + renovation

        # Recettes taxe carbone : ~6 Md€ pour 100€/tCO2, proportionnel
        # Référence : CARBONE_PRIX_REFERENCE_EUR_T = statu quo (composante
        # carbone française gelée depuis 2018), donc delta = (taxe - réf) * 0.06
        recettes_carbone = (carbon_tax - CARBONE_PRIX_REFERENCE_EUR_T) * 0.06
        delta_revenue = recettes_carbone
        # Horloge du levier (v0.7.0) : phasage de la compétitivité verte à partir
        # de la 1ʳᵉ année d'application.
        ecoulees = year - self._origine('transition_ecologique')
        # RETOUR FISCAL PROPRE RETIRÉ (lot 2, arbitrage du mainteneur du
        # 15/11/2026). Le levier ajoutait à ses recettes 0 %, puis 5 %, puis 8 %
        # de sa dépense (« retours fiscaux » des emplois et de l'activité induits),
        # avec deux références qui ne portent pas ce chiffre : OCDE, « Getting
        # Infrastructure Right » (édition 2017, un cadre de gouvernance : aucun taux
        # de retour fiscal ; aucune édition 2021 trouvée) et « Cour des comptes
        # 2023, retour TVA 8-10 % » (introuvable). Surtout, c'était un double
        # compte : les recettes du moteur suivent déjà le PIB nominal, élasticité
        # 1,0 (engine/revenues.py), et ce canal porte précisément les impôts et
        # cotisations de l'activité induite ; ni l'investissement des collectivités
        # ni la recherche ne recevaient ce surplus. Désormais un euro
        # d'investissement public reçoit le même retour, celui de l'élasticité,
        # quel que soit le levier. Garde : tests/test_transition_sans_retour_fiscal.py.

        years_elapsed = max(0, ecoulees)

        # === GINI : Impact ONE-TIME (structure fiscale/redistributive) ===
        params_transition = {
            'investissement': investment,
            'carbon_tax': carbon_tax,
            'renovation': renovation
        }
        # Émis au CHANGEMENT de paramètres, en INCRÉMENT (v0.7.0,
        # simulator._effet_ponctuel) : un changement d'investissement seul
        # n'émet plus rien (il réémettait le Gini de la rénovation et du carbone).
        # LOT 4 — PÉRIMÈTRE : les deux coefficients valent 0 (constants.py
        # § CANAUX GINI, I28 et I29). Une aide à des travaux est un transfert
        # en capital et une taxe carbone un prix : ni l'une ni l'autre n'entre
        # dans le revenu disponible de l'INSEE, dont le site publie le Gini.
        # Les dérivations ci-dessous restent documentées comme variantes d'un
        # autre concept (indicateur élargi, niveau de vie net des taxes).
        # 1) Aides à la rénovation (v0.6.1, item I29) — variante hors champ :
        # -0,00034 de Gini par Md€, soit -0,0017 pour +5 Md€.
        # Sources : ONRE/SDES fév. 2023 (MaPrimeRénov' concentre 60 % des
        # économies d'énergie sur D1-D4) + ONPE 2024 (67 % des dossiers
        # engagés en 2023 = ménages modestes et très modestes).
        # Le coefficient de la v0.6.0 (-0,001 pour 5 Md€) citait une source
        # introuvable. Détail de la dérivation et hypothèse déclarée :
        # constants.py § CANAUX GINI.
        # (formule : gini_transition ci-dessous, rénovation)

        # 2) Taxe carbone (v0.6.1, item I28) — variante du concept net des
        # taxes : +0,0010 de Gini pour +50 €/tCO2. Sources : Douenne (2020),
        # The Energy Journal 41(3) + Note IPP n° 34 (juillet 2018) :
        # taux d'effort D1 = 0,55 % du revenu disponible contre
        # D10 = 0,20-0,21 %. La v0.6.0 était exactement au DOUBLE, sur
        # une source introuvable.
        # ⚠️ Valable SOUS CONDITION D'ABSENCE DE RECYCLAGE des recettes
        # — ce qui est bien le cas ici (la taxe abonde le budget
        # général). Avec une compensation forfaitaire, Douenne montre que
        # D1-D5 deviennent gagnants et que le SIGNE S'INVERSE.
        # (formule : gini_transition ci-dessous, taxe carbone)
        def gini_transition(p):
            gini_renovation = GINI_RENOVATION_PAR_MD_EUR * p['renovation']
            gini_carbon = GINI_TAXE_CARBONE_PAR_EUR_TONNE * (
                p['carbon_tax'] - CARBONE_PRIX_REFERENCE_EUR_T)
            return gini_renovation + gini_carbon

        gini = self._effet_ponctuel('transition_ecologique', params_transition,
                                    gini_transition)

        # === POUVOIR D'ACHAT (v0.6.8) ===
        # Taxe carbone : prélèvement indirect, via les prix (montant de l'année),
        # à la part payée par les ménages (recette
        # TOTALE de la composante carbone, PART_MENAGES_COMPOSANTE_CARBONE). Rénovation : aide à l'investissement des
        # ménages, transfert en capital hors RDB (INSEE) — par la croissance.
        # L'ancien « 0,001 × Md€ / 5 » était réémis chaque année et composé.

        # === COMPÉTITIVITÉ : INNOVATION VERTE (PROGRESSIF) vs TAXE CARBONE (ONE-TIME) ===
        #
        # PORTER HYPOTHESIS (confirmé empiriquement) :
        # - Investissements verts → innovation → gains compétitivité
        # - "Innovation compensation effect" peut compenser coûts réglementaires
        #
        # Phase-in : Technologies vertes = moyen terme (3-5 ans pour déploiement)
        #   Année 1: 30%, Année 2: 50%, Année 3: 70%, Année 4+: 100%
        #   (plus rapide que R&D pure car technologies existantes)

        phasing_green = _year_phasing(years_elapsed, (0.3, 0.5, 0.7, 1.0))

        # 1) Investissement : Impact RÉCURRENT positif (IMF 2023, Porter)
        # Coefficient calibré : 0.00075 par Md€ (légèrement supérieur à ancien 0.0005)
        # Logique : green tech = avantage first-mover + efficacité énergétique
        # +20 Md€ → +0.015 compétitivité/an après 4 ans
        competitivite_invest = (investment + renovation) * 0.00075 * phasing_green

        # 2) Taxe carbone : Impact ONE-TIME négatif (coût industries énergivores)
        # MAIS atténué par CBAM (mécanisme ajustement carbone frontière UE 2026)
        # CAE 2023 : impact négatif court terme, neutre long terme avec CBAM
        # Coefficient réduit car CBAM atténue l'effet (protège industrie UE)
        # (réduit de -0.003 à -0.002) ; en INCRÉMENT (v0.7.0).
        params_carbon = {'carbon_tax': carbon_tax}
        def _effet_taxe_carbone(p):
            return -0.002 * (p['carbon_tax'] - CARBONE_PRIX_REFERENCE_EUR_T) / 50

        competitivite_carbon = self._effet_ponctuel(
            'taxe_carbone', params_carbon, _effet_taxe_carbone)

        competitivite = competitivite_invest + competitivite_carbon

        impacts = {
            'depenses': delta_spending,
            'recettes': delta_revenue,
            'gini': gini,
            'competitivite': competitivite,
            'menages': canaux_menages(prelevements_indirects=(
                PART_MENAGES_COMPOSANTE_CARBONE * recettes_carbone)),
            # Montant de chaque levier sur le solde (engine/par_levier.py) : deux dépenses et la recette de la taxe carbone.
            'par_levier': {
                'investissement': 0.0 - investment,
                'renovation': 0.0 - renovation,
                'taxe_carbone': recettes_carbone + 0.0,
            },
        }

        _log_debug(self.debug_logs,
            f"Y{year}: Transition éco - Invest {investment:.0f} + Rénov {renovation:.0f} Md€, "
            f"Carbone {carbon_tax:.0f}€/t, Phasing {phasing_green*100:.0f}%, Compét {competitivite:+.4f}")

        return delta_spending, delta_revenue, impacts

    def _apply_recherche_publique(self, measure: Dict, params: Dict, year: int,
                                   gdp: float, inflation: float, unemployment: float) -> Tuple[float, float, ImpactsDict]:
        """Recherche publique (R&D des administrations), en écart à la loi de programmation votée (10 = la suivre).

        Le curseur se lit en écart au voté (arbitrage du mainteneur du
        23/11/2026) : 10 = suivre la trajectoire votée, loi n° 2020-1674 de
        programmation de la recherche comprise, que la dépense de base porte
        déjà (``data/trajectoires_votees.json``, ligne d'investissement) ;
        ``budget − 10`` s'ajoute chaque année à cette trajectoire, et seul cet
        écart entre au stock du canal d'offre (``engine/growth.py``,
        SUPPLY_EFFECTS : la loi n'y entre pas).

        SOURCES EMPIRIQUES COMPÉTITIVITÉ :
        - Guellec & Van Pottelsberghe (OECD 2004) : élasticité output R&D public = 0.17 (16 pays OECD)
        - Moyenne élasticité R&D OECD = 0.21 (panel 16 pays)
        - 1$ R&D public → 1.70$ R&D privé en moyenne (crowding-in, OECD 2017)
        - Effet spillover fort pour pays petits (10-15% productivité, Oxford Academic 2021)

        CALIBRAGE : +10 Md€ R&D = +0.15 compétitivité (progressif sur 5 ans)
        Référence : élasticité 0.17 × effet multiplicateur × phasing

        Sources: OECD 2017 "Impact of Public R&D Expenditure",
                 Oxford Academic 2021 "Economic impact of public R&D",
                 France Stratégie 2023 "Dépenses R&D"
        """
        budget = params.get('budget', 10)  # 10 = suivre la trajectoire votée
        budget_base = 10

        # Dépenses additionnelles
        delta_spending = budget - budget_base

        if delta_spending == 0:
            return 0, 0, {}

        # Horloge du levier (v0.7.0).
        years_elapsed = max(0, year - self._origine('recherche_publique'))

        # === COMPÉTITIVITÉ : EFFET PROGRESSIF LONG-TERME ===
        # R&D public → innovation → productivité → compétitivité (délai 3-7 ans)
        # Élasticité OECD : 0.17-0.21 pour R&D public
        #
        # Phase-in : effet croissant sur 5 ans (R&D = investissement long terme)
        #   Année 1: 20%, Année 2: 40%, Année 3: 60%, Année 4: 80%, Année 5+: 100%
        #
        # Coefficient : 0.0015 par Md€ (recalibré élasticité OECD 0.17)
        #   +10 Md€ → +0.015 compétitivité/an après 5 ans
        #   Cumulatif car effet innovation est durable

        phasing_rd = min(1.0, 0.2 + years_elapsed * 0.2)  # 20% → 100% sur 5 ans

        # Impact récurrent (R&D crée stock de connaissances = avantage durable)
        # Coefficient calibré sur élasticité OECD 0.17, ajusté pour notre échelle
        competitivite = delta_spending * 0.0015 * phasing_rd

        # === POUVOIR D'ACHAT (v0.6.8) : aucun effet direct ===
        # Recrutements de chercheurs = dépense publique : par la croissance.

        # === GINI : ZÉRO ASSUMÉ ET ARGUMENTÉ (v0.6.1, item I30) ===
        # Aucune étude, française ou internationale, n'estime l'incidence
        # distributive de la dépense publique de R&D sur les ménages. Ce n'est
        # pas un trou de la collecte, c'est un trou de la LITTÉRATURE : la R&D
        # publique s'évalue par ses RENDEMENTS (Guellec & van Pottelsberghe,
        # élasticité 0,17 — celle qu'utilise le canal compétitivité
        # ci-dessus), pas par son incidence sur la distribution des revenus.
        # Ce qui existe à la place est une CONVENTION comptable : l'INSEE
        # classe la diffusion de la recherche parmi les dépenses de
        # consommation COLLECTIVE (non individualisables), aux côtés de la
        # défense, de la police et de la justice — réparties par hypothèse,
        # avec trois variantes publiées (uniforme, proportionnelle au revenu,
        # mixte) et l'avertissement de l'INSEE que ces hypothèses « sont
        # déterminantes ».
        # Le motif affiché par la v0.6.0 était tout autre : il AFFIRMAIT une
        # incidence distributive — non sourcée, et de signe opposé au zéro
        # qu'elle prétendait justifier.
        gini = 0.0

        impacts = {
            'depenses': delta_spending,
            'gini': gini,
            'competitivite': competitivite,
            'menages': canaux_menages(),
        }

        _log_debug(self.debug_logs,
            f"Y{year}: Recherche publique - Budget {budget:.0f} Md€ (Δ{delta_spending:+.1f}), "
            f"Phasing {phasing_rd*100:.0f}%, Compét {competitivite:+.4f}")

        return delta_spending, 0, impacts
