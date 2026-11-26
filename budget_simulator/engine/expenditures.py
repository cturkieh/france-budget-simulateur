"""Bloc moteur — Dépenses publiques (récurrence chaînée + plafonds).

Refonte « assemblage temporel » (2026-06) — remplace l'ancien duo
« bridging year Y1 (formule fermée) + compounding Y≥2 depuis la base 2025 »
par UNE récurrence unique appliquée dès l'année 1, conforme à la pratique
institutionnelle (CBO/OBR/DG Trésor : l'année 1 se distingue par ses
données, jamais par sa mécanique) :

    Dépenses_t = Dépenses_{t-1} × (1 + g_vol,t) × (1 + π_idx,t)

- ``g_vol,t`` : croissance en VOLUME, moyenne des taux réels par catégorie
  (rythme de l'année civile, ruptures datées de ``depense/rythmes.py`` ;
  seul ajustement restant : plancher de 0,1 % du rythme de ``collectivites``
  dès l'année 5 ; plus aucun supplément daté depuis le 19/11/2026, plus de
  règle de la transition ni de facteur de conjoncture depuis le 22/11/2026)
  pondérée par les parts courantes (base × facteur cumulé).
- ``π_idx,t`` : indexation mixte — ``INDEXATION_DEPENSES_INFLATION_PASSEE`` (~54 %)
  de la dépense suit l'inflation PASSÉE (pensions, prestations revalorisées
  sur N−1), le solde suit le déflateur CONTEMPORAIN, salaires publics
  compris. Le partage 0,54 / 0,46 est une calibration, pas un chiffre de
  FIPECO (sa fiche compte ~500 Md€ de prestations indexées, ~30 % de la
  dépense primaire ; voir le commentaire de la constante). Symétrique du PIB au dénominateur : plus de
  « lag uniforme » d'un an sur 100 % de la dépense (ex-bug d'assemblage).

Le chaînage sur le niveau précédent rend le « jet de niveau » de l'ancienne
couture impossible PAR CONSTRUCTION : il n'existe plus de chemin qui
reparte de la base 2025 en oubliant la croissance déjà actée.

État partagé (invariants load-bearing) :
- ``self.depenses_primaires_precedentes`` — niveau nominal de BASE (lignes
  et composantes votées, avant mesures, hors intérêts) de l'année
  précédente. Cette méthode en
  est le SEUL producteur dans la boucle ; ``simulate()`` n'y réinjecte
  délibérément PAS le delta des mesures (symétrique de
  ``recettes_precedentes``, cf. ``RevenuesMixin`` : les handlers retournent
  des deltas TOTAUX cumulés — les compounder ici serait un double-comptage).
  Init/reset à Σ(spending_categories_base) = primaire INSEE par l'hôte.
- ``self._spending_factors`` — facteurs de croissance RÉELLE cumulés par
  catégorie, mis à jour ici dès l'année 1 (plus de régime spécial). Ils ne
  portent PLUS le niveau (porté par le chaînage ci-dessus) : ils servent de
  CLÉ DE RÉPARTITION (poids des catégories dans g_vol,t) et de base
  dynamique pour le consommateur cross-mixin
  ``MontaigneMixin._apply_rabot_uniforme`` (lecture seule via ``.get`` —
  contrat préservé : facteur à jour de l'année courante, planché à 0,5).
  Cas ``chomage`` : facteur = ratio de chômage courant/base (niveau, pas
  compounding), même sémantique que l'ancien cas spécial.
- ``self._composantes_votees`` — composante votée de chaque ligne (volume,
  Md€ de 2025), produite ici chaque année depuis les trajectoires votées
  (``self._trajectoires_votees``, ``depense/trajectoires.py``) et l'indice de
  prix de l'année ; ``self._etat_trajectoires`` — mémoire de chaque
  trajectoire après sa dernière année votée. Volume d'une ligne : base ×
  facteur + composante ; les facteurs organiques n'en voient rien. Nulles et
  vide à l'init/reset (une composante ne compte que ce qui est voté AU-DELÀ de
  2025 : nulle en 2025 par construction). Un volume de ligne négatif lève.

Lecture seule : ``self.spending_categories_base``,
``self.rythmes_depense`` (ruptures datées par ligne ; ``spending_growth_rates``
n'est plus lu ici), ``self.annee_base``, ``self.base_params['chomage_base']``,
``INDEXATION_DEPENSES_INFLATION_PASSEE``. ``self.deflateur_cumule`` n'est PLUS
consommé ici (le chaînage nominal intègre l'inflation année par année).

Garde ``spending_ratio = ... if gdp > 0 else 0.55`` : anti-division-zéro
défensif inerte (PIB strictement positif par construction), conservé à
l'identique de l'ancien module — documentation seule, pas un chemin réel.

Sink de logs : ``self.debug_logs`` via ``_log_debug``.
Tous attributs d'instance de ``BudgetSimulatorV45``.
"""
from .._logging import _log_debug
from ..constants import INDEXATION_DEPENSES_INFLATION_PASSEE
from ..depense.rythmes import rythme_de_l_annee
from ..depense.trajectoires import composante_de_l_annee


