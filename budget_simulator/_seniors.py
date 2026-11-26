"""Canal emploi seniors — source unique de l'écart d'âge et des deux profils macro.

Module de package (comme ``_logging``), volontairement neutre vis-à-vis du
découpage ``handlers/`` ↔ ``engine/`` : ses fonctions sont consommées des
DEUX côtés, et c'est tout l'intérêt.

Pourquoi une source unique — le mode de défaillance qu'elle ferme :
une mesure d'âge agit sur QUATRE canaux (moindres dépenses de pension et
fuite sociale côté handler ; offre de travail → PIB et bosse de chômage côté
moteur). Les quatre partent du MÊME écart au droit en vigueur, lequel est
lui-même mobile (la référence légale monte de 62,75 ans en 2026-2027 à
64,0 ans en 2033, cf. ``constants.retraites_ref_age_ans``). Si chaque canal
recalculait son écart, un recalibrage du calendrier légal n'en atteindrait
qu'une partie — et le simulateur chiffrerait une réforme avec deux âges de
référence différents selon le canal.

Même patron que ``handlers/_phasing.asu_phasing`` : les fonctions dérivent
tout de l'ENTRÉE du run (``mesures``) et de l'année, jamais d'un état posé
par un sibling. Aucune dépendance à l'ordre d'exécution : le moteur consomme
le canal AVANT que le handler ait tourné, et les deux voient la même chose.

Sources, valeurs et choix assumés : ``constants.py``, section « CANAL EMPLOI
SENIORS ». Aucun littéral de calibration ici (verrouillé en CI par le
test-propriété P8).

ANCRAGE — UNE SEULE HORLOGE POUR LES QUATRE CANAUX (v0.6.1, clôture de la revue
du lot 3 puis de la revue adverse du 25/08) — les tables sont indexées sur le
DÉBUT DE L'ÉCART du programme simulé, pas sur le début du run. Elles décrivent
la réaction de l'économie à un choc d'âge : leur horloge part quand le choc
part. Cela vaut aussi pour la montée en charge par cohortes
``PHASING_RETRAITES_5ANS`` que lit le canal BUDGÉTAIRE (handler retraites) :
c'est le même facteur que les deux profils macro incluent multiplicativement,
donc la même horloge — ``retraites_annee_debut_ecart_age_handler``. La clôture
du lot 3 n'avait ré-ancré que les profils macro, ce qui faisait entrer les mêmes
générations à 100 % pour les moindres pensions et à 60 % pour l'offre de travail
la même année (≈4,3 Md€ imputés en avance de phase sur 2028-2031 pour un écart
s'ouvrant en 2028). Depuis l'item I3 la référence légale monte de 62,75 ans
(2026-2027) à 64,0 ans (2033), donc un programme qui pose l'âge à 62,75 a un
écart RIGOUREUSEMENT NUL en 2026-2027 et ne diverge du droit en vigueur qu'à
partir de 2028. Indexer sur ``year - POLICY_START_YEAR`` lui appliquait alors
la bosse de chômage en pleine phase de RÉSORPTION et un niveau de PIB déjà
presque formé, soit un artefact mesuré à +4,7 pt de dette 2035 sur le scénario
« Budget 2026 (voté) ».

CONVENTION ASSUMÉE de cet ancrage : l'écart est un NIVEAU, et son ouverture est
datée une fois pour toutes. Un écart qui s'ouvre progressivement (−0,25 an en
2028, puis −0,50…) n'est donc pas traité comme une SUITE de chocs annuels dont
il faudrait convoluer les profils : le simulateur date le choc à sa première
année non nulle et applique une seule montée en charge. Une convolution
demanderait de décomposer un profil publié en réponses impulsionnelles, ce que
le COR ne publie pas.

RYTHME ÉCRIT PAR UN PROGRAMME (décision du mainteneur du 26/11/2026) — la règle
commune ci-dessus (une montée, cinq ans, la même pour tous) vaut quand un programme
n'écrit aucun rythme, et pour le curseur du simulateur. Un programme qui en écrit un
le pose, pour un début jusqu'en 2028 (``annee_debut_max_du_rythme_de_l_age``), par
deux clés facultatives, lues ici et nulle part ailleurs (``termes_ecart_age``, la
fonction unique des quatre canaux) :

- ``age_immediat`` (A1) : l'écart à la loi de l'année jusqu'à A1 compte EN ENTIER
  dès l'année de début — pensions et fuite à 100 %, offre de travail et chômage aux
  profils du COR SANS délai de progressivité (``ABSORPTION_OFFRE_SENIORS``,
  ``RESORPTION_CHOMAGE_SENIORS``) ; le reste, âge posé − A1, suit la montée.
  Seulement une baisse (A1 au plus la loi de l'année de début, au moins l'âge posé) :
  pour une hausse d'un coup, les sources divergent (Cour des comptes : effet entier
  la première année ; DG Trésor : la moitié) et aucun programme ne l'écrit ;
- ``age_annees_montee`` (N) : la partie progressive atteint son plein effet en N
  années, un N-ième par an ; N REMPLACE les cinquièmes (jamais un produit des deux :
  le lot écarté du 25/11/2026 empilait deux montées) ; l'activité garde la
  convention du produit (profil du COR × la même montée).

L'écart d'une année est alors la somme de deux termes, chacun daté de la même
horloge (l'ouverture de l'écart, ci-dessus) : la convention « une seule montée » est
gardée pour chacun. Sans ces clés, un seul terme, celui de la règle commune, au bit.

AU-DELÀ DE L'HORIZON PUBLIÉ (10 ans) — convention déclarée : les deux tables
comptent dix millésimes et ``_year_phasing`` borne à la dernière valeur.
L'horizon du simulateur est de dix ans, mais l'API accepte ``periods`` jusqu'à
50 : pour ces appels, l'absorption reste à 0,702 au lieu de monter vers 0,846
à vingt ans, et la résorption du chômage reste à 0,357 au lieu de descendre
vers 0,161. Les deux gels vont dans le MÊME sens — ils sous-estiment le gain
de PIB d'un report d'âge ET surestiment sa bosse de chômage. Le chiffrage
au-delà de dix ans est donc conservateur CONTRE les programmes de report
d'âge, et il faut le dire plutôt que d'extrapoler des points que le COR ne
publie pas.
"""
import math
from typing import Callable, Dict, Iterable, NamedTuple, Optional, Tuple

