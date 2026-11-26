"""Lignes de la dépense primaire de 2025 : source unique (Md€ de 2025).

Chaque ligne de la dépense de base est une constante de ce module ; le
simulateur ne fait que les lire (``simulator.py``, ``spending_categories_base``).
La ligne « autres » n'est jamais tapée : c'est la dépense primaire de 2025
(dépense des administrations publiques moins la charge d'intérêts, INSEE)
moins la somme des autres lignes. Ajouter, retirer ou recaler une ligne ne
change donc jamais le total : « autres » absorbe l'écart.

Découpage (arbitrages du mainteneur des 22 et 23/11/2026) : chaque ligne est
une SOMME DE CASES du tableau croisé « fonction × nature » des comptes
nationaux, chaque case dans une seule ligne. Sources : Insee, comptes de la
Nation 2025, tableau 3.201 « Dépenses et recettes des administrations
publiques » (colonne 2025, page du 28/08/2026, données provisoires) et tableau
3.301 « Dépenses des administrations publiques ventilées par fonction » (Cofog,
dernière année publiée 2024, fichier du 28/11/2025 ; la version 2025 est
annoncée pour décembre 2026). Calcul de France Budget (rapport de découpage du
22/11/2026 du dépôt parent,
``docs/plans/suite-backlog-2026-11/nomenclature-depenses/RAPPORT.md``) :
règles d'affectation des cases (§ 2a, dans l'ordre : intérêts hors champ ;
toute rémunération dans la masse salariale, sauf les deux lectures B du § 2c
ci-dessous ; le reste de la défense ; tout investissement hors défense ;
pensions ; le reste de la santé ; chômage ; invalidité et vieillesse en
nature ; famille, logement, exclusion ; enseignement ; environnement ;
subventions ; le reste dans « autres ») ; passage de 2024 à 2025 case par case
au rythme de SA nature entre la Cofog 2024 et le tableau 3.201 de 2025 (§ 1d,
DÉDUIT : la répartition par fonction à l'intérieur d'une nature reste celle
de 2024) ; montants arrondis à 0,1 Md€ (sortie « both » du script de partition
du rapport, § 2c). Contrôle : somme 1 649,3 (banc d'ensemble du 23/11/2026,
contrôle 8b). Leur ordre est celui de la dépense de base : elle somme ses
lignes dans cet ordre, et les sommes en virgule flottante en dépendent au
dernier chiffre près.

Une ligne nouvelle s'ajoute ici (constante et commentaire de source) avec son
rythme dans ``depense/rythmes.py`` ; aucune autre partie du moteur n'est à
toucher pour qu'elle entre dans la dépense de base. Les leviers qui lisent une
ligne lisent une SOUS-MASSE déclarée ci-dessous ou une assiette « en attente »
(fin du module), jamais la ligne en entier sans le dire.
"""
import math
from types import MappingProxyType

from ..constants import (
    AAH_2025_MD_EUR,
    ASU_PERIMETRE_MD_EUR,
    CHARGES_INTERET_MD_EUR,
    CONTRIBUTION_UE_2025_MD,
    DEPENSES_BASE_MD_EUR,
)

# Année des bases (euros de 2025).
ANNEE_DES_BASES = 2025

# Dépense primaire de 2025 : dépense des administrations publiques réalisée
# moins leur charge d'intérêts (INSEE, constants.py).
PRIMAIRE_2025 = DEPENSES_BASE_MD_EUR - CHARGES_INTERET_MD_EUR