class ExpendituresMixin:
    """Bloc moteur — Dépenses publiques (récurrence chaînée + plafonds)."""

    def _volume_des_lignes(self) -> float:
        """Σ des volumes des lignes (Md€ de 2025) : base × facteur organique +
        composante votée (``depense/trajectoires.py``)."""
        return sum(base * self._spending_factors[cat] + self._composantes_votees[cat]
                   for cat, base in self.spending_categories_base.items())

    def masse_categorie_nominale(self, categorie: str) -> float:
        """Masse NOMINALE d'une catégorie de dépense, l'année en cours (v0.6.7).

        Les facteurs ``_spending_factors`` ne portent que le VOLUME ORGANIQUE
        (rythme de la ligne) ; la composante votée ``_composantes_votees`` porte
        le volume des suppléments votés de la ligne ; le niveau nominal vit dans
        le chaînage ``depenses_primaires_precedentes``. Le rapport de ce niveau
        à Σ (base × facteur + composante) est EXACTEMENT l'indice de prix cumulé
        des dépenses (Π (1 + π_idx)) : la masse de la catégorie vaut donc
        (base × facteur + composante) × cet indice. Lue par les handlers après
        ``calculate_expenditures`` de l'année (ordre de ``simulate``) ; hors
        simulation (facteurs à 1, composantes nulles, chaînage au niveau de
        base), c'est la base 2025. Sert d'assiette aux désindexations (pensions,
        prestations), qui portaient jusqu'en v0.6.6 un montant figé en euros
        2025. Une vue « facteur organique seul » (base × facteur × indice) ne
        voit pas les suppléments votés.
        """
        return ((self.spending_categories_base[categorie] * self._spending_factors[categorie]
                 + self._composantes_votees[categorie])
                * self.depenses_primaires_precedentes / self._volume_des_lignes())

    def indice_prix_depenses(self) -> float:
        """Indice de prix cumulé des dépenses depuis 2025, Π (1 + π_idx) (v0.6.7).

        Le rapport de ``masse_categorie_nominale`` (niveau nominal chaîné /
        Σ (base × facteur + composante votée)), seul : 1,0 hors simulation,
        l'année en cours après ``calculate_expenditures``. Exprime en euros de
        l'année un coût unitaire calé en euros 2025 (le coût complet d'un agent
        public, qui valorisait un poste à 60 k€ en 2035 comme en 2026).
        """
        return self.depenses_primaires_precedentes / self._volume_des_lignes()

    def _composantes_votees_de_l_annee(self, annee: int, indice: float) -> dict:
        """Composante votée de chaque ligne l'année civile ``annee`` (volume,
        Md€ de 2025) : somme des trajectoires votées de la ligne, valorisées à
        l'indice de prix de l'année (``depense/trajectoires.py``), avec le
        facteur organique de la ligne à jour de l'année."""
        composantes = {cat: 0.0 for cat in self.spending_categories_base}
        for trajectoire in self._trajectoires_votees:
            composantes[trajectoire.ligne] += composante_de_l_annee(
                trajectoire, annee, indice, self._spending_factors[trajectoire.ligne],
                self._etat_trajectoires.setdefault(trajectoire.id, {}))
        # Une loi ne peut pas faire passer le volume d'une ligne sous zéro : erreur
        # bruyante (ligne, année, montants) plutôt qu'une dépense négative en silence.
        for ligne in {trajectoire.ligne for trajectoire in self._trajectoires_votees}:
            organique = self.spending_categories_base[ligne] * self._spending_factors[ligne]
            if organique + composantes[ligne] < 0:
                raise RuntimeError(
                    f"trajectoires votées : volume de la ligne {ligne!r} négatif en {annee} "
                    f"(base × facteur {organique:.3f} + composante votée {composantes[ligne]:.3f} Md€ "
                    f"de 2025) ; vérifier budget_simulator/data/trajectoires_votees.json")
        return composantes

    def calculate_expenditures(self, gdp: float, inflation: float, inflation_prev: float,
                               unemployment: float, year: int, output_gap: float) -> float:
        """Dépenses primaires nominales de l'année (récurrence unique, toutes années ≥ 1).

        ``inflation`` = inflation CONTEMPORAINE de l'année simulée ;
        ``inflation_prev`` = inflation de l'année précédente (part indexée) ;
        ``output_gap`` n'est plus lu (facteur de conjoncture retiré le
        22/11/2026), gardé dans la signature pour l'appelant.
        """
        debug_this_year = year in [1, 2, 5, 10]
        annee = self.annee_base + year

        # === 0) Indexation mixte des prix (part passée / part contemporaine) ===
        pi_idx = (INDEXATION_DEPENSES_INFLATION_PASSEE * inflation_prev
                  + (1 - INDEXATION_DEPENSES_INFLATION_PASSEE) * inflation)
        # Indice de prix des dépenses de l'année, I_t = I_t−1 × (1 + π_idx) : il ne
        # dépend pas des poids des lignes, et valorise les euros votés de l'année
        # (étape 1 bis) ; calculé ICI, avant les composantes votées.
        indice = self.indice_prix_depenses() * (1 + pi_idx)

        # === 1) Croissance en volume : moyenne pondérée des taux par catégorie ===
        growth_contribution = 0.0
        total_weight = 0.0

        for category, base_amount in self.spending_categories_base.items():
            weight = base_amount * self._spending_factors[category]

            if category == 'chomage':
                # La dépense chômage suit le RATIO de chômage (niveau, pas un trend) :
                # taux de l'année = variation du ratio vs facteur déjà acté.
                # Plancher 0,5 : garde défensive INERTE (chômage clipé [4 %;12 %],
                # base 7,6 % → target ∈ [0,526;1,579] ; division par zéro impossible,
                # facteur précédent ≥ 0,5 > 0). Documentation seule.
                target_factor = unemployment / self.base_params['chomage_base']
                real_growth = target_factor / self._spending_factors[category] - 1
                self._spending_factors[category] = max(target_factor, 0.5)
            else:
                # Rythme hors prix de l'année CIVILE simulée (ruptures datées,
                # depense/rythmes.py) ; jamais de rythme par défaut. Seul le
                # plancher des collectivités, plus bas, lit encore l'INDICE
                # d'année (year >= 5, soit 2030 à la base 2025), comportement
                # d'origine gardé tel quel (inerte au rythme de 0,8 %).
                real_growth = rythme_de_l_annee(self.rythmes_depense[category], annee)

                # AJUSTEMENTS SPÉCIFIQUES PAR CATÉGORIE. Les trois suppléments
                # datés, sans source, des retraites (+0,2 point dès l'année 5),
                # de la santé (+0,1 point par an des années 3 à 7) et de la
                # dépendance (+0,3 point dès l'année 5) sont retirés
                # (arbitrage du mainteneur du 19/11/2026) : rien ne s'ajoute
                # au rythme d'une ligne selon l'année. La règle sans source de
                # la transition écologique (rythme × 1,5 jusqu'à l'année 5, puis
                # × 0,5) est retirée (arbitrage du mainteneur du 22/11/2026).
                if category == 'collectivites' and year >= 5:
                    real_growth = max(real_growth, 0.001)

                # Le facteur de conjoncture sans source (croissance en volume
                # × 0,90 sous un écart de production de −2 %, × 1,02 au-dessus
                # de +2 %) est retiré (arbitrage du mainteneur du 22/11/2026) :
                # la dépense de base ne dépend plus de l'écart de production.

                self._spending_factors[category] = max(
                    self._spending_factors[category] * (1 + real_growth), 0.5
                )

            growth_contribution += weight * real_growth
            total_weight += weight

            if debug_this_year and weight > 50:
                _log_debug(self.debug_logs,
                           f"  {category}: poids {weight:.0f}, taux réel {real_growth*100:+.2f}%")

        # === 1 bis) Composantes votées, DANS la chaîne (depense/trajectoires.py) ===
        # Volume d'une ligne : base × f + S. La croissance en volume de l'année
        # vaut [Σ base f_t−1 r_t + Σ (S_t − S_t−1)] / Σ (base f_t−1 + S_t−1) : les
        # suppléments votés entrent dans la récurrence, jamais dans les facteurs
        # organiques. Table vide : S = 0 partout, addition de zéros, au bit.
        composantes_precedentes = self._composantes_votees
        composantes = self._composantes_votees_de_l_annee(annee, indice)
        for category in self.spending_categories_base:
            growth_contribution += composantes[category] - composantes_precedentes[category]
            total_weight += composantes_precedentes[category]
        self._composantes_votees = composantes

        # Garde anti-division-zéro INERTE : bases constantes positives jamais
        # mutées + facteurs ≥ 0,5 → total_weight ≥ ~825 Md€. Documentation seule
        # (même statut que le garde gdp > 0 ci-dessous).
        g_vol = growth_contribution / total_weight if total_weight > 0 else 0.0

        # === 2) Récurrence chaînée sur le niveau de base précédent ===
        nominal_spending = (self.depenses_primaires_precedentes
                            * (1 + g_vol) * (1 + pi_idx))

        # === 3) Plafonds en ratio PIB (garde-fous macro) ===
        # Le plafond et le plancher portent sur la dépense de base entière
        # (lignes ET composantes votées).
        # L'état chaîné enregistre le niveau de BASE PRÉ-plafond : le garde-fou
        # écrête le retour de l'année sans réancrer la récurrence (non-sticky,
        # comportement identique à l'avant-refonte où l'état — factors ×
        # déflateur — ignorait l'écrêtage). Un plafond sticky transformerait un
        # garde-fou ponctuel en consolidation permanente silencieuse (revue
        # 2026-06-10). Plafonds inactifs sur les dix scénarios publiés (ratio de
        # base maximal mesuré le 26/11/2026, mode cadre, encodages S5 : 58,55 %,
        # Institut Montaigne, 2030 ; 58,3 % le 23/11/2026 ; une mesure datée, pas
        # une garantie) ; s'ils mordent, le
        # log ci-dessous le rend visible (le validateur aval ne peut pas le
        # voir : il borne à 65 % un ratio que le plafond clampe à 60 %).
        self.depenses_primaires_precedentes = nominal_spending

        spending_ratio = nominal_spending / gdp if gdp > 0 else 0.55
        if spending_ratio > 0.60:
            nominal_spending = 0.60 * gdp
            _log_debug(self.debug_logs, f"Y{year}: PLAFOND dépenses 60% PIB (organique {spending_ratio*100:.1f}%)")
        elif spending_ratio < 0.45:
            nominal_spending = 0.45 * gdp
            _log_debug(self.debug_logs, f"Y{year}: PLANCHER dépenses 45% PIB (organique {spending_ratio*100:.1f}%)")

        if debug_this_year:
            _log_debug(self.debug_logs,
                       f"  g_vol={g_vol*100:+.2f}%, π_idx={pi_idx*100:.2f}% "
                       f"(passée {inflation_prev*100:.2f} / contemp. {inflation*100:.2f})")
        _log_debug(self.debug_logs, f"Y{year}: Dépenses {nominal_spending:.1f} Md€")
        return nominal_spending