from .constants import (
    ABSORPTION_OFFRE_SENIORS,
    CHOMAGE_SENIORS_PIC,
    OFFRE_SENIORS_PIB_NIVEAU_LT,
    PARAM_DOMAINS,
    PHASING_CHOMAGE_SENIORS,
    PHASING_OFFRE_SENIORS,
    PHASING_RETRAITES_5ANS,
    POLICY_START_YEAR,
    RESORPTION_CHOMAGE_SENIORS,
    RETRAITES_AGE_STATU_QUO_ANS,
    RETRAITES_ANNEES_MONTEE_REGLE_COMMUNE,
    RETRAITES_REF_AGE_ANNEE_CIBLE,
    retraites_ref_age_ans,
)
from .engine._param_domain import _est_fini
from .handlers._phasing import _year_phasing

__all__ = [
    'retraites_annee_debut_ecart_age',
    'retraites_annee_debut_ecart_age_handler',
    'retraites_ecart_age_ans',
    'retraites_ecart_age_ans_moteur',
    'retraites_rythme_age_handler',
    'retraites_rythme_age_moteur',
    'regles_du_rythme_age',
    'annees_de_montee',
    'part_des_generations',
    'termes_ecart_age',
    'somme_des_termes',
    'offre_seniors_niveau_pib',
    'chomage_seniors_ecart',
]

# Les canaux d'une mesure d'âge, pour ``termes_ecart_age`` : moindres pensions et
# fuite sociale (handler, même part), offre de travail et chômage (moteur).
CANAL_PENSIONS = 'pensions'
CANAL_OFFRE = 'offre'
CANAL_CHOMAGE = 'chomage'
CANAUX_AGE = (CANAL_PENSIONS, CANAL_OFFRE, CANAL_CHOMAGE)

# Les clés du rythme qui QUALIFIENT l'âge posé (``age_depart``) : sans lui, elles ne
# s'appliquent à rien (``regles_du_rythme_age``) ; lues aussi par les canaux macro
# (``_lecture_moteur``) et par le balayage des discontinuités, qui les retire quand il
# balaye l'âge, comme le site les retire dès que le visiteur bouge l'âge.
CLES_DU_RYTHME_DE_L_AGE = ('age_immediat', 'age_annees_montee')

# Les nombres d'années de montée écrits par un programme (âge, durée de cotisation) :
# des ENTIERS (``annees_de_montee``).
CLES_ANNEES_DE_MONTEE = ('age_annees_montee', 'duree_annees_montee')


class RythmeAge(NamedTuple):
    """Âge posé et rythme écrit, tels que le levier les applique : valeurs rendues
    par la porte (bornées, ``null`` et non finis retirés), puis règles croisées
    (``regles_du_rythme_age``). ``None`` = clé absente ou ignorée."""
    age_pose: Optional[float]
    age_immediat: Optional[float]
    annees_montee: Optional[float]


class TermeAge(NamedTuple):
    """Un morceau de l'écart d'âge de l'année (années, signé : âge compté − loi) et
    la part de son plein effet comptée cette année pour un canal."""
    ecart: float
    part: float

# Première année où la référence légale atteint sa cible et cesse de bouger
# (2033). DÉRIVÉE de la table de la loi par génération, jamais saisie : elle
# borne la recherche de l'année d'ouverture de l'écart. Au-delà,
# ``retraites_ref_age_ans`` est plate, donc l'écart d'un programme à âge
# constant l'est aussi — un écart nul jusque-là est nul pour toujours.
_ANNEE_PLATEAU_REF_AGE = RETRAITES_REF_AGE_ANNEE_CIBLE


def retraites_ecart_age_ans(params: Dict, year: int) -> float:
    """Écart, en années, entre l'âge de l'année et l'âge légal de ``year``.

    Lecture du HANDLER : ``params`` a déjà traversé la porte unique
    ``validate_param_domains`` (bornage + WARNING/raise tracés), et le
    contrat MIXIN_BAD_PARAMS veut qu'une valeur non numérique lève ici
    (``logger.error`` + ``HANDLER_FAILED_KEY`` en aval) — d'où l'absence de
    garde de type, VOULUE.

    Clé ``age_suit_la_loi`` posée : l'âge de chaque année est l'âge légal,
    écart nul (la porte ne la laisse passer qu'à 1 — à 0, elle la retire : clé
    absente — et refuse ``age_depart`` à côté : modes exclusifs). Sans âge : 62 ans et 9 mois
    demandés chaque année (``RETRAITES_AGE_STATU_QUO_ANS``), donc un écart nul en 2026-2027
    puis négatif dès que la loi dépasse cet âge (écart compté par cinquièmes à partir de
    l'année de début, en entier la cinquième : 62 ans et 9 mois atteints en 2032 au contrat du site).
    """
    if 'age_suit_la_loi' in params:
        return 0.0
    return params.get('age_depart', RETRAITES_AGE_STATU_QUO_ANS) - retraites_ref_age_ans(year)


