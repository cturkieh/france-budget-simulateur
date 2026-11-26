"""Règle unique de la paie publique (arbitrages du mainteneur du 17/11/2026).

Toute variation de paie publique est comptée au coût employeur dans la dépense du levier qui la porte
(hausse ou baisse de rémunération des agents en place, au canal ménages ``remunerations_publiques`` ;
postes créés ou supprimés), et suivie d'une seule façon :

1. **Retour direct** (``retour_direct``) : une part du coût revient aux administrations l'année même — les
   cotisations des employeurs publics à des caisses publiques, sans effet sur le déficit public (SEC 2010
   § 4.100 et § 4.78 ; FIPECO, note de mars 2026, p. 5), et les retenues des agents. Elle s'ajoute aux recettes des
   mesures de l'année, donc à l'effort que lit la prime de taux, hors des montants du groupe ; le rapport le publie à
   part, clé ``retour_direct`` du groupe (``engine/orchestrator.py``). Un seul taux par levier
   (``taux_de_retour``) : celui de toute la paie publique, ``TAUX_RETOUR_PAIE_PUBLIQUE``, sauf l'éducation
   (le sien, le même pour ses hausses et ses postes) et le SMIC (point 5).
2. **Demande des ménages sur le salaire net** : le flux ``remunerations`` (traitement des transferts,
   ``engine/growth.py``, ``flux_par_levier``) ne porte que la part du coût qui devient un revenu des
   agents, 1 − ``part_hors_demande`` (DÉDUCTION : c'est la part nette que lit déjà l'indice de pouvoir
   d'achat, ``PART_NETTE_REMUNERATIONS_APU`` ; aucune source ne publie la demande induite d'un euro de
   paie publique sous cette forme).
3. **Un poste se range selon le service qu'il rend** (``repartir_postes``) : en service individuel
   (éducation, santé : méthode « output » des comptes nationaux, SEC 2010 § 10.29 ; Insee, « Le partage
   volume-prix, base 2014 », p. 21), il relève le PIB en valeur sans en relever le volume — un prix,
   émis au canal ``remunerations_publiques`` comme une hausse de salaire (même retour, même demande, même
   effet prix sur le PIB publié, lot 5d) ; en service collectif (méthode des intrants, § 10.30), il compte
   en volume — clé d'impact ``emplois_publics``, flux ``va_publique`` au coefficient 1 l'année du
   changement d'effectif, puis éviction de l'activité privée par le rappel du moteur
   (``OUTPUT_GAP_RAPPEL``), comme pour toute dépense.
4. **Recettes organiques** : l'élasticité des recettes au PIB du moteur ne prélève pas sur la production
   des postes en volume, qui est dans ce PIB ; l'orchestrateur retire ρ_t × leur coût aux recettes
   organiques de l'année (ρ_t = recettes organiques / PIB nominal), hors de l'effort.
5. **SMIC lu au brut** : les 260 M€ par point de la ligne « masse salariale dans le secteur public » du
   tableau 9 du Trésor (groupe d'experts sur le SMIC, rapport 2017, p. 82) sont des salaires bruts : le
   tableau consolide déjà les finances publiques (retour nul) ; la demande porte sur le net du brut
   (``PART_NETTE_DU_BRUT_AGENTS_PUBLICS``) ; le PIB publié reçoit le coût employeur, brut × 370,0 / 247,6.
   La source ne dit pas si ce montant est un brut ou un coût employeur : la lecture « brut » est une
   déduction (le tableau vient d'une microsimulation des ménages, dont le revenu brut contient cette paie),
   qui garde le solde de la source à l'identique.

Ce que la règle ne fait pas (limites déclarées dans la METHODOLOGIE) : le chômage des postes ne passe que
par la loi d'Okun (un poste rangé en prix ne le déplace pas) ; l'éviction suit le rappel du moteur, au même
rythme quel que soit le cycle ; l'impôt sur le revenu des agents n'est pas compté ; la coupe générale du
rabot uniforme reste de la dépense courante.

Toutes les fonctions lisent les constantes au moment de l'appel (``constants`` comme module) : une seule
source pour chaque part et chaque taux, que les handlers et le moteur partagent.
"""
from typing import Dict, Tuple

