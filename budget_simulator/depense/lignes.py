"""Lignes de la dépense primaire de 2025 : source unique (Md€ de 2025).

Chaque ligne de la dépense de base est une constante de ce module ; le
simulateur ne fait que les lire (``simulator.py``, ``spending_categories_base``).
La ligne « autres » n'est jamais tapée : c'est la dépense primaire de 2025
(dépense des administrations publiques moins la charge d'intérêts, INSEE)
moins la somme des autres lignes. Ajouter, retirer ou recaler une ligne ne
change donc jamais le total : « autres » absorbe l'écart.

Valeurs de la version 0.9.1, déplacées sans changement depuis ``simulator.py``
avec leurs commentaires d'origine (aucune source primaire relue pour ce
déplacement). Leur ordre est celui de la version 0.9.1 : la dépense de base
somme ses lignes dans cet ordre, et les sommes en virgule flottante en
dépendent au dernier chiffre près.

Une ligne nouvelle s'ajoute ici (constante et commentaire de source) avec son
rythme dans ``depense/rythmes.py`` ; aucune autre partie du moteur n'est à
toucher pour qu'elle entre dans la dépense de base.
"""
import math
from types import MappingProxyType

from ..constants import (
    CHARGES_INTERET_MD_EUR,
    CHOMAGE_DEPENSE_BASELINE_MD,
    CONTRIBUTION_UE_2025_MD,
    DEPENSES_BASE_MD_EUR,
    MASSE_RETRAITES_2025_MD_EUR,
)

# Année des bases (euros de 2025).
ANNEE_DES_BASES = 2025

# Dépense primaire de 2025 : dépense des administrations publiques réalisée
# moins leur charge d'intérêts (INSEE, constants.py).
PRIMAIRE_2025 = DEPENSES_BASE_MD_EUR - CHARGES_INTERET_MD_EUR

LIGNES_IDENTIFIEES_2025 = MappingProxyType({
    # PRESTATIONS SOCIALES
    'retraites': MASSE_RETRAITES_2025_MD_EUR,  # Pensions (fusionné), constants.py
    'sante': 250,                  # Remboursements + ALD (fusionné)
    'chomage': CHOMAGE_DEPENSE_BASELINE_MD,  # périmètre RÉGIME entier ≠ base du canal taux (cf. constants.py)
    'dependance': 35,              # APA + AAH (fusionné)
    'minima_sociaux': 90,          # RSA + Prime activité + APL + Allocations famille (avant ASU)

    # MASSES SALARIALES
    'masse_salariale': 490,        # TOUTES les masses salariales regroupées

    # FONCTIONNEMENT
    'education_fonct': 25,         # Hors salaires enseignants
    'defense_equipement': 25,      # Armement
    'collectivites': 120,          # Dotations
    'investissements': 60,         # Infrastructure + recherche

    # SUBVENTIONS
    'aides_entreprises': 35,       # CICE, CIR
    'transition_eco': 15,          # MaPrimeRénov
})

# « autres » : dépense primaire moins la somme des autres lignes, CALCULÉE.
# Une seule soustraction arrondie (math.fsum, somme exacte puis un arrondi) :
# le résultat ne dépend pas de l'ordre des lignes, et vaut 84,3 exactement aux
# valeurs de la version 0.9.1, où la résiduelle était tapée (1 649,3 − 1 565).
AUTRES_2025 = math.fsum([DEPENSES_BASE_MD_EUR, -CHARGES_INTERET_MD_EUR,
                         *(-montant for montant in LIGNES_IDENTIFIEES_2025.values())])

BASES_LIGNES_2025 = MappingProxyType({**LIGNES_IDENTIFIEES_2025, 'autres': AUTRES_2025})

# Sous-masses déclarées : parties NOMMÉES d'une ligne, (ligne, montant de 2025 en
# Md€), comprises dans la base de leur ligne (jamais ajoutées en plus). Une
# trajectoire votée en mode « niveau d'une sous-masse » (depense/trajectoires.py)
# fixe le niveau de l'une d'elles ; le reste de la ligne suit son rythme.
SOUS_MASSES_2025 = MappingProxyType({
    # Contribution de la France au budget de l'Union européenne, comprise dans
    # « autres » (Eurostat, opération D76 des administrations publiques,
    # constants.py, CONTRIBUTION_UE_2025_MD).
    'contribution_ue': ('autres', CONTRIBUTION_UE_2025_MD),
})