def retraites_ecart_age_ans_moteur(mesures: Dict, year: int) -> float:
    """Même écart, lu depuis ``mesures`` par les canaux MACRO du moteur.

    Deux différences avec la lecture du handler, toutes deux délibérées :

    1. **Défensive sur le type.** Ces canaux sont évalués en AMONT de la
       boucle des mesures : y lever court-circuiterait la porte unique
       ``apply_measures``, qui est le seul endroit où une anomalie de
       paramètre est tracée (``logger.error`` + ``HANDLER_FAILED_KEY``,
       ``ExceptionGroup`` en mode ``BUDGETLAB_STRICT``). On dégrade donc à
       un canal neutre — sans rien avaler : la même anomalie est signalée
       par la porte unique la même année.
    2. **Bornée par le registre ``PARAM_DOMAINS``** — le même que la porte
       unique. Sans ce bornage, une entrée hors domaine (scénario, API :
       aucun clamp navigateur) ferait diverger le canal macro du canal
       budgétaire, qui lui reçoit la valeur bornée. Ce bornage ALIGNE, il ne
       masque pas : le WARNING (ou le raise STRICT) reste émis par la porte.

    RÈGLE D'ALIGNEMENT (v0.6.1, clôture de la revue du lot 3) : la frontière
    entre « dégrader à neutre » et « refléter la valeur » n'est pas le type
    lu ici, c'est le COMPORTEMENT DE LA PORTE UNIQUE.

    - Ce que ``validate_param_domains`` traite sans lever — une valeur FINIE
      hors domaine — est CLAMPÉ à une borne du domaine en mode tolérant, et le
      handler chiffre alors ce clamp. Le canal macro doit
      refléter le même clamp. La v0.6.1 initiale dégradait ces cas à un écart
      nul : le canal dépense pricait un abaissement de 2,75 à 4 ans pendant
      que l'offre de travail et le chômage restaient neutres — un programme
      hybride que personne n'a demandé.
    - Ce que la porte RETIRE — NaN et ±inf depuis le 2026-08-26, ``None``
      depuis 2026-10 (null = pas de valeur) — rend le handler à son défaut,
      62 ans et 9 mois demandés chaque année : même écart des deux côtés.
    - La clé ``age_suit_la_loi`` à 1 (ou ramenée à 1 par la porte, ou un texte
      ou un booléen, sur lesquels la porte lève) : écart nul, des deux côtés. À
      0 (ou ramenée à 0, ou entre 0 et 1, ou non finie), la porte la RETIRE :
      clé absente, des deux côtés (``_param_domain._appliquer_cles_de_presence``).
      La lecture ici est celle de la porte et non la présence de la clé, parce
      qu'en mode strict ces canaux lisent l'entrée brute.
    - Un bloc ``retraites: null`` est le levier ABSENT (``apply_measures`` le
      saute) : écart nul, des deux côtés.
    - Ce qui fait LEVER la porte (``str``, booléen — un âge est une quantité,
      pas un interrupteur, depuis les gardes d'entrée du lot 3 —, bloc mal
      formé) reste dégradé à neutre (écart nul, comme le levier en échec) : y
      lever ici court-circuiterait le seul chemin tracé. Même règle pour les
      clés du rythme (``age_immediat``, ``age_annees_montee``, 26/11/2026) : un
      texte ou un booléen fait échouer le levier, l'écart est nul.
    """
    lecture = _lecture_moteur(mesures)
    if lecture is None:
        return 0.0
    age = lecture[0]
    # `.get` et non indexation : quand le levier n'est pas au registre, la
    # porte unique ne borne rien non plus (`validate_param_domains` no-ope).
    # Les deux canaux restent alignés, y compris registre vidé — c'est ce que
    # font les tests de crise qui retirent volontairement le domaine.
    domaine = (PARAM_DOMAINS.get('retraites') or {}).get('age_depart')
    if domaine is None:
        # Registre vidé : plus rien ne borne, ni ici ni à la porte. Un NaN
        # empoisonnerait alors la trajectoire macro SANS qu'aucun garde ne
        # l'ait vu passer — on reste neutre plutôt que de propager.
        return age - retraites_ref_age_ans(year)
    borne_basse, borne_haute = domaine
    # Même arbre de décision que la porte pour les valeurs FINIES : elle
    # applique `clamped = high if value > high else low`. Les non-finies sont
    # déjà sorties plus haut, comme à la porte.
    if age < borne_basse:
        age = borne_basse
    elif age > borne_haute:
        age = borne_haute
    return age - retraites_ref_age_ans(year)