# Montant de 2025 = somme des cases (rapport de découpage, § 2b, colonne 2025,
# et § 2c pour les lectures B), arrondie à 0,1 Md€. Codes : fonctions Cofog
# (01 à 10) et natures (D1 rémunérations, P2 achats, D62 prestations en espèces,
# D632 prestations en nature, D7 transferts courants, D9 transferts en capital,
# D3 subventions, P5L investissement).
LIGNES_IDENTIFIEES_2025 = MappingProxyType({
    # Pensions de tous les régimes (base, complémentaires, fonctionnaires),
    # réversion et minimum vieillesse : 10.2 et 10.3, D62 (2024 : 402,5).
    # Comptes nationaux ; le COR compte 422,2 frais de gestion et action
    # sociale compris (lecture A du rapport, § 2c).
    'retraites': 416.0,
    # Soins de ville, médicaments, fonctionnement des hôpitaux : 07 hors P5L
    # (184,8) ET les salaires de la santé, 07 D1 (71,6, lecture B du § 2c :
    # ils suivent le rythme de la santé, comme l'Ondam qui les finance).
    'sante': 256.4,
    # Allocations chômage et de solidarité (ASS) : 10.5, D62 + D632 (2024 : 41,8).
    'chomage': 43.2,
    # Perte d'autonomie des personnes âgées : 10.2, D632 + D7 (lecture B du
    # § 2c, arbitrage du 23/11/2026 : la ligne étroite « personnes âgées »).
    'dependance': 12.6,
    # Invalidité, handicap, arrêts maladie (AAH, pensions d'invalidité,
    # indemnités journalières, établissements et services) : 10.1, D62 + D632
    # + D7 (ligne nouvelle, lecture B du § 2c, arbitrage du 23/11/2026).
    'handicap': 79.4,
    # Prestations familiales, aides au logement, RSA, prime d'activité, action
    # sociale : 10.4 + 10.6 + 10.7, D62 + D632 + D7 (2024 : 106,3).
    'minima_sociaux': 109.3,
    # Rémunérations (D1) de toutes les fonctions hors santé et défense :
    # 370,0 (tableau 3.201) − 71,6 − 22,0 (lectures B du § 2c).
    'masse_salariale': 276.4,
    # Achats des écoles et universités, bourses, cantines et transports aidés :
    # 09 hors D1 et P5L (2024 : 33,1).
    'education_fonct': 33.6,
    # Achats et équipement des armées (02 hors D1, 33,2) ET salaires militaires
    # (02 D1, 22,0, lecture B du § 2c : ils suivent la loi de programmation
    # militaire, qui les couvre) ; 55,3 = arrondi de la somme exacte.
    'defense_equipement': 55.3,
    # Aucune case : les dotations de l'État aux collectivités sont un transfert
    # entre administrations, retiré du total consolidé (rapport, § 2a). Ligne
    # gardée à 0 avec son rythme : son facteur ne sert qu'à l'assiette « en
    # attente » du rabot (ASSIETTES_RABOT_V091_2025_EN_ATTENTE ci-dessous).
    'collectivites': 0.0,
    # Routes, bâtiments, équipements et recherche immobilisée de toutes les
    # administrations hors armées : P5L hors 02 (2024 : 121,0).
    'investissements': 125.9,
    # Subventions aux entreprises et aides à leurs investissements : D3 hors
    # 02, 05, 07, 09, et 04 D9 (2024 : 80,2).
    'aides_entreprises': 78.2,
    # Protection de l'environnement (déchets, eaux usées, pollution, nature),
    # hors salaires et investissement : 05 hors D1 et P5L (2024 : 16,76 dans le
    # tableau 3.301 de l'Insee, relu le 26/11/2026, et non 16,3 comme l'écrivait ce
    # commentaire ; la valeur de 2025 ci-dessous n'est pas re-dérivée ici : écart à
    # instruire, valeur inchangée).
    'transition_eco': 16.3,
})

# « autres » : dépense primaire moins la somme des autres lignes, CALCULÉE.
# Une seule soustraction arrondie (math.fsum, somme exacte puis un arrondi) :
# le résultat ne dépend pas de l'ordre des lignes. Vaut 146,7 au découpage
# ci-dessus (rapport : cases restantes 145,8 + 1,0 d'écart comptable Sifim et
# d'arrondi, § 3 ; 146,7 et non 146,8 parce que la défense est arrondie sur sa
# somme exacte).
AUTRES_2025 = math.fsum([DEPENSES_BASE_MD_EUR, -CHARGES_INTERET_MD_EUR,
                         *(-montant for montant in LIGNES_IDENTIFIEES_2025.values())])

BASES_LIGNES_2025 = MappingProxyType({**LIGNES_IDENTIFIEES_2025, 'autres': AUTRES_2025})

# Pensions que la LOI peut geler en 2025 (régimes dont la revalorisation est
# fixée par la loi : régime général et alignés 179,5, fonctionnaires de l'État
# 64,4, CNRACL 29,1, régimes spéciaux 19,0, non-salariés de base 9,8 ; hors
# régimes complémentaires, 120,4, revalorisés par leurs instances) : COR,
# rapport annuel de juin 2026, fichier de données de la partie 2, feuille
# « Fig 2.6 », hors transferts internes, année 2025 ; montants DÉDUITS (part du
# PIB du tableur × 422,2 Md€ / 14,116 %), rapport de découpage, § 4a. Ils
# comprennent frais de gestion et action sociale (401 des 422,2 Md€ sont des
# pensions, texte du rapport du COR) : limite déclarée.
PENSIONS_GELABLES_2025 = 301.8

