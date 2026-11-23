"""Types partagés pour les handlers de mesures budgétaires.

``ImpactsDict`` est le contrat de retour des handlers (3ème élément du
``Tuple[float, float, ImpactsDict]``).

Le moteur macro lit principalement les clés agrégées : ``depenses``,
``recettes``, ``menages`` (canaux ménages, v0.6.8 — cf. ``CANAUX_MENAGES``
ci-dessous), ``gini``, ``competitivite``, ``chomage``, et ``emplois_publics``
(règle unique de la paie publique, 17/11/2026 : coût employeur de l'année, en
Md€ signés, des postes créés ou supprimés rendus dans un service collectif,
comptés en volume ; une part de ``depenses``, cf. ``engine/paie_publique.py``).
Convention de signe budgétaire : ``depenses`` négatif = économie (le solde
s'améliore), ``recettes`` positif = gain fiscal — l'impact net sur le solde
d'une mesure vaut ``recettes − depenses``.
Les handlers peuvent ajouter des clés additionnelles à des fins de
traçabilité (ex: ``fp``, ``aides_sociales``, ``cotisations`` dans
``_apply_smic``) — elles sont conservées dans le retour mais ignorées
par l'agrégation macro. Toutes les clés sont optionnelles.
``par_levier`` (23/11/2026) : sous-dict {paramètre : Md€ sur le solde}, montant de
chaque levier d'un groupe, dont la somme vaut ``recettes − depenses`` ; publié
pour le site, lu par aucun calcul (contrat : ``engine/par_levier.py``).

Tolérance ponctuelle : ``rabot_details`` dans ``_apply_rabot_uniforme``
est un sous-dict métadonnée qui s'écarte du contrat ``Dict[str, float]``.
Les agrégateurs du moteur (``micro_impacts.py``, ``unemployment.py``,
``growth.py``) ne lisent que les clés numériques connues (``gini``,
``competitivite``, ``chomage``, ``menages``, ``depenses``,
``recettes``) ; ``rabot_details`` est donc simplement ignorée car non
listée, pas filtrée par type — pas d'erreur runtime. Cas unique à
aplatir lors d'un futur chantier de typage strict (cf
``docs/REFACTOR_SPLIT_PLAN.md`` § « Typage de ``self`` pour mypy ») —
ne pas reproduire le pattern.

Protocols (Lot D — typage mixins, Phase 2 ✅ livrée) — purement
statiques, AUCUN impact runtime
(non instanciés ; hérités uniquement sous ``TYPE_CHECKING`` via le
pattern ``_MixinBase`` des mixins : base ``object`` au runtime, Protocol
au type-check, MRO inchangé) :

- ``Handler`` : contrat d'appel des 42 handlers thématiques (33 jusqu'à
  v0.7.2, plus les 9 leviers à handler de la release E). Permet de
  typer ``BudgetSimulatorV45.measure_handlers: Dict[str, Handler]`` et
  d'activer la vérification mypy/pyright de tous les handlers gratuitement.
- ``_SimulatorState`` : union exacte de l'état hôte (``BudgetSimulatorV45``)
  que les mixins lisent/écrivent sur ``self`` sans le définir eux-mêmes
  (cf ADR Phase 1.2 + inventaire Lot D). Borne de typage de ``self``.
"""
from typing import Any, Callable, Dict, Optional, Protocol, Tuple

ImpactsDict = Dict[str, float]