def _lecture_moteur(mesures: Dict):
    """Lecture défensive du bloc ``retraites`` par les canaux macro, comme la
    porte le rend au handler (règle d'alignement ci-dessus) : ``None`` quand le
    canal est neutre (bloc absent ou mal formé, clé « la loi », levier en échec),
    sinon ``(âge, âge posé, part tout de suite, durée de la montée)``. L'âge
    (62,75 sans âge posé) n'est pas encore borné : ``retraites_ecart_age_ans_moteur``
    le borne, à l'identique d'avant le lot du rythme ; les deux clés du rythme
    sont rendues bornées (``_cle_du_rythme_moteur``), ``None`` si absentes,
    ``null`` ou non finies."""
    bloc = mesures.get('retraites')
    # Garde de type sur le BLOC lui-même. `None` (bloc null) = levier absent,
    # sauté par apply_measures : neutre, exactement comme la clé absente. Un
    # payload mal formé (liste, str, nombre) levait ici une AttributeError en
    # tête de boucle d'année, hors du `try` per-mesure — donc sans
    # `logger.error` ni `HANDLER_FAILED_KEY`. Neutre ici, l'anomalie ressort
    # par la porte unique la même année.
    if not isinstance(bloc, dict):
        return None
    # Clé « la loi » lue comme la porte la traite : un texte ou un booléen fait
    # échouer le levier (écart nul) ; un nombre fini est borné à [0, 1] puis
    # seul 1 pose la clé (écart nul). 0, toute valeur ramenée à 0 ou comprise
    # entre 0 et 1, `None` et les non-finis : la porte RETIRE la clé, qui ne
    # pose donc rien (lecture de l'âge ci-dessous). La finitude se teste comme
    # à la porte (`_est_fini`) : un entier JSON trop grand pour un flottant est
    # non fini ; `math.isfinite` lèverait OverflowError ici, avant la porte
    # (erreur 500 en strict, réfutation du 24/11/2026, § 14.2).
    loi = bloc.get('age_suit_la_loi')
    if loi is not None:
        if isinstance(loi, bool) or not isinstance(loi, (int, float)):
            return None
        if _est_fini(loi) and loi >= 1:
            return None
    age = bloc.get('age_depart')
    # `None` : la porte le RETIRE (null = pas de valeur, 2026-10) et le
    # handler applique son défaut, 62 ans et 9 mois demandés chaque année
    # (écart à la loi compté par cinquièmes, atteint en 2032 au contrat du site).
    if age is None:
        age = RETRAITES_AGE_STATU_QUO_ANS
    # `str`, objets et booléens : la porte lève (un booléen n'est pas un
    # nombre sur une quantité, `isinstance(True, int)` étant vrai en Python, il
    # est écarté explicitement). Neutre.
    if isinstance(age, bool) or not isinstance(age, (int, float)):
        return None
    # NaN/±inf : la porte unique ne les clampe pas à la borne basse — elle
    # RETIRE la clé, donc le handler retombe sur son défaut. Le canal macro
    # suit, c'est tout l'objet de cette fonction : clamper un NaN à 60 ans,
    # c'était faire chiffrer par le moteur, en silence, le programme
    # d'abaissement le plus lourd de tout le domaine.
    if age != age or age in (float('inf'), float('-inf')):
        age = RETRAITES_AGE_STATU_QUO_ANS
    # Clés du rythme (26/11/2026) : un texte ou un booléen fait lever la porte,
    # le levier échoue, le canal est neutre ; sinon la valeur telle que la porte
    # la rend au handler.
    rythme = []
    for cle in CLES_DU_RYTHME_DE_L_AGE:
        valeur = bloc.get(cle)
        if valeur is not None and (isinstance(valeur, bool) or not isinstance(valeur, (int, float))):
            return None
        rythme.append(_cle_du_rythme_moteur(cle, valeur))
    return (age, _cle_du_rythme_moteur('age_depart', bloc.get('age_depart')), *rythme)


def _cle_du_rythme_moteur(cle: str, valeur) -> Optional[float]:
    """Valeur numérique d'une clé du groupe retraites telle que la porte la rend
    au handler : ``None`` si absente, ``null`` ou non finie (la porte la retire ;
    un entier trop grand pour un flottant est non fini, ``_est_fini``) ; bornée au
    domaine du registre sinon (la porte borne en tolérant, lève en strict). La
    valeur est déjà un nombre (le type est contrôlé par l'appelant)."""
    if valeur is None or not _est_fini(valeur):
        return None
    domaine = (PARAM_DOMAINS.get('retraites') or {}).get(cle)
    if domaine is None:
        return valeur
    borne_basse, borne_haute = domaine
    if valeur < borne_basse:
        return borne_basse
    if valeur > borne_haute:
        return borne_haute
    return valeur


