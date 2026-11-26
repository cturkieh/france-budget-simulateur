"""Montant de chaque levier d'un groupe de mesures, publié dans ``measure_impacts`` (clé ``par_levier``).

Demande du mainteneur du 23/11/2026 : sous chaque curseur, le site écrit l'effet du réglage sur le déficit ; quand un
groupe du moteur réunit plusieurs leviers (retraites, chômage…), il ne publiait que le total du groupe.

Contrat publié : dans le dictionnaire d'un groupe, ``par_levier`` = {paramètre du moteur : Md€}, montant signé avant
le retour direct (positif = une économie ou une recette en plus ; l'effet du groupe sur le solde ajoute la clé
``retour_direct`` du groupe, ce que la paie publique et les prestations rendent aux recettes l'année même,
``engine/orchestrator.py``), dont la somme vaut ``recettes − depenses`` du groupe la même année, à
``TOLERANCE_MD`` près (mêmes termes additionnés dans un autre ordre). Chaque montant est le terme que le calcul du
groupe additionne déjà, écrit par le handler là où il le calcule, ou, pour une formule du registre, la formule évaluée
avec ce seul paramètre (``orchestrator._par_levier_formule``). Deux précisions pour le lecteur :

1. le montant d'un levier est celui de CETTE simulation, pas celui du levier tiré seul (la revalorisation des
   pensions dépend de l'inflation de la simulation ; le mois de droits au chômage est versé au taux courant) ;
2. une hypothèse ou une option sans montant propre (dégressivité du chômage, progressivité de la CSG, évitement de
   l'impôt plancher, élasticités et érosion des impôts à taux) n'a pas de clé : son effet est dans le montant du
   levier qu'elle module. Un mode montant (``montant`` du chômage, ``rendement_*``) prend la clé du paramètre envoyé.

Groupes qui publient le détail : retraites, sante, chomage_alloc, fonction_publique, education,
transition_ecologique, impot_revenu, impot_societes, csg, impot_plancher_patrimoine, collectivites, immigration,
depenses_publiques, prestations_menages, fiscalite_indirecte, multinationales, operations_financieres. Un groupe à un
seul réglage n'en publie pas (son total est son montant). Les groupes de ``GROUPES_SANS_DETAIL`` n'en publient pas :
ils ne se découpent pas sans règle inventée.

Plafonds : le plafond de 5 % du PIB par mesure rabote le détail du même rapport que le total quand le groupe n'a
qu'un côté (dépenses ou recettes) ; un groupe aux deux côtés dont un seul est raboté perd son détail (journalisé).
Le plafond de l'impact total en mode 'reduction' multiplie le détail par le même facteur que le groupe. Les
composantes de la santé (``hopital``…), elles, ne sont rabotées par aucun plafond (inchangé) : sous un plafond qui
mord, ``par_levier`` suit le total publié et non elles.

La publication ne change aucun résultat : rien dans le moteur ne lit ``par_levier``.
"""
from typing import Dict, Optional

CLE = 'par_levier'

# Écart admis entre la somme des montants et ``recettes − depenses`` (Md€, 1 euro) : les mêmes termes additionnés
# dans un autre ordre, puis composés entre trois mondes en mode cadre, diffèrent de quelques unités du dernier chiffre
# du plus grand terme (~1e-13 Md€) ; toute erreur d'attribution réelle le dépasse de loin.
TOLERANCE_MD = 1e-9

# Groupes à plusieurs réglages sans détail publié, et pourquoi (texte relu par le site et les tests).
GROUPES_SANS_DETAIL = {
    'fonction_publique_reforme': (
        "les deux curseurs (fusion des agences, numérique) s'additionnent en une seule intensité de départs non "
        "remplacés, à rendement décroissant au-delà de 10 points (_reforme_fp_reduction_cumulee) : leur effet "
        "commun n'est pas la somme de leurs effets seuls ; un seul montant pour la paire (décision du mainteneur)"),
    'fiscalite_capital': (
        "la part impôt sur le revenu et les prélèvements sociaux frappent une assiette commune qui réagit au taux "
        "total : chacun des deux taux déplace la recette de l'autre ; les séparer demanderait une règle d'ordre "
        "inventée ; le mode montant (rendement_md) est un seul montant"),
    'asu': (
        "l'activation est un interrupteur et le plafond règle le montant de la même réforme : ni l'un ni l'autre "
        "n'a de montant propre"),
    'rabot_uniforme': (
        "un seul montant, celui du taux de réduction ; les exclusions (dette, défense, Union européenne) changent "
        "l'assiette du rabot, sans montant propre"),
    'cotisations_salariales': (
        "une seule mesure en deux unités exclusives (points ou milliards) : un seul montant"),
}


def raboter(detail: Dict[str, float], facteur: float) -> Dict[str, float]:
    """Nouveau détail, chaque montant multiplié par ``facteur`` (flottants Python)."""
    return {cle: float(v * facteur) for cle, v in detail.items()}


def au_plafond_par_mesure(detail: Dict[str, float], depenses: float, recettes: float,
                          depenses_plafonnees: float, recettes_plafonnees: float) -> Optional[Dict[str, float]]:
    """Détail après le plafond de 5 % du PIB par mesure : le même dictionnaire si rien n'est raboté ; raboté du
    rapport du côté plafonné si le groupe n'a qu'un côté ; ``None`` si le groupe a des dépenses ET des recettes et
    qu'un côté est raboté (aucun partage sans règle inventée : l'appelant retire le détail et le journalise)."""
    if depenses_plafonnees == depenses and recettes_plafonnees == recettes:
        return detail
    if recettes == 0:
        return raboter(detail, depenses_plafonnees / depenses)
    if depenses == 0:
        return raboter(detail, recettes_plafonnees / recettes)
    return None