# Canaux par lesquels une mesure change DIRECTEMENT le revenu disponible ou les
# prix des ménages (v0.6.8, indice de pouvoir d'achat RDB-moteur,
# engine/rdb.py). Montants en Md€ courants de l'année, écart au statu quo :
# - ``prelevements_directs`` : impôts et cotisations payés par les ménages
#   (IR, CSG, cotisations salariales, patrimoine) — > 0 = hausse ;
# - ``prelevements_indirects`` : TVA et accises (> 0 = hausse), via les prix —
#   la seule part qui pèse sur la CONSOMMATION des ménages, appliquée par le
#   handler selon sa base (constants.py § part de la fiscalité indirecte) ;
# - ``prestations`` : prestations versées aux ménages (> 0 = hausse) ;
# - ``remunerations_publiques`` : COÛT employeur des hausses de rémunération
#   des agents en place (point d'indice, revalorisations) et, depuis la règle
#   unique de la paie publique (17/11/2026), des postes créés ou supprimés
#   rendus dans un service individuel, comptés comme un prix ; le moteur n'en
#   retient que la part nette (PART_NETTE_REMUNERATIONS_APU). Lu AUSSI par la
#   croissance depuis le lot 5b : ce montant, pris dans la dépense du levier,
#   forme un flux au traitement des transferts, sur sa part versée aux agents
#   (engine/growth.py, flux_par_levier ; engine/paie_publique.py) — un handler
#   qui l'émet change donc aussi la croissance et, par le retour direct, les
#   recettes ;
# - ``salaires_prives`` : salaires NETS privés imposés par la mesure (SMIC).
# Tout le reste (impôts sur les entreprises, postes comptés en volume,
# investissement, efficience) n'a AUCUN effet direct : il passe par la
# croissance et l'emploi (arbitrage du mainteneur, v0.6.8). Chaque handler
# émet la clé ``menages`` (``canaux_menages``), à zéro s'il n'en a pas.
CANAUX_MENAGES = ('prelevements_directs', 'prelevements_indirects', 'prestations',
                  'remunerations_publiques', 'salaires_prives')


def canaux_menages(**montants: float) -> Dict[str, float]:
    """Dict des cinq canaux ménages, à 0 sauf ceux nommés (nom inconnu → erreur)."""
    inconnus = set(montants) - set(CANAUX_MENAGES)
    if inconnus:
        raise KeyError(f"canal ménages inconnu : {sorted(inconnus)}")
    return {canal: float(montants.get(canal, 0.0)) for canal in CANAUX_MENAGES}


class Handler(Protocol):
    """Contrat d'appel d'un handler de mesure (méthode liée ``self._apply_*``).

    Les 42 handlers thématiques partagent cette signature (seul le style
    mono-/multi-ligne diffère). Plancher mécanique :
    ``tests/test_mixin_architecture.py::test_measure_handlers_match_handler_protocol``
    verrouille déjà le compte (42) et l'arité (6 paramètres) ; mypy/pyright
    une fois branché ajoutera la vérification fine des TYPES de paramètres.
    Le ``self`` est absorbé par la liaison de méthode → signature d'appel
    à 6 paramètres positionnels. Le dispatcher legacy
    ``_apply_complex_measure`` (Section 7, retour
    ``Tuple[float, float, Dict]``) n'est volontairement PAS couvert
    (hors des 42, contrat de retour plus large).
    """

    def __call__(
        self,
        measure: Dict,
        params: Dict,
        year: int,
        gdp: float,
        inflation: float,
        unemployment: float,
    ) -> Tuple[float, float, ImpactsDict]:
        ...