def _premiere_annee_ecart_non_nul(ecart_de_lannee: Callable[[int], float],
                                   origine: int = POLICY_START_YEAR) -> int:
    """Balayage commun aux deux lectures de l'horloge — cf. les deux fonctions
    publiques ci-dessous. Une seule implémentation, deux lecteurs : c'est la
    raison d'être de ce module (un recalibrage du calendrier légal doit
    atteindre les quatre canaux, jamais deux sur quatre).

    ``origine`` (v0.7.0) : première année où le programme s'applique —
    POLICY_START_YEAR en mode historique, ``annee_debut`` sinon. Le choc ne peut
    pas s'ouvrir avant que le programme s'applique : un âge de 65 ans entré en
    2028 ouvre son écart en 2028, pas en 2026.

    Un âge qui n'est pas 62 ans et 9 mois s'écarte du point de départ dès
    l'origine : son horloge part à l'origine, même si son écart à la loi y est
    nul (63 ans en 2028, quand la loi vaut 63 ans). Il démarre ainsi en même
    temps que le gel de 62,75 (qui s'ouvre en 2028), et son effet compté depuis
    le point de départ est exactement (âge − 62,75) × barème × montée en charge.
    On le reconnaît à son écart de l'origine, différent de celui du statu quo ;
    sans cette règle, 63 ans ouvrait son écart en 2029 et son effet affiché
    dépassait de 0,8 Md€ la valeur de plein régime en 2032 (+2,17 au lieu de
    +1,36 Md€)."""
    if ecart_de_lannee(origine) != RETRAITES_AGE_STATU_QUO_ANS - retraites_ref_age_ans(origine):
        return origine
    for annee in range(origine, max(_ANNEE_PLATEAU_REF_AGE, origine) + 1):
        if ecart_de_lannee(annee) != 0.0:
            return annee
    return origine


def retraites_annee_debut_ecart_age_handler(params: Dict, origine: int = POLICY_START_YEAR) -> int:
    """Même horloge, lue depuis le bloc `params` que reçoit le HANDLER.

    Ajoutée par la clôture de la revue adverse (25/08) : la montée en charge
    par cohortes `PHASING_RETRAITES_5ANS` est UNE seule montée en charge, lue
    par le canal budgétaire directement et par les canaux macro à travers
    ``PHASING_OFFRE_SENIORS`` / ``PHASING_CHOMAGE_SENIORS``, qui l'incluent
    multiplicativement. Le handler l'indexait sur ``year - POLICY_START_YEAR``
    pendant que les profils macro partaient du début de l'écart : pour un
    programme s'écartant en 2028, les mêmes générations étaient réputées
    entrées à 100 % pour les moindres pensions et à 60 % pour l'offre de
    travail, la même année.

    La lecture handler et la lecture moteur coïncident toujours : `params` a
    traversé la porte unique (donc déjà borné), et c'est exactement le clamp
    que ``retraites_ecart_age_ans_moteur`` reproduit.
    """
    return _premiere_annee_ecart_non_nul(
        lambda annee: retraites_ecart_age_ans(params, annee), origine)


def retraites_annee_debut_ecart_age(mesures: Dict, origine: int = POLICY_START_YEAR) -> int:
    """Première année civile où l'écart au droit en vigueur devient non nul.

    C'est l'HORLOGE des profils macro (cf. l'ancrage documenté en tête de
    module) : ils décrivent la réaction de l'économie à un choc d'âge, leur
    index doit donc partir quand le choc part, et non quand la simulation
    part. Depuis la clôture de la revue adverse, le canal budgétaire lit la
    MÊME horloge, via ``retraites_annee_debut_ecart_age_handler``.

    Recherche bornée au plateau de la référence légale : au-delà,
    ``retraites_ref_age_ans`` est constante, donc l'écart d'un programme à âge
    constant l'est aussi. Un écart nul sur toute la fenêtre est nul pour
    toujours (la clé « la loi », ou un âge égal à la loi chaque année) — le
    canal est alors identiquement nul et l'ancrage inobservable : on rend le
    défaut.

    Comparaison EXACTE à zéro, sans tolérance : le calendrier légal et le
    curseur ne portent que des quarts d'année, exactement représentables en
    binaire. Un résidu numérique éventuel avancerait l'ancrage d'une ou deux
    années sur un écart de l'ordre de 1e-16, c'est-à-dire sur un canal déjà
    nul à la précision d'affichage.
    """
    return _premiere_annee_ecart_non_nul(
        lambda annee: retraites_ecart_age_ans_moteur(mesures, annee), origine)


# --- Rythme écrit par un programme (26/11/2026) ------------------------------------------------------------------

def _ans(age: float) -> str:
    return f"{age:g}".replace('.', ',')


def annees_de_montee(valeur: Optional[float]) -> Tuple[Optional[int], Optional[str]]:
    """Nombre d'années de montée retenu (``age_annees_montee``,
    ``duree_annees_montee``) et, s'il n'est pas celui reçu, le motif. Un ENTIER
    (contre-vérification du 26/11/2026, constat M3) : les programmes écrivent des
    années entières et le registre déclare un pas de 1 ; lu tel quel, un N non
    entier faisait de N = 5 (la table de la règle commune, arrondie au millième)
    un point isolé, à 0,001 point de dette 2035 de ses voisins. Une valeur non
    entière est ramenée à l'entier le plus proche (un demi vers le haut) : lu
    ainsi par le handler et les canaux macro, signalé par la porte (refus en
    strict). ``None`` (clé absente) : ``(None, None)``. La valeur est déjà un
    nombre fini, borné au domaine (porte des valeurs)."""
    if valeur is None:
        return None, None
    entier = math.floor(valeur + 0.5)
    if entier == valeur:
        return entier, None
    return entier, f"un nombre d'années de montée est entier : arrondi à l'entier le plus proche ({entier})"