from .. import constants as _C

# Valeur ajoutée des postes en volume : production non marchande évaluée à la somme de ses coûts (SEC 2010
# § 10.28, p. 297), mesurée par ses intrants dans les services collectifs (§ 10.30, p. 298 ; Insee, base
# 2014, tableau 40, « Méthode input ») : une identité comptable, sans multiplicateur ni facteur
# conjoncturel, et un saut de niveau l'année du changement d'effectif.
COEFFICIENT_VA_PUBLIQUE = 1.0
PROFIL_VA_PUBLIQUE = (1.0,)

LEVIER_DES_ENSEIGNANTS = 'education'
LEVIER_DU_SMIC = 'smic'


def part_services_individuels(levier: str) -> float:
    """Part des postes du levier rendus dans un service individuel, comptée comme un prix : les postes
    d'enseignants (``PART_SERVICES_INDIVIDUELS_ENSEIGNANTS``), sinon la part commune à la fonction
    publique (``PART_SERVICES_INDIVIDUELS_FP``)."""
    if levier == LEVIER_DES_ENSEIGNANTS:
        return _C.PART_SERVICES_INDIVIDUELS_ENSEIGNANTS
    return _C.PART_SERVICES_INDIVIDUELS_FP


def repartir_postes(levier: str, cout: float) -> Tuple[float, float]:
    """(part au canal ``remunerations_publiques``, part en volume ``emplois_publics``) du coût employeur
    ``cout`` (Md€, signé) des postes créés ou supprimés par le levier. La somme des deux vaut ``cout``,
    à un arrondi près."""
    part = part_services_individuels(levier)
    prix = part * cout if part else 0.0
    return prix, cout - prix


def taux_de_retour(levier: str) -> float:
    """Part du coût de la paie du levier qui revient aux administrations l'année même (point 1 ; SMIC :
    point 5)."""
    if levier == LEVIER_DU_SMIC:
        return 0.0
    if levier == LEVIER_DES_ENSEIGNANTS:
        return _C.TAUX_RETOUR_PAIE_ENSEIGNANTS
    return _C.TAUX_RETOUR_PAIE_PUBLIQUE


def part_hors_demande(levier: str) -> float:
    """Part du montant émis au canal ``remunerations_publiques`` qui ne devient pas un revenu des agents :
    le retour direct, sauf pour le SMIC, lu au brut (seules les retenues des agents en sortent)."""
    if levier == LEVIER_DU_SMIC:
        return 1.0 - _C.PART_NETTE_DU_BRUT_AGENTS_PUBLICS
    return taux_de_retour(levier)


def facteur_cout_employeur(levier: str) -> float:
    """Coût employeur par euro émis au canal ``remunerations_publiques``, pour l'effet prix sur le PIB
    publié (lot 5d) : 1, sauf pour le SMIC, lu au brut (370,0 / 247,6)."""
    if levier == LEVIER_DU_SMIC:
        return _C.REMUNERATIONS_APU_2025_MD_EUR / _C.REMUNERATIONS_APU_BRUT_2025_MD_EUR
    return 1.0


def postes_en_volume(impact) -> float:
    """Coût employeur de l'année (Md€, signé) des postes en volume du levier : clé ``emplois_publics``."""
    if not isinstance(impact, dict):
        return 0.0
    return float(impact.get('emplois_publics', 0) or 0)


def retour_direct(impacts: Dict) -> Tuple[float, float]:
    """(retour direct de l'année, coût des postes en volume) d'un budget, en Md€ signés : pour chaque
    levier, son taux de retour × (montant émis au canal ``remunerations_publiques`` + coût de ses postes en
    volume). Nul, au bit, pour un budget sans paie publique."""
    retour, volume = 0.0, 0.0
    for levier, impact in impacts.items():
        if not isinstance(impact, dict):
            continue
        canaux = impact.get('menages')
        remuneration = (float(canaux.get('remunerations_publiques', 0) or 0)
                        if isinstance(canaux, dict) else 0.0)
        postes = postes_en_volume(impact)
        if remuneration or postes:
            retour += taux_de_retour(levier) * (remuneration + postes)
            volume += postes
    return retour, volume