class _SimulatorState(Protocol):
    """État hôte (``BudgetSimulatorV45``) requis par les mixins de handlers.

    Union EXACTE des attributs/méthodes que les mixins lisent ou écrivent
    sur ``self`` sans les définir eux-mêmes (cf ADR Phase 1.2 + inventaire
    Lot D). Sert de borne de typage de ``self`` via le pattern
    ``_MixinBase`` (base = ``object`` au runtime, ce Protocol sous
    ``TYPE_CHECKING``) : zéro impact runtime, MRO inchangé.

    NB : l'ancien état partagé ``asu_active`` / ``asu_phasing`` (couplage
    producteur/consommateur ASU↔fraude_sociale) a été SUPPRIMÉ — le
    consommateur dérive désormais le phasing ASU de ``self.mesures`` via
    ``handlers._phasing.asu_phasing`` (source unique, indépendante de
    l'ordre d'exécution). Plus aucun attribut d'instance partagé entre
    handlers de mixins différents pour ce besoin.
    ``_chomage_params_prev`` : état cross-année créé paresseusement par
    ``depenses._apply_chomage_alloc`` et supprimé par le reset hôte.
    Déclaré non-``Optional`` DÉLIBÉRÉMENT : le Protocol type la *forme*
    quand l'attribut existe ; sa présence est garantie dynamiquement par
    les gardes ``hasattr`` (handler ET reset), pas par le typage statique.
    Ne pas « corriger » en ``Optional`` (propagerait de faux checks
    ``None``) ni supprimer les gardes en se fiant à ce type.
    """

    # --- Sink de logs + helper de gating one-time (via MRO de l'hôte) ---
    debug_logs: list

    def _is_first_year_change(self, measure_id: str, params: Dict) -> bool:
        ...

    # Déclencheur ponctuel en INCRÉMENT (v0.7.0, lot B) : statut, puis effet.
    def _ponctuel(self, cle: str, params: Dict) -> Tuple[str, Optional[Dict]]:
        ...

    def _effet_ponctuel(self, cle: str, params: Dict, effet: Callable) -> Any:
        ...

    # Masse nominale d'une ligne, composante votée comprise (v0.6.7,
    # engine/expenditures.py).
    def masse_categorie_nominale(self, categorie: str) -> float:
        ...

    # Assiette d'un levier qui lit une ligne : base × facteur organique × indice
    # de prix, sans composante votée (simulator.py ; rabot, gel, désindexation).
    def masse_organique_nominale(self, ligne: str, base_2025: float) -> float:
        ...

    # Indice de prix des dépenses : coût d'un agent FP en euros de l'année (v0.6.7).
    def indice_prix_depenses(self) -> float:
        ...

    # Indice d'assiette d'un impôt à taux depuis son année source (release E).
    def _indice_pib_source(self, annee_source: int, gdp: float) -> float:
        ...

    # Référence d'un paramètre à calendrier l'année donnée (droit en vigueur de
    # l'année ; relecture adverse finale de la release E, I-1).
    def _reference_du_calendrier(self, levier: str, param: str, annee: int) -> Any:
        ...

    # --- Attributs hôte lus par les mixins ---
    mesures: Dict[str, Dict]
    base_params: Dict[str, float]
    spending_categories_base: Dict[str, float]
    _spending_factors: Dict[str, float]
    _inflation_par_annee: Dict[int, float]
    _indice_prix_par_annee: Dict[int, float]

    # --- État cross-année propre à un seul handler (lu ET écrit) ---
    _chomage_params_prev: Dict

    # Traqueur des paramètres du monde actif (release E) : lu par les handlers
    # des chantiers W2, W3 et W4 pour leur retour anticipé au neutre (clé
    # absente = levier jamais vu dans ce monde). Écrit par l'hôte seulement
    # (``_is_first_year_change``, bascule des mondes, reset).
    _measure_params_tracker: Dict[str, Dict]


def levier_non_livre(levier: str, chantier: str) -> NotImplementedError:
    """Erreur d'un SQUELETTE de la release E appelé hors de ses valeurs neutres.

    Le socle inscrit les onze leviers au registre avant que leurs chantiers
    n'écrivent les calculs : au neutre, un squelette rend un effet nul ; toute
    autre valeur lève cette erreur, pour qu'aucun levier ne soit jamais servi
    MUET (effet compté nul sans le dire). L'orchestrateur la traite comme tout
    handler en échec : ERROR, ``HANDLER_FAILED_KEY``, ``report.valid = false``
    en tolérant, ``ExceptionGroup`` en ``BUDGETLAB_STRICT``."""
    return NotImplementedError(
        f"levier non encore implémenté : {levier} (chantier {chantier} de la "
        f"release E non livré) — seule sa valeur neutre est acceptée")


__all__ = ['ImpactsDict', 'CANAUX_MENAGES', 'canaux_menages', 'Handler', '_SimulatorState',
           'levier_non_livre']