def annee_debut_max_du_rythme_de_l_age() -> Optional[int]:
    """Dernière année de début (horloge du levier) où un rythme de l'âge écrit par un
    programme est compté tel qu'écrit ; ``None`` : aucune limite. DÉRIVÉE du droit en
    vigueur, jamais saisie : c'est l'année où s'ouvre l'écart à la loi du droit en
    vigueur, compté depuis 2026 (2028 aujourd'hui : le droit ne pose aucun âge,
    ``engine.cadre.valider_droit_composable``, donc 62 ans et 9 mois, que la loi dépasse
    en 2028).

    Pourquoi (contre-vérification du 26/11/2026, constat A2) : en mode cadre, le
    levier vaut droit (horloge 2026) + [programme − droit] (horloge du début). Pour un
    début jusqu'à cette année-là, les deux termes du droit ont la même horloge et
    s'annulent ; après, il reste la différence entre « cinquièmes depuis 2028 » et
    « cinquièmes depuis le début » de l'écart du droit, qui s'ajoute au rythme écrit :
    « 62 ans tout de suite » était compté de 61,2 à 61,9 ans pendant quatre ans pour un
    début en 2029 à 2032. La correction de fond (faire porter la loi au droit en
    vigueur, limite 36 e de la documentation) n'est pas faite : au-delà, le rythme
    écrit est ignoré (``regles_du_rythme_age``), jamais compté faux.

    Sans bloc retraites dans le droit en vigueur, le levier y vaut zéro sur les deux
    horloges : aucune limite."""
    from .engine.cadre import charger_droit_en_vigueur
    droit = charger_droit_en_vigueur().mesures
    if not isinstance(droit.get('retraites'), dict):
        return None
    return retraites_annee_debut_ecart_age(droit, POLICY_START_YEAR)


def intervalle_part_tout_de_suite(age_pose: float, origine: int) -> Optional[Tuple[float, float]]:
    """Où la part tout de suite est admise pour un âge posé : [âge posé ; loi de
    l'année de début] ; ``None`` si l'âge posé dépasse cette loi (une hausse :
    aucune part tout de suite admise). Lue par ``regles_du_rythme_age`` et par le
    balayage des discontinuités (``scripts/scan_discontinuites.py``), qui ne
    balaye une clé liée que là où la porte l'admet."""
    loi = retraites_ref_age_ans(origine)
    return None if age_pose > loi else (age_pose, loi)


def regles_du_rythme_age(age_pose: Optional[float], age_immediat: Optional[float],
                         annees_montee: Optional[float], origine: int) -> Tuple[RythmeAge, Dict[str, str]]:
    """Règles croisées du rythme de l'âge, SOURCE UNIQUE : appliquées par le
    handler (``retraites_rythme_age_handler``), les canaux macro
    (``retraites_rythme_age_moteur``) et la porte, qui les signale
    (``engine._param_domain.valider_rythme_de_l_age`` : refus en strict,
    correction tracée et résultat invalidé en tolérant). Entrées : valeurs telles
    que la porte les rend (bornées au domaine, ``None`` = absente). Rend le
    rythme retenu et, pour chaque clé hors de ces règles, son motif.

    - Les deux clés qualifient un âge posé : sans ``age_depart``, elles sont
      ignorées (un programme sans âge garde 62 ans et 9 mois, par cinquièmes).
    - ``age_immediat`` (A1) est seulement une BAISSE : au moins l'âge posé X, au
      plus la loi de l'année de début L (``origine`` : ``annee_debut``, 2026 en
      mode historique). La part tout de suite (A1 − loi de l'année) n'est ainsi
      jamais positive, et le reste (X − A1) va dans le même sens. Une hausse
      d'un coup n'a pas de règle retenue : la Cour des comptes (février 2025,
      annexe n° 3) compte un trimestre ajouté en entier dès la première année,
      la DG Trésor (COR, 26/03/2026, document n° 3, tableau 4) la moitié de
      l'effet d'un an la première année ; aucun programme ne l'écrit.
      Hors de [X ; L], A1 est RAMENÉE dans l'intervalle, la loi l'emportant si
      X la dépasse (A1 retenue = min(max(A1, X), L)), comme une valeur hors
      domaine est ramenée à sa borne : la réponse du moteur reste continue en
      A1 et en X (garde des discontinuités), et une hausse n'est jamais
      comptée tout de suite.
    - Un rythme écrit (une part tout de suite, ou une montée d'une autre durée
      que la règle commune) n'est admis que pour une ``origine`` au plus égale à
      ``annee_debut_max_du_rythme_de_l_age()`` (2028) : au-delà, il ne serait pas
      compté tel qu'écrit ; il est ignoré, l'écart suit la règle commune. Cinq ans
      écrits sont la règle commune, admis à toute année de début (au bit la clé
      absente).
    - La durée de la montée est un entier : une autre valeur est ramenée à
      l'entier le plus proche (``annees_de_montee``, la même règle que pour la
      durée de la montée de la durée de cotisation)."""
    refus: Dict[str, str] = {}
    if age_pose is None:
        for cle, valeur in (('age_immediat', age_immediat), ('age_annees_montee', annees_montee)):
            if valeur is not None:
                refus[cle] = ("sans âge posé (age_depart), un rythme de l'âge ne s'applique à rien : le "
                              "programme garde 62 ans et 9 mois, comptés par cinquièmes")
        return RythmeAge(None, None, None), refus
    annees_montee, motif = annees_de_montee(annees_montee)
    if motif:
        refus['age_annees_montee'] = motif
    ecrits = [cle for cle, ecrit in (('age_immediat', age_immediat is not None),
                                     ('age_annees_montee', annees_montee is not None
                                      and annees_montee != RETRAITES_ANNEES_MONTEE_REGLE_COMMUNE)) if ecrit]
    if ecrits:
        limite = annee_debut_max_du_rythme_de_l_age()
        if limite is not None and origine > limite:
            for cle in ecrits:
                motif = (f"le programme commence en {origine} : un rythme de l'âge n'est compté tel qu'écrit "
                         f"que pour un début jusqu'en {limite} (au-delà, une part du droit en vigueur s'y "
                         f"ajouterait ; documentation, limite 36 e) ; la règle commune s'applique, un "
                         f"cinquième de l'écart par an")
                refus[cle] = f"{refus[cle]} ; {motif}" if cle in refus else motif
            return RythmeAge(age_pose, None, None), refus
    if age_immediat is not None:
        loi = retraites_ref_age_ans(origine)
        if intervalle_part_tout_de_suite(age_pose, origine) is None:
            refus['age_immediat'] = (f"l'âge posé ({_ans(age_pose)} ans) dépasse la loi de l'année de début "
                                     f"({_ans(loi)} ans en {origine}) : une part « tout de suite » est "
                                     f"seulement une baisse, jamais une hausse")
        elif age_immediat > loi:
            refus['age_immediat'] = (f"une part « tout de suite » est seulement une baisse : au plus l'âge de la "
                                     f"loi de l'année de début ({_ans(loi)} ans en {origine})")
        elif age_immediat < age_pose:
            refus['age_immediat'] = (f"une part « tout de suite » est au moins l'âge posé ({_ans(age_pose)} ans), "
                                     f"au plus la loi de l'année de début")
        age_immediat = min(max(age_immediat, age_pose), loi)
    return RythmeAge(age_pose, age_immediat, annees_montee), refus