# Sous-masses déclarées : parties NOMMÉES d'une ligne, (ligne, montant de 2025 en
# Md€), comprises dans la base de leur ligne (jamais ajoutées en plus). Une
# trajectoire votée en mode « niveau d'une sous-masse » (depense/trajectoires.py)
# fixe le niveau de l'une d'elles ; le reste de la ligne suit son rythme. Un
# levier qui lit une ligne lit sa sous-masse (masse_organique_nominale du
# simulateur : sous-masse × facteur organique de la ligne × indice de prix).
SOUS_MASSES_2025 = MappingProxyType({
    # Contribution de la France au budget de l'Union européenne, comprise dans
    # « autres » (Eurostat, opération D76 des administrations publiques,
    # constants.py, CONTRIBUTION_UE_2025_MD).
    'contribution_ue': ('autres', CONTRIBUTION_UE_2025_MD),
    # Assiette d'un gel des pensions (arbitrage du mainteneur du 23/11/2026).
    'pensions_gelables': ('retraites', PENSIONS_GELABLES_2025),
    # Allocation aux adultes handicapés (constants.py, AAH_2025_MD_EUR), dans la
    # ligne « handicap » (10.1, rapport de découpage, § 4b).
    'aah': ('handicap', AAH_2025_MD_EUR),
    # Périmètre de l'allocation sociale unique : RSA, prime d'activité, aides au
    # logement (constants.py, ASU_PERIMETRE_MD_EUR).
    'asu': ('minima_sociaux', ASU_PERIMETRE_MD_EUR),
    # Assiette EN ATTENTE de la désindexation des aides sociales (ci-dessous).
    'desindexation_minima_en_attente': ('minima_sociaux', 90.0),
    # Salaires de la santé (07 D1) et salaires militaires (02 D1), rangés dans
    # leur fonction (lectures B du § 2c) : avec la masse salariale, ils
    # redonnent les 370,0 Md€ de rémunérations publiques du tableau 3.201
    # (REMUNERATIONS_APU_2025_MD_EUR, à l'arrondi des bases près).
    'salaires_sante': ('sante', 71.6),
    'salaires_defense': ('defense_equipement', 22.0),
})

# Assiette EN ATTENTE de la désindexation des aides sociales (question Q3 du
# plan de la vague du moteur du 23/11/2026 : prestations revalorisées par la
# loi, environ 72 Md€ en 2023 selon la Drees, ligne entière, ou ancienne valeur)
# : 90 Md€ de 2025, l'ancienne ligne « minima_sociaux » de la version 0.9.1,
# SANS source (limite déclarée). Un seul commit la remplace quand la question
# est tranchée.
ASSIETTE_DESINDEXATION_MINIMA_2025_EN_ATTENTE = SOUS_MASSES_2025['desindexation_minima_en_attente'][1]

# Assiettes EN ATTENTE du rabot uniforme (question Q2 du plan de la vague du
# moteur du 23/11/2026 : couper les lignes de ce découpage, ou garder l'ancien,
# avec la décision sur le curseur « dotations » dont dépend la part investie de
# la coupe) : les treize lignes de la version 0.9.1 (simulator.py au tag
# v0.9.1), dans leur ordre, chacune sur le facteur organique de la ligne
# homonyme ci-dessus (adaptateur assiettes_rabot_en_attente de
# handlers/montaigne.py) ; « autres » y est calculée de la même façon (84,3).
# Un seul commit les retire quand la question est tranchée.
_LIGNES_V091_IDENTIFIEES_2025 = {
    'retraites': 380, 'sante': 250, 'chomage': 40, 'dependance': 35, 'minima_sociaux': 90,
    'masse_salariale': 490, 'education_fonct': 25, 'defense_equipement': 25, 'collectivites': 120,
    'investissements': 60, 'aides_entreprises': 35, 'transition_eco': 15,
}
ASSIETTES_RABOT_V091_2025_EN_ATTENTE = MappingProxyType({
    **_LIGNES_V091_IDENTIFIEES_2025,
    'autres': math.fsum([DEPENSES_BASE_MD_EUR, -CHARGES_INTERET_MD_EUR,
                         *(-montant for montant in _LIGNES_V091_IDENTIFIEES_2025.values())]),
})