def retraites_rythme_age_handler(params: Dict, origine: int = POLICY_START_YEAR) -> RythmeAge:
    """Rythme de l'âge lu par le HANDLER : ``params`` a traversé la porte
    (valeurs bornées ; ``null`` et non finis retirés ; un texte ou un booléen a
    fait échouer le levier avant d'arriver ici)."""
    age_pose = params.get('age_depart')
    age_immediat = params.get('age_immediat')
    annees_montee = params.get('age_annees_montee')
    return regles_du_rythme_age(age_pose, age_immediat, annees_montee, origine)[0]


def retraites_rythme_age_moteur(mesures: Dict, origine: int = POLICY_START_YEAR) -> RythmeAge:
    """Même rythme, lu par les canaux MACRO depuis ``mesures`` (entrée brute en
    strict) : même lecture défensive que l'âge (``_lecture_moteur``), puis les
    mêmes règles croisées. Canal neutre (clé « la loi », levier en échec) : aucun
    rythme."""
    lecture = _lecture_moteur(mesures)
    if lecture is None:
        return RythmeAge(None, None, None)
    return regles_du_rythme_age(*lecture[1:], origine)[0]


def part_des_generations(k: int, annees: Optional[float]) -> float:
    """Part des générations entrées ``k`` années après l'année d'ouverture
    (k = 0 : l'année même) : la table de la règle commune
    (``PHASING_RETRAITES_5ANS``) quand ``annees`` est absent ou vaut le nombre
    d'années de la règle commune (au bit) ; sinon un ``annees``-ième par an,
    plein la ``annees``-ième année : min(1, (k + 1) / annees). ``annees`` est un
    entier (``annees_de_montee``). Avant l'ouverture (k < 0) : 0."""
    if annees is None or annees == RETRAITES_ANNEES_MONTEE_REGLE_COMMUNE:
        return _year_phasing(k, PHASING_RETRAITES_5ANS)
    if k < 0:
        return 0.0
    return min(1.0, (k + 1) / annees)


def _profil_sans_progressivite(canal: str):
    """Profil du COR « sans délai de progressivité » (constants.py) : absorption
    pour l'offre de travail, résorption pour le chômage. Lu à l'appel (jamais
    capturé à l'import)."""
    return ABSORPTION_OFFRE_SENIORS if canal == CANAL_OFFRE else RESORPTION_CHOMAGE_SENIORS


def _part_progressive(canal: str, k: int, annees: Optional[float]) -> float:
    """Part de la partie progressive de l'écart, ``k`` années après l'ouverture.
    Règle commune : les tables câblées (pensions : cinquièmes ; offre et
    chômage : profil du COR × cinquièmes, arrondi au millième dans la table),
    au bit. Autre durée : la même convention, profil du COR × la montée en
    ``annees`` années (le produit, jamais la montée de cinq ans en plus)."""
    if annees is None or annees == RETRAITES_ANNEES_MONTEE_REGLE_COMMUNE:
        if canal == CANAL_PENSIONS:
            return _year_phasing(k, PHASING_RETRAITES_5ANS)
        if canal == CANAL_OFFRE:
            return _year_phasing(k, PHASING_OFFRE_SENIORS)
        return _year_phasing(k, PHASING_CHOMAGE_SENIORS)
    part = part_des_generations(k, annees)
    if canal == CANAL_PENSIONS:
        return part
    return _year_phasing(k, _profil_sans_progressivite(canal)) * part


def _part_immediate(canal: str, k: int) -> float:
    """Part de la partie appliquée tout de suite, ``k`` années après
    l'ouverture : pensions en entier (aucune génération n'attend : tous ceux qui
    sont entre l'ancien et le nouvel âge peuvent partir) ; activité au profil du
    COR sans délai de progressivité (convention de symétrie : ces profils
    décrivent une hausse d'un an, appliqués en miroir à une baisse)."""
    if canal == CANAL_PENSIONS:
        return _year_phasing(k, (1.0,))
    return _year_phasing(k, _profil_sans_progressivite(canal))


def termes_ecart_age(canal: str, ecart_de_lannee: float, annee: int, annee_ouverture: int,
                     rythme: Optional[RythmeAge]) -> Tuple[TermeAge, ...]:
    """SOURCE UNIQUE de l'écart d'âge pondéré, par canal : ``pensions``
    (moindres pensions et fuite sociale, handler), ``offre`` (offre de travail)
    et ``chomage`` (bosse de chômage). Chaque canal multiplie son coefficient
    par chaque terme et somme (``somme_des_termes``) : les quatre canaux
    partent ainsi des mêmes composantes, chaque année.

    - Sans part tout de suite : UN terme, l'écart de l'année
      (``ecart_de_lannee``) et la part de la montée, règle commune ou
      ``annees_montee`` années (``_part_progressive``) — au bit la règle
      d'avant ce lot quand aucun rythme n'est écrit.
    - Avec une part tout de suite A1 : DEUX termes, (A1 − loi de l'année) à la
      part pleine (``_part_immediate``) et (âge posé − A1) à la part de la
      montée. Leur somme d'écarts est l'écart de l'année.

    ``annee_ouverture`` : l'horloge du choc (``retraites_annee_debut_ecart_age``
    et sa lecture handler), la même pour les deux termes et les quatre canaux."""
    if canal not in CANAUX_AGE:
        raise ValueError(f"canal d'une mesure d'âge inconnu : {canal!r} (attendus : {CANAUX_AGE})")
    k = annee - annee_ouverture
    if rythme is None or rythme.age_immediat is None:
        annees = None if rythme is None else rythme.annees_montee
        return (TermeAge(ecart_de_lannee, _part_progressive(canal, k, annees)),)
    return (TermeAge(rythme.age_immediat - retraites_ref_age_ans(annee), _part_immediate(canal, k)),
            TermeAge(rythme.age_pose - rythme.age_immediat, _part_progressive(canal, k, rythme.annees_montee)))


def somme_des_termes(montants: Iterable[float]) -> float:
    """Somme des montants des termes, le premier rendu tel quel quand il est
    seul (jamais 0 + x : au bit la valeur d'avant ce lot sans rythme écrit)."""
    montants = iter(montants)
    total = next(montants)
    for montant in montants:
        total += montant
    return total


def offre_seniors_niveau_pib(mesures: Dict, year: int, origine: int = POLICY_START_YEAR) -> float:
    """Surcroît de NIVEAU de PIB (en fraction) imputable au canal d'offre.

    C'est un NIVEAU, pas un taux : le producteur (``GrowthMixin.
    update_labour_supply``) n'en consomme que l'INCRÉMENT annuel. Le niveau
    se mesure à l'écart d'âge de l'ANNÉE — un programme dont l'avance sur le
    droit en vigueur se réduit voit donc son surcroît de PIB se réduire
    aussi, ce qui est la bonne comptabilité.

    Le profil d'absorption, lui, est indexé sur le DÉBUT DE L'ÉCART du
    programme (cf. ``retraites_annee_debut_ecart_age``). Termes de l'écart :
    ``termes_ecart_age`` (règle commune, ou rythme écrit par le programme).
    """
    termes = termes_ecart_age(CANAL_OFFRE, retraites_ecart_age_ans_moteur(mesures, year), year,
                              retraites_annee_debut_ecart_age(mesures, origine),
                              retraites_rythme_age_moteur(mesures, origine))
    return somme_des_termes(OFFRE_SENIORS_PIB_NIVEAU_LT * terme.part * terme.ecart for terme in termes)


def chomage_seniors_ecart(mesures: Dict, year: int, origine: int = POLICY_START_YEAR) -> float:
    """Écart de NIVEAU du taux de chômage (en fraction) imputable au canal.

    Écart de NIVEAU explicite piloté par la table, et non impulsion : le
    consommateur (``UnemploymentMixin.calculate_unemployment``) retire la
    part de l'année précédente avant la récurrence, sans quoi la convergence
    NAIRU (``u = 0,94·u + 0,06·nairu``) l'accumulerait vers ``1/0,06 ≈ 16,7``
    fois sa valeur.

    Le profil de résorption est indexé sur le DÉBUT DE L'ÉCART du programme
    (cf. ``retraites_annee_debut_ecart_age``) : c'est une table qui MONTE vers
    son pic avant de redescendre, la lire au millésime du run la faisait
    démarrer déjà résorbée pour tout programme s'écartant après 2026. Termes de
    l'écart : ``termes_ecart_age``, comme l'offre de travail.
    """
    termes = termes_ecart_age(CANAL_CHOMAGE, retraites_ecart_age_ans_moteur(mesures, year), year,
                              retraites_annee_debut_ecart_age(mesures, origine),
                              retraites_rythme_age_moteur(mesures, origine))
    return somme_des_termes(CHOMAGE_SENIORS_PIC * terme.part * terme.ecart for terme in termes)
